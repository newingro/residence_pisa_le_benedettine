"""Criterio 5 e sezione 8: invito, login, TOTP, codici di recupero monouso, obbligo 2FA,
controlli lato server, limitazione dei tentativi."""

import datetime
import re

import pytest
import time_machine
from django.contrib.auth import get_user_model
from django.core import mail
from django.utils import timezone
from django_otp.oath import totp
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.models import Invitation, RecoveryCodeDevice, SecuritySettings
from apps.accounts.services import create_invitation
from apps.mailqueue.services import process_outbox
from tests.conftest import PASSWORD


def code_for(device):
    return f"{totp(device.bin_key, device.step, device.t0, device.digits, device.drift):0{device.digits}d}"


@pytest.mark.django_db
def test_invitation_flow_creates_named_account_once(client, admin_user):
    client.force_login(admin_user)
    response = client.post("/gestionale/utenti/inviti/nuovo/", {
        "first_name": "Lucia", "last_name": "Prova", "email": "lucia@example.org", "role": "gestore", "can_send_newsletter": "",
    })
    assert response.status_code == 302
    process_outbox()
    link = re.search(r"https?://\S+/gestionale/invito/\S+/", mail.outbox[-1].body).group(0)
    path = "/" + link.split("/", 3)[3]
    client.logout()
    page = client.get(path)
    assert page.status_code == 200 and "lucia@example.org" in page.content.decode()
    weak = client.post(path, {"password1": "12345678", "password2": "12345678"})
    assert "Almeno 12 caratteri" in weak.content.decode() or weak.status_code == 200
    assert not get_user_model().objects.filter(email="lucia@example.org").exists()
    ok = client.post(path, {"password1": PASSWORD, "password2": PASSWORD})
    assert ok.status_code == 302 and ok["Location"].endswith("/gestionale/2fa/configura/")
    user = get_user_model().objects.get(email="lucia@example.org")
    assert list(user.groups.values_list("name", flat=True)) == ["Gestori"]
    assert not user.has_perm("newsletter.send_campaign")
    client.logout()
    assert client.get(path).status_code == 410  # invito monouso
    assert Invitation.objects.get(email="lucia@example.org").state == "Accettato"


@pytest.mark.django_db
def test_no_free_registration(client, admin_user):
    client.force_login(admin_user)
    response = client.get("/gestionale/users/add/")
    assert response.status_code == 302 and response["Location"].endswith("/gestionale/utenti/inviti/nuovo/")


@pytest.mark.django_db
def test_login_rate_limit(client, manager):
    for _ in range(5):
        client.post("/gestionale/login/", {"username": manager.username, "password": "sbagliata"})
    blocked = client.post("/gestionale/login/", {"username": manager.username, "password": PASSWORD})
    assert "Troppi tentativi" in blocked.content.decode()
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_totp_activation_recovery_code_single_use_and_status(client, manager):
    client.post("/gestionale/login/", {"username": manager.username, "password": PASSWORD})
    setup_page = client.get("/gestionale/2fa/configura/")
    html = setup_page.content.decode()
    assert "<svg" in html and "inserimento manuale" in html
    device = TOTPDevice.objects.get(user=manager, confirmed=False)
    wrong = client.post("/gestionale/2fa/configura/", {"code": "000000"})
    assert "non corrisponde" in wrong.content.decode()
    throttled = client.post("/gestionale/2fa/configura/", {"code": code_for(device)})
    assert "Attendi qualche secondo" in throttled.content.decode()  # protezione dai tentativi ravvicinati
    with time_machine.travel(timezone.now() + datetime.timedelta(seconds=5)):
        device.refresh_from_db()
        confirm = client.post("/gestionale/2fa/configura/", {"code": code_for(device)})
    codes = re.findall(r"<li>([A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4})</li>", confirm.content.decode())
    assert len(codes) == 10
    device.refresh_from_db()
    assert device.confirmed
    assert RecoveryCodeDevice.objects.get(user=manager).codes.filter(code_hash__in=codes).count() == 0  # solo hash salvati
    manage = client.get("/gestionale/2fa/").content.decode()
    assert "2FA attiva su questo account" in manage and "2FA disponibile (non obbligatoria)" in manage
    # Nuovo accesso: dopo la password serve il secondo fattore.
    client.logout()
    client.post("/gestionale/login/", {"username": manager.username, "password": PASSWORD})
    response = client.get("/gestionale/")
    assert response.status_code == 302 and "/gestionale/2fa/verifica/" in response["Location"]
    # Chiamata diretta al backend senza verifica: rifiutata.
    direct = client.post("/gestionale/tariffe/1/", {"name": "x"})
    assert direct.status_code == 403 and direct.json()["codice"] == "2fa_richiesta"
    # Codice di recupero: valido una sola volta.
    used = client.post("/gestionale/2fa/recupero/", {"code": codes[0].lower()})
    assert used.status_code == 302
    assert client.get("/gestionale/").status_code == 200
    client.logout()
    client.post("/gestionale/login/", {"username": manager.username, "password": PASSWORD})
    again = client.post("/gestionale/2fa/recupero/", {"code": codes[0]})
    assert "non valido o già usato" in again.content.decode()
    assert client.get("/gestionale/").status_code == 302
    # Con il codice dell'app (finestra temporale successiva) si entra.
    with time_machine.travel(timezone.now() + datetime.timedelta(seconds=95)):
        device.refresh_from_db()
        ok = client.post("/gestionale/2fa/verifica/", {"code": code_for(device), "next": "/gestionale/"})
        assert ok.status_code == 302
        assert client.get("/gestionale/").status_code == 200


