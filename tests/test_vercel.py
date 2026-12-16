"""Adattamenti per l'anteprima su Vercel: archivio Blob privato, posta raccolta nel gestionale,
coda elaborata senza worker permanente, cron protetto, primo amministratore con codice monouso."""

import sys
import tomllib
import types
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile

from apps.mailqueue.models import CapturedEmail, OutboundEmail
from apps.stays.models import StayRequest

ROOT = Path(__file__).resolve().parent.parent


def test_pyproject_and_requirements_are_aligned():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    requirements = [
        line.strip() for line in (ROOT / "requirements.txt").read_text().splitlines() if line.strip() and not line.startswith("#")
    ]
    assert pyproject["project"]["dependencies"] == requirements
    assert pyproject["tool"]["vercel"]["entrypoint"] == "benedettine.wsgi:application"


class FakeBlob:
    """Sostituto di vercel.blob.sync: memoria locale, stessa interfaccia usata dall'archivio."""

    class BlobNotFoundError(Exception):
        pass

    def __init__(self):
        self.store = {}

    def put_blob(self, pathname, body, *, access, content_type=None, add_random_suffix=False, allow_overwrite=False):
        assert access == "private" and not add_random_suffix
        if pathname in self.store and not allow_overwrite:
            raise RuntimeError("esiste già")
        self.store[pathname] = bytes(body)
        return types.SimpleNamespace(url=f"https://blob.invalid/{pathname}", pathname=pathname)

    def get_blob(self, name, *, access):
        if name not in self.store:
            raise self.BlobNotFoundError(name)
        return types.SimpleNamespace(body=self.store[name])

    def head_blob(self, name):
        if name not in self.store:
            raise self.BlobNotFoundError(name)
        import datetime

        return types.SimpleNamespace(size=len(self.store[name]), uploaded_at=datetime.datetime(2026, 12, 14))

    def delete_blob(self, name):
        self.store.pop(name, None)


@pytest.fixture
def fake_blob(monkeypatch):
    fake = FakeBlob()
    blob_pkg = types.ModuleType("vercel.blob")
    blob_pkg.sync = fake
    blob_pkg.BlobNotFoundError = FakeBlob.BlobNotFoundError
    monkeypatch.setitem(sys.modules, "vercel.blob", blob_pkg)
    monkeypatch.setitem(sys.modules, "vercel.blob.sync", fake)
    return fake


def test_vercel_blob_storage_roundtrip(fake_blob, settings):
    from apps.media.storage import VercelBlobStorage

    storage = VercelBlobStorage()
    name = storage.save("original_images/prova.jpg", ContentFile(b"dati", name="prova.jpg"))
    assert name == "original_images/prova.jpg"
    assert storage.exists(name) and storage.size(name) == 4
    assert storage.open(name).read() == b"dati"
    # Nome già usato: Django ne genera uno nuovo invece di sovrascrivere.
    second = storage.save("original_images/prova.jpg", ContentFile(b"altro"))
    assert second != name and storage.open(second).read() == b"altro"
    assert storage.url(name) == settings.MEDIA_URL + "original_images/prova.jpg"  # sempre dalla vista protetta
    storage.delete(name)
    assert not storage.exists(name)
    with pytest.raises(FileNotFoundError):
        storage.open(name)


@pytest.mark.django_db
def test_media_view_streams_from_blob_storage(fake_blob, client, monkeypatch):
    from apps.media import views
    from apps.media.storage import VercelBlobStorage

    owner = types.SimpleNamespace(is_public=True, file=types.SimpleNamespace(storage=VercelBlobStorage()))
    monkeypatch.setattr(views, "_resolve_owner", lambda path: owner)
    fake_blob.store["original_images/foto.jpg"] = b"\xff\xd8immagine"
    response = client.get("/media/original_images/foto.jpg")
    assert response.status_code == 200 and b"".join(response.streaming_content) == b"\xff\xd8immagine"
    assert response["Cache-Control"] == "public, max-age=3600"
    owner.is_public = False  # non autorizzata: invisibile al pubblico anche su Blob
    assert client.get("/media/original_images/foto.jpg").status_code == 404
    owner.is_public = True
    assert client.get("/media/original_images/mancante.jpg").status_code == 404


