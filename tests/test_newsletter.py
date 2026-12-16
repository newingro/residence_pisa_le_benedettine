"""Criterio 6 e sezione 7: iscrizione volontaria, conferma, prova, programmazione,
disiscrizione dopo la programmazione, interruzione del worker senza doppie consegne."""

import datetime
import json
import re

import pytest
from django.core import mail
from django.utils import timezone

from apps.mailqueue.models import DeliveryStatus, OutboundEmail
from apps.mailqueue.services import process_outbox
from apps.newsletter import services
from apps.newsletter.models import Campaign, CampaignRecipient, Subscriber, Suppression


def subscribe_and_confirm(client, email):
    response = client.post("/newsletter/", {"email": email, "consent": "on", "website": ""})
    assert response.status_code == 302
    process_outbox()
    message = [m for m in mail.outbox if email in m.to][-1]
    link = re.search(r"http://\S+/newsletter/conferma/\S+/", message.body).group(0)
    path = link.split("localhost:8000")[-1] if "localhost:8000" in link else "/" + link.split("/", 3)[3]
    assert client.get(path).status_code == 200
    return Subscriber.objects.get(email=email)


def make_campaign():
    return Campaign.objects.create(
        title="Aggiornamento di prova",
        subject="Novità dal residence",
        preheader="Le informazioni utili del mese",
        body=[
            {"type": "heading", "value": "Benvenuti"},
            {"type": "paragraph", "value": "<p>Testo della campagna.</p>"},
            {"type": "button", "value": {"label": "Camere e tariffe", "url": "http://localhost:8000/camere-e-tariffe/"}},
        ],
    )


@pytest.mark.django_db
def test_double_opt_in_records_source_date_and_privacy_version(client):
    response = client.post("/newsletter/", {"email": "Ada@Example.org", "consent": "on", "website": ""})
    assert response.status_code == 302
    subscriber = Subscriber.objects.get(email="ada@example.org")
    assert subscriber.status == Subscriber.Status.PENDING
    assert "Modulo pagina /newsletter/" == subscriber.source
    assert subscriber.privacy_version.startswith("Informativa newsletter v1")
    assert "Controlla la tua email" in client.get(response["Location"]).content.decode()
    subscriber = subscribe_and_confirm(client, "ada@example.org")
    assert subscriber.status == Subscriber.Status.ACTIVE and subscriber.confirmed_at
    assert list(subscriber.events.values_list("event", flat=True)) == ["richiesta", "richiesta", "conferma"]


@pytest.mark.django_db
def test_consent_is_required_and_requests_do_not_subscribe(client):
    response = client.post("/newsletter/", {"email": "x@example.org", "website": ""})
    assert response.status_code == 400 and "seleziona la casella di consenso" in response.content.decode()
    assert not Subscriber.objects.exists()
    from tests.test_requests import individual_payload

    client.post("/richiedi-disponibilita/", individual_payload(email="ospite@example.org"))
    assert not Subscriber.objects.filter(email="ospite@example.org").exists()  # nessuna iscrizione automatica


@pytest.mark.django_db
def test_unsubscribe_without_account_and_one_click(client):
    subscriber = subscribe_and_confirm(client, "bea@example.org")
    url = services.unsubscribe_url(subscriber).split("localhost:8000")[1]
    page = client.get(url)
    assert "Conferma la disiscrizione" in page.content.decode()  # i link scanner non disiscrivono
    subscriber.refresh_from_db()
    assert subscriber.status == Subscriber.Status.ACTIVE
    client.post(url, {"List-Unsubscribe": "One-Click"})
    subscriber.refresh_from_db()
    assert subscriber.status == Subscriber.Status.UNSUBSCRIBED
    assert Suppression.objects.filter(email="bea@example.org", reason=Suppression.Reason.UNSUBSCRIBED).exists()


@pytest.mark.django_db
def test_test_send_only_to_authorized_address(sender):
    campaign = make_campaign()
    with pytest.raises(services.NewsletterError):
        services.send_test(campaign, "qualcuno@example.org", sender)
    services.send_test(campaign, "lebenedettine@siglobal.it", sender)
    process_outbox()
    test_mail = mail.outbox[-1]
    assert test_mail.subject == "[PROVA] Novità dal residence"
    assert test_mail.alternatives and "Benvenuti" in test_mail.alternatives[0][0]
    assert "BENVENUTI" in test_mail.body  # versione testuale