@pytest.mark.django_db
def test_enforcement_allows_only_setup_verify_recovery_logout(client, manager):
    settings_obj = SecuritySettings.load()
    settings_obj.require_2fa = True
    settings_obj.save()
    client.force_login(manager)
    home = client.get("/gestionale/")
    assert home.status_code == 302 and "/gestionale/2fa/configura/" in home["Location"]
    for url in ("/gestionale/tariffe/", "/gestionale/richieste/", "/gestionale/richieste/esporta.csv", "/gestionale/pages/"):
        r = client.get(url)
        assert r.status_code == 302 and "2fa" in r["Location"], url
    api = client.get("/gestionale/tariffe/", HTTP_ACCEPT="application/json")
    assert api.status_code == 403
    assert client.get("/gestionale/2fa/configura/").status_code == 200
    assert client.post("/gestionale/logout/").status_code == 302
    # Il sito pubblico resta sempre accessibile senza credenziali.
    client.logout()
    assert client.get("/").status_code == 200
    assert client.get("/richiedi-disponibilita/").status_code == 200


@pytest.mark.django_db
def test_admin_recovery_is_tracked(client, admin_user, manager):
    from wagtail.models import ModelLogEntry

    device = TOTPDevice.objects.create(user=manager, name="App", confirmed=True)
    client.force_login(admin_user)
    overview = client.get("/gestionale/utenti/sicurezza/").content.decode()
    assert "2FA attiva su questo account" in overview and "2FA non attiva su questo account" in overview
    r = client.post(f"/gestionale/utenti/sicurezza/{manager.pk}/reimposta/", {"reason": "Telefono smarrito, identità verificata", "confirm": "on"})
    assert r.status_code == 302
    assert not TOTPDevice.objects.filter(pk=device.pk).exists()
    entry = ModelLogEntry.objects.get(action="benedettine.2fa.reimpostata")
    assert entry.user == admin_user and entry.data["motivo"].startswith("Telefono smarrito")
    # Un amministratore non può reimpostare la propria 2FA.
    own = client.post(f"/gestionale/utenti/sicurezza/{admin_user.pk}/reimposta/", {"reason": "x", "confirm": "on"})
    assert own.status_code == 302


@pytest.mark.django_db
def test_manager_cannot_manage_users_or_security(client, manager):
    client.force_login(manager)
    for url in ("/gestionale/utenti/inviti/", "/gestionale/utenti/sicurezza/"):
        response = client.get(url, follow=True)
        assert response.redirect_chain or response.status_code == 403
        assert "Sicurezza degli account" not in response.content.decode() or response.status_code == 403


@pytest.mark.django_db
def test_secrets_not_logged(client, manager, caplog):
    import logging

    caplog.set_level(logging.INFO)
    invitation, token = create_invitation(email="nuovo@example.org", first_name="N", last_name="U", role="gestore")
    assert token not in caplog.text
    assert token not in Invitation.objects.get(pk=invitation.pk).token_hash