@pytest.mark.django_db
def test_capture_backend_and_inline_queue(client, settings, django_capture_on_commit_callbacks):
    from tests.test_requests import individual_payload

    settings.MAILERS = {
        "default": {"BACKEND": "apps.mailqueue.backends.CaptureBackend"},
        "newsletter": {"BACKEND": "apps.mailqueue.backends.CaptureBackend"},
    }
    settings.QUEUE_PROCESS_INLINE = True
    with django_capture_on_commit_callbacks(execute=True):
        response = client.post("/richiedi-disponibilita/", individual_payload())
    assert response.status_code == 302
    stay = StayRequest.objects.get()
    # Senza worker: notifica e ricevuta elaborate subito e consultabili nel gestionale.
    assert set(stay.emails.values_list("status", flat=True)) == {"accettato"}
    captured = CapturedEmail.objects.filter(subject__contains=stay.reference)
    assert captured.count() == 2
    assert "non è ancora una conferma" not in captured.get(to="lebenedettine@siglobal.it").body_text
    receipt = CapturedEmail.objects.get(to="giulia.bianchi@studenti.unipi.it")
    assert "NON è una conferma di soggiorno" in receipt.body_text and receipt.body_html


@pytest.mark.django_db
def test_captured_mail_visible_only_to_staff(client, manager):
    mail = CapturedEmail.objects.create(mailer="default", to="a@example.org", from_email="x", subject="Prova", body_text="https://esempio.invalid/link")
    assert client.get(f"/gestionale/impostazioni/posta-anteprima/{mail.pk}/leggi/").status_code == 302  # login
    client.force_login(manager)
    page = client.get(f"/gestionale/impostazioni/posta-anteprima/{mail.pk}/leggi/")
    assert page.status_code == 200 and 'href="https://esempio.invalid/link"' in page.content.decode()
    html = client.get(f"/gestionale/impostazioni/posta-anteprima/{mail.pk}/html/")
    assert "sandbox" in html["Content-Security-Policy"]
    assert client.get("/gestionale/impostazioni/posta-anteprima/").status_code == 200


@pytest.mark.django_db
def test_cron_requires_secret(client, settings):
    settings.CRON_SECRET = ""
    assert client.get("/cron/coda-email/").status_code == 401
    settings.CRON_SECRET = "segreto-del-cron-di-prova"
    assert client.get("/cron/coda-email/", HTTP_AUTHORIZATION="Bearer sbagliato").status_code == 401
    OutboundEmail.objects.create(kind="altro", to="x@example.org", subject="s", body_text="b")
    ok = client.get("/cron/coda-email/", HTTP_AUTHORIZATION="Bearer segreto-del-cron-di-prova")
    assert ok.status_code == 200 and ok.json()["transazionali"] == 1


@pytest.mark.django_db
def test_process_queue_button(client, manager):
    OutboundEmail.objects.create(kind="altro", to="x@example.org", subject="s", body_text="b")
    client.force_login(manager)
    response = client.post("/gestionale/coda/elabora/", {"next": "/gestionale/"}, follow=True)
    assert "Coda elaborata: 1 email" in response.content.decode()


@pytest.mark.django_db
def test_bootstrap_first_admin_once(client, settings):
    settings.BOOTSTRAP_CODE = ""
    assert client.get("/gestionale/primo-accesso/").status_code == 404
    settings.BOOTSTRAP_CODE = "codice-monouso-di-prova"
    assert client.get("/gestionale/primo-accesso/").status_code == 200
    data = {"code": "sbagliato", "first_name": "Lucia", "last_name": "Prova", "email": "Lucia@Example.org",
            "password1": "Una-password-lunga-2026", "password2": "Una-password-lunga-2026"}
    assert "Codice non valido" in client.post("/gestionale/primo-accesso/", data).content.decode()
    data["code"] = "codice-monouso-di-prova"
    response = client.post("/gestionale/primo-accesso/", data)
    assert response.status_code == 302 and response["Location"].endswith("/gestionale/2fa/configura/")
    user = get_user_model().objects.get(email="lucia@example.org")
    assert set(user.groups.values_list("name", flat=True)) == {"Amministratori", "Gestori", "Invio newsletter"}
    client.logout()
    assert client.get("/gestionale/primo-accesso/").status_code == 404  # disattivata dopo il primo account
