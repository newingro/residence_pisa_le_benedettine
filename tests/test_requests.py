"""Criterio 1 e sezione 6: richieste individuali e dei dipartimenti, doppio clic, errori, coda email."""

import datetime
import re
import time
import uuid

import pytest
from django.core import mail, signing

from apps.mailqueue.models import DeliveryStatus, OutboundEmail
from apps.mailqueue.services import process_outbox, recover_stale, requeue
from apps.rates.services import today_rome
from apps.stays.models import StayRequest


def started_token():
    return signing.dumps(time.time() - 10, salt="stay-form")


def individual_payload(**overrides):
    arrival = today_rome() + datetime.timedelta(days=20)
    data = {
        "full_name": "Giulia Bianchi",
        "email": "giulia.bianchi@studenti.unipi.it",
        "category": "studente",
        "affiliation": "Dipartimento di Fisica",
        "arrival": arrival.isoformat(),
        "departure": (arrival + datetime.timedelta(days=7)).isoformat(),
        "preferred_room": "singola",
        "notes": "",
        "privacy": "on",
        "submission_token": str(uuid.uuid4()),
        "started": started_token(),
        "website": "",
    }
    data.update(overrides)
    return data


def department_payload(**overrides):
    arrival = today_rome() + datetime.timedelta(days=30)
    data = {
        "department": "Dipartimento di Ingegneria dell'Informazione",
        "contact_name": "Marco Verdi",
        "email": "marco.verdi@unipi.it",
        "arrival": arrival.isoformat(),
        "departure": (arrival + datetime.timedelta(days=3)).isoformat(),
        "guests": "5",
        "rooms": "3",
        "preferences": ["singola", "doppia-angolo-cottura"],
        "notes": "Convegno",
        "eligibility": "on",
        "privacy": "on",
        "submission_token": str(uuid.uuid4()),
        "started": started_token(),
        "website": "",
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
def test_individual_request_is_saved_with_reference_before_confirmation(client):
    page = client.get("/richiedi-disponibilita/?camera=singola")
    html = page.content.decode()
    assert '<option value="singola" selected>' in html  # tipologia preselezionata e modificabile
    assert "07:00–23:00" in html
    response = client.post("/richiedi-disponibilita/", individual_payload())
    assert response.status_code == 302
    stay = StayRequest.objects.get(email="giulia.bianchi@studenti.unipi.it")
    assert re.fullmatch(r"BEN-\d{4}-\d{5}", stay.reference)
    assert stay.status == StayRequest.Status.NEW
    assert stay.price_snapshot["listini"] == []  # listino in bozza: nessuna tariffa pubblica alla data
    confirmation = client.get(response["Location"]).content.decode()
    assert stay.reference in confirmation
    assert "non è ancora una conferma di soggiorno" in confirmation
    kinds = set(stay.emails.values_list("kind", flat=True))
    assert kinds == {OutboundEmail.Kind.STAY_NOTIFICATION, OutboundEmail.Kind.STAY_RECEIPT}
    assert stay.emails.get(kind=OutboundEmail.Kind.STAY_NOTIFICATION).to == "lebenedettine@siglobal.it"


@pytest.mark.django_db
def test_double_click_creates_a_single_request(client):
    payload = individual_payload()
    first = client.post("/richiedi-disponibilita/", payload)
    second = client.post("/richiedi-disponibilita/", payload)
    assert first.status_code == second.status_code == 302
    assert StayRequest.objects.filter(submission_token=payload["submission_token"]).count() == 1
    assert OutboundEmail.objects.filter(stay_request__submission_token=payload["submission_token"]).count() == 2


@pytest.mark.django_db
def test_server_side_validation_shows_errors_next_to_fields(client):
    arrival = today_rome() + datetime.timedelta(days=5)
    payload = individual_payload(
        full_name="", email="non-valida", departure=(arrival - datetime.timedelta(days=1)).isoformat(),
        arrival=arrival.isoformat(), privacy="",
    )
    response = client.post("/richiedi-disponibilita/", payload)
    html = response.content.decode()
    assert response.status_code == 400
    assert StayRequest.objects.count() == 0
    assert 'id="id_full_name-errore"' in html and 'aria-invalid="true"' in html
    assert "La partenza deve essere successiva all&#x27;arrivo." in html
    assert "Inserisci un indirizzo email valido" in html
    assert "data-error-summary" in html


@pytest.mark.django_db
def test_past_arrival_and_too_fast_submissions_are_rejected(client):
    past = individual_payload(arrival=(today_rome() - datetime.timedelta(days=1)).isoformat())
    assert client.post("/richiedi-disponibilita/", past).status_code == 400
    fast = individual_payload(started=signing.dumps(time.time(), salt="stay-form"))
    assert client.post("/richiedi-disponibilita/", fast).status_code == 400
    bot = individual_payload(website="http://spam.example")
    assert client.post("/richiedi-disponibilita/", bot).status_code == 400
    assert StayRequest.objects.count() == 0


@pytest.mark.django_db
def test_department_request_with_quantities_and_pec(client):
    html = client.get("/dipartimenti/").content.decode()
    assert "lebenedettine@legalmail.it" in html and "Copia PEC" in html
    assert "07:00–23:00" in html
    bad = client.post("/dipartimenti/", department_payload(guests="2", rooms="3"))
    assert bad.status_code == 400 and "Le camere non possono essere più degli ospiti." in bad.content.decode()
    bad = client.post("/dipartimenti/", department_payload(guests="7", rooms="3"))
    assert "al massimo due persone" in bad.content.decode()
    ok = client.post("/dipartimenti/", department_payload())
    assert ok.status_code == 302
    stay = StayRequest.objects.get(kind=StayRequest.Kind.DEPARTMENT)
    assert (stay.guests, stay.rooms) == (5, 3)
    assert stay.preferences == "Singola, Doppia con angolo cottura"
    receipt = stay.emails.get(kind=OutboundEmail.Kind.STAY_RECEIPT)
    assert "lebenedettine@legalmail.it" in receipt.body_text


class FailingBackend:
    def __init__(self, *args, **kwargs):
        pass

    def send_messages(self, messages):
        import smtplib

        raise smtplib.SMTPServerDisconnected("Connessione chiusa dal server")

    def close(self):
        pass


@pytest.mark.django_db
def test_email_failure_keeps_request_and_shows_error(client, monkeypatch):
    client.post("/richiedi-disponibilita/", individual_payload())
    stay = StayRequest.objects.get()
    from apps.mailqueue import services

    monkeypatch.setattr(services, "transactional_connection", lambda: FailingBackend())
    process_outbox()
    notification = stay.emails.get(kind=OutboundEmail.Kind.STAY_NOTIFICATION)
    assert notification.status == DeliveryStatus.RETRY
    assert "Connessione chiusa" in notification.last_error
    assert StayRequest.objects.filter(pk=stay.pk).exists()
    # Dopo l'ultimo tentativo resta «non inviato», visibile all'operatore, e si può ritentare.
    OutboundEmail.objects.filter(pk=notification.pk).update(attempts=notification.max_attempts - 1, next_attempt_at=None)
    process_outbox()
    notification.refresh_from_db()
    assert notification.status == DeliveryStatus.FAILED
    monkeypatch.undo()
    requeue(notification)
    process_outbox()
    notification.refresh_from_db()
    assert notification.status == DeliveryStatus.ACCEPTED
    assert any(stay.reference in m.subject for m in mail.outbox)


class Crash(Exception):
    pass


def crash_after_send(row):
    raise Crash()


@pytest.mark.django_db
def test_interrupted_send_to_requester_is_not_repeated(client):
    import django.utils.timezone as tz

    client.post("/richiedi-disponibilita/", individual_payload())
    stay = StayRequest.objects.get()
    notification = stay.emails.get(kind=OutboundEmail.Kind.STAY_NOTIFICATION)
    receipt = stay.emails.get(kind=OutboundEmail.Kind.STAY_RECEIPT)
    # 1) Il worker si interrompe subito dopo aver consegnato la notifica interna.
    with pytest.raises(Crash):
        process_outbox(crash_hook=crash_after_send)
    assert len(mail.outbox) == 1
    recover_stale(now=tz.now() + datetime.timedelta(minutes=10))
    notification.refresh_from_db()
    assert notification.status == DeliveryStatus.RETRY  # casella interna: ripetizione innocua
    process_outbox()
    receipt.refresh_from_db()
    assert receipt.status == DeliveryStatus.ACCEPTED
    # 2) Interruzione durante l'invio al richiedente di una nuova richiesta: nessun doppione.
    mail.outbox.clear()
    client.post("/richiedi-disponibilita/", individual_payload(email="altra@studenti.unipi.it"))
    other = StayRequest.objects.get(email="altra@studenti.unipi.it")
    other.emails.filter(kind=OutboundEmail.Kind.STAY_NOTIFICATION).update(status=DeliveryStatus.ACCEPTED)
    with pytest.raises(Crash):
        process_outbox(crash_hook=crash_after_send)
    recover_stale(now=tz.now() + datetime.timedelta(minutes=10))
    other_receipt = other.emails.get(kind=OutboundEmail.Kind.STAY_RECEIPT)
    assert other_receipt.status == DeliveryStatus.UNCERTAIN
    process_outbox()
    assert [m.to for m in mail.outbox] == [["altra@studenti.unipi.it"]]


@pytest.mark.django_db
def test_admin_request_detail_notes_status_and_export_permission(client, manager, make_user):
    client.post("/richiedi-disponibilita/", individual_payload())
    stay = StayRequest.objects.get()
    client.force_login(manager)
    assert client.get("/gestionale/richieste/").status_code == 200
    assert client.get(f"/gestionale/richieste/?q={stay.reference}").status_code == 200
    detail = client.get(f"/gestionale/richieste/{stay.pk}/scheda/")
    assert detail.status_code == 200 and stay.reference in detail.content.decode()
    client.post(f"/gestionale/richieste/{stay.pk}/scheda/", {"action": "note", "text": "Chiamata la studentessa"})
    client.post(f"/gestionale/richieste/{stay.pk}/scheda/", {"action": "status", "status": "in_lavorazione"})
    stay.refresh_from_db()
    assert stay.status == StayRequest.Status.IN_PROGRESS
    assert stay.internal_notes.get().text == "Chiamata la studentessa"
    export = client.get("/gestionale/richieste/esporta.csv")
    assert export.status_code == 200 and stay.reference in export.content.decode("utf-8-sig")
    # Senza permessi sulle richieste niente scheda né esportazione, anche chiamando l'URL diretto.
    outsider = make_user("redattore@example.org")
    from django.contrib.auth.models import Permission

    outsider.user_permissions.add(Permission.objects.get(codename="access_admin"))
    client.force_login(outsider)
    for url in (f"/gestionale/richieste/{stay.pk}/scheda/", "/gestionale/richieste/esporta.csv"):
        denied = client.get(url, follow=True)
        assert denied.redirect_chain or denied.status_code == 403  # Wagtail rimanda alla bacheca con un avviso
        assert stay.reference not in denied.content.decode()
        assert stay.email not in denied.content.decode()


@pytest.mark.django_db
def test_public_form_rate_limit(client, settings):
    settings.PUBLIC_FORM_RATE_LIMIT = (2, 3600)
    assert client.post("/richiedi-disponibilita/", individual_payload()).status_code == 302
    assert client.post("/richiedi-disponibilita/", individual_payload()).status_code == 302
    blocked = client.post("/richiedi-disponibilita/", individual_payload())
    assert blocked.status_code == 429 and "molte richieste" in blocked.content.decode()
    assert StayRequest.objects.count() == 2