@pytest.mark.django_db
def test_scheduled_campaign_excludes_who_unsubscribes_after_scheduling(client, sender):
    subscribe_and_confirm(client, "uno@example.org")
    b = subscribe_and_confirm(client, "due@example.org")
    subscribe_and_confirm(client, "tre@example.org")
    mail.outbox.clear()
    campaign = make_campaign()
    when = timezone.now() + datetime.timedelta(hours=2)
    with pytest.raises(services.NewsletterError):
        services.schedule(campaign, sender, when=when, expected_count=99)  # conteggio da confermare esplicitamente
    services.schedule(campaign, sender, when=when, expected_count=3)
    services.unsubscribe(b)  # disiscrizione dopo la programmazione
    services.start_due_campaigns(now=timezone.now())
    services.process_campaigns()
    assert mail.outbox == []  # non è ancora l'ora
    services.start_due_campaigns(now=when + datetime.timedelta(minutes=1))
    services.process_campaigns()
    recipients = {r.email: r for r in campaign.recipients.all()}
    assert recipients["due@example.org"].status == DeliveryStatus.EXCLUDED
    assert sorted(m.to[0] for m in mail.outbox) == ["tre@example.org", "uno@example.org"]
    assert all(m.extra_headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click" for m in mail.outbox)
    campaign.refresh_from_db()
    assert campaign.status == Campaign.Status.DONE


@pytest.mark.django_db
def test_worker_interruption_causes_no_duplicate_delivery(client, sender):
    emails = [f"iscritto{i}@example.org" for i in range(6)]
    for e in emails:
        subscribe_and_confirm(client, e)
    mail.outbox.clear()
    campaign = make_campaign()
    services.schedule(campaign, sender, when=None, expected_count=6)
    services.start_due_campaigns()

    class Killed(BaseException):
        pass

    sent = {"n": 0}

    def kill_after_third(row):
        sent["n"] += 1
        if sent["n"] == 3:
            raise Killed()  # il processo muore dopo la consegna SMTP, prima di registrarla

    with pytest.raises(Killed):
        services.process_campaigns(crash_hook=kill_after_third)
    assert len(mail.outbox) == 3
    # Riavvio del worker: il messaggio a metà diventa «esito incerto» e non viene ripetuto.
    services.recover_stale_recipients(now=timezone.now() + datetime.timedelta(minutes=10))
    services.process_campaigns()
    services.process_campaigns()
    delivered = [m.to[0] for m in mail.outbox]
    assert len(delivered) == len(set(delivered)) == 6
    statuses = list(campaign.recipients.values_list("status", flat=True))
    assert statuses.count(DeliveryStatus.UNCERTAIN) == 1
    assert statuses.count(DeliveryStatus.ACCEPTED) == 5


@pytest.mark.django_db
def test_dedup_bounce_and_complaint_are_not_reinserted(client, sender, settings):
    s = subscribe_and_confirm(client, "rimbalzo@example.org")
    subscribe_and_confirm(client, "reclamo@example.org")
    campaign = make_campaign()
    services.schedule(campaign, sender, when=None, expected_count=2)
    CampaignRecipient.objects.bulk_create(
        [CampaignRecipient(campaign=campaign, subscriber=s, email=s.email)], ignore_conflicts=True
    )
    assert campaign.recipients.count() == 2  # un indirizzo, una sola consegna
    services.start_due_campaigns()
    services.process_campaigns()
    bounced = campaign.recipients.get(email="rimbalzo@example.org")
    complained = campaign.recipients.get(email="reclamo@example.org")
    headers = {"HTTP_X_WEBHOOK_TOKEN": settings.EMAIL_WEBHOOK_SECRET}
    payload = [
        {"event": "delivered", "message_id": complained.message_id},
        {"event": "bounced", "message_id": bounced.message_id, "permanent": True, "detail": "550 utente inesistente"},
        {"event": "complained", "message_id": complained.message_id},
    ]
    assert client.post("/webhooks/email/", json.dumps(payload), content_type="application/json").status_code == 403
    response = client.post("/webhooks/email/", json.dumps(payload), content_type="application/json", **headers)
    assert response.json() == {"esiti": ["ok", "ok", "ok"]}
    bounced.refresh_from_db()
    assert bounced.status == DeliveryStatus.BOUNCED and "550" in bounced.provider_detail
    assert Subscriber.objects.get(email="rimbalzo@example.org").status == Subscriber.Status.BOUNCED
    assert Subscriber.objects.get(email="reclamo@example.org").status == Subscriber.Status.COMPLAINED
    # Una nuova iscrizione non reinserisce rimbalzi e reclami e non invia email di conferma.
    mail.outbox.clear()
    client.post("/newsletter/", {"email": "rimbalzo@example.org", "consent": "on", "website": ""})
    process_outbox()
    assert mail.outbox == []
    assert Subscriber.objects.get(email="rimbalzo@example.org").status == Subscriber.Status.BOUNCED


@pytest.mark.django_db
def test_editor_without_send_permission_cannot_send(client, manager, sender):
    campaign = make_campaign()
    client.force_login(manager)
    page = client.get(f"/gestionale/newsletter/campagne/{campaign.pk}/invio/")
    assert page.status_code == 200 and "richiede il permesso" in page.content.decode()
    for data in ({"action": "test", "to": "lebenedettine@siglobal.it"},
                 {"action": "schedule", "confirm": "1", "expected_count": "0", "mode": "now"}):
        response = client.post(f"/gestionale/newsletter/campagne/{campaign.pk}/invio/", data)
        assert response.status_code in (302, 403)
    assert not OutboundEmail.objects.filter(kind=OutboundEmail.Kind.NEWSLETTER_TEST).exists()
    campaign.refresh_from_db()
    assert campaign.status == Campaign.Status.DRAFT
    # Con il permesso dedicato la prova parte.
    client.force_login(sender)
    client.post(f"/gestionale/newsletter/campagne/{campaign.pk}/invio/", {"action": "test", "to": "lebenedettine@siglobal.it"})
    assert OutboundEmail.objects.filter(kind=OutboundEmail.Kind.NEWSLETTER_TEST).count() == 1


@pytest.mark.django_db
def test_campaign_with_unapproved_image_is_blocked(sender):
    from apps.media.models import Photo, PublicationStatus

    photo = Photo.objects.first()
    Photo.objects.filter(pk=photo.pk).update(publication_status=PublicationStatus.PENDING)
    campaign = make_campaign()
    campaign.body.append(("image", {"image": photo, "caption": ""}))
    campaign.save()
    campaign = Campaign.objects.get(pk=campaign.pk)
    with pytest.raises(services.NewsletterError, match="non autorizzate"):
        services.send_test(campaign, "lebenedettine@siglobal.it", sender)
