"""Iscrizione (doppia conferma), disiscrizione, soppressioni e invio delle campagne."""

from __future__ import annotations

import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from apps.core.audit import audit
from apps.mailqueue.models import DeliveryStatus, OutboundEmail
from apps.mailqueue.services import (
    LEASE_SECONDS,
    RETRY_DELAYS,
    build_message,
    enqueue,
    is_permanent_error,
    newsletter_connection,
    short_error,
)

from .models import Campaign, CampaignRecipient, NewsletterSettings, Subscriber, SubscriberEvent, Suppression, normalize_email
from .rendering import UNSUBSCRIBE_PLACEHOLDER, render_campaign, unapproved_images

logger = logging.getLogger("benedettine")

CONFIRM_SALT = "newsletter-conferma"
UNSUB_SALT = "newsletter-disiscrizione"
CONFIRM_MAX_AGE = 7 * 24 * 3600
MAX_ATTEMPTS = 5


class NewsletterError(Exception):
    pass


# --- Token -------------------------------------------------------------------------------------


def confirm_token(subscriber: Subscriber) -> str:
    return signing.dumps({"s": subscriber.pk, "n": subscriber.confirm_nonce}, salt=CONFIRM_SALT, compress=True)


def unsubscribe_token(subscriber: Subscriber) -> str:
    return signing.dumps({"s": subscriber.pk, "k": subscriber.token_key}, salt=UNSUB_SALT, compress=True)


def unsubscribe_url(subscriber: Subscriber) -> str:
    return settings.SITE_BASE_URL + reverse("newsletter_unsubscribe", args=[unsubscribe_token(subscriber)])


def subscriber_from_unsubscribe_token(token: str) -> Subscriber | None:
    try:
        data = signing.loads(token, salt=UNSUB_SALT)
    except signing.BadSignature:
        return None
    return Subscriber.objects.filter(pk=data.get("s"), token_key=data.get("k")).first()


# --- Iscrizione --------------------------------------------------------------------------------


def is_suppressed(email: str) -> bool:
    return Suppression.objects.filter(email=normalize_email(email)).exists()


@transaction.atomic
def request_subscription(email: str, *, source: str) -> Subscriber | None:
    """Iscrizione volontaria: crea o rinnova la richiesta e invia il link personale di conferma.

    Per non rivelare chi è iscritto, la risposta al visitatore è sempre la stessa.
    Rimbalzi e reclami restano soppressi: nessuna email parte verso quegli indirizzi.
    """
    email = normalize_email(email)
    suppression = Suppression.objects.filter(email=email).first()
    if suppression and suppression.reason in (Suppression.Reason.BOUNCE, Suppression.Reason.COMPLAINT, Suppression.Reason.MANUAL):
        return None
    cfg = NewsletterSettings.load()
    subscriber, _created = Subscriber.objects.select_for_update().get_or_create(
        email=email, defaults={"source": source, "privacy_version": cfg.privacy_version}
    )
    if subscriber.status == Subscriber.Status.ACTIVE:
        return subscriber
    if subscriber.status in (Subscriber.Status.BOUNCED, Subscriber.Status.COMPLAINED):
        return None
    subscriber.confirm_nonce = secrets.token_hex(8)
    subscriber.source = source
    subscriber.privacy_version = cfg.privacy_version
    if subscriber.status != Subscriber.Status.UNSUBSCRIBED:
        subscriber.status = Subscriber.Status.PENDING
    subscriber.save()
    SubscriberEvent.objects.create(subscriber=subscriber, event="richiesta", source=source, privacy_version=cfg.privacy_version)
    link = settings.SITE_BASE_URL + reverse("newsletter_confirm", args=[confirm_token(subscriber)])
    context = {"link": link, "privacy_version": cfg.privacy_version}
    enqueue(
        kind=OutboundEmail.Kind.NEWSLETTER_CONFIRM,
        to=email,
        subject="Conferma l'iscrizione alla newsletter del Residence Le Benedettine",
        body_text=render_to_string("newsletter/email/confirm.txt", context),
        body_html=render_to_string("newsletter/email/confirm.html", context),
        idempotency_key=f"newsletter:{subscriber.pk}:conferma:{subscriber.confirm_nonce}",
    )
    return subscriber


@transaction.atomic
def confirm_subscription(token: str) -> Subscriber | None:
    try:
        data = signing.loads(token, salt=CONFIRM_SALT, max_age=CONFIRM_MAX_AGE)
    except signing.BadSignature:
        return None
    subscriber = Subscriber.objects.select_for_update().filter(pk=data.get("s")).first()
    if subscriber is None:
        return None
    if subscriber.status == Subscriber.Status.ACTIVE:
        return subscriber
    if not subscriber.confirm_nonce or subscriber.confirm_nonce != data.get("n"):
        return None
    if subscriber.status in (Subscriber.Status.BOUNCED, Subscriber.Status.COMPLAINED):
        return None
    subscriber.status = Subscriber.Status.ACTIVE
    subscriber.confirmed_at = timezone.now()
    subscriber.unsubscribed_at = None
    subscriber.confirm_nonce = ""
    subscriber.save()
    # Una nuova conferma esplicita supera una precedente disiscrizione.
    Suppression.objects.filter(email=subscriber.email, reason=Suppression.Reason.UNSUBSCRIBED).delete()
    SubscriberEvent.objects.create(
        subscriber=subscriber, event="conferma", source=subscriber.source, privacy_version=subscriber.privacy_version
    )
    return subscriber


@transaction.atomic
def unsubscribe(subscriber: Subscriber, *, source: str = "link personale") -> Subscriber:
    subscriber = Subscriber.objects.select_for_update().get(pk=subscriber.pk)
    if subscriber.status in (Subscriber.Status.ACTIVE, Subscriber.Status.PENDING):
        subscriber.status = Subscriber.Status.UNSUBSCRIBED
        subscriber.unsubscribed_at = timezone.now()
        subscriber.confirm_nonce = ""
        subscriber.save()
        SubscriberEvent.objects.create(subscriber=subscriber, event="disiscrizione", source=source)
    Suppression.objects.get_or_create(email=subscriber.email, defaults={"reason": Suppression.Reason.UNSUBSCRIBED})
    return subscriber


@transaction.atomic
def suppress(email: str, reason: str, *, note: str = "", user=None) -> Suppression:
    email = normalize_email(email)
    suppression, created = Suppression.objects.get_or_create(email=email, defaults={"reason": reason, "note": note, "created_by": user})
    if not created and reason in (Suppression.Reason.BOUNCE, Suppression.Reason.COMPLAINT):
        suppression.reason = reason
        suppression.note = note or suppression.note
        suppression.save()
    status_map = {
        Suppression.Reason.BOUNCE: Subscriber.Status.BOUNCED,
        Suppression.Reason.COMPLAINT: Subscriber.Status.COMPLAINED,
        Suppression.Reason.UNSUBSCRIBED: Subscriber.Status.UNSUBSCRIBED,
        Suppression.Reason.MANUAL: Subscriber.Status.UNSUBSCRIBED,
    }
    subscriber = Subscriber.objects.select_for_update().filter(email=email).first()
    if subscriber:
        subscriber.status = status_map[reason]
        subscriber.save(update_fields=["status"])
        SubscriberEvent.objects.create(subscriber=subscriber, event=f"soppressione:{reason}", detail=note[:255])
    return suppression


# --- Campagne ----------------------------------------------------------------------------------


def eligible_subscribers(campaign: Campaign):
    suppressed = Suppression.objects.values("email")
    qs = Subscriber.objects.filter(status=Subscriber.Status.ACTIVE).exclude(email__in=suppressed)
    if campaign.audience == Campaign.Audience.SELECTED:
        qs = qs.filter(pk__in=campaign.selected_subscribers.values("pk"))
    return qs.order_by("pk")


def sender_ready() -> bool:
    return bool(settings.NEWSLETTER_FROM)


def _check_sendable(campaign: Campaign):
    if not sender_ready():
        raise NewsletterError("Mittente newsletter non configurato: le campagne reali richiedono mittente approvato e provider.")
    if not campaign.subject.strip():
        raise NewsletterError("Manca l'oggetto.")
    if not len(campaign.body):
        raise NewsletterError("La campagna non ha contenuto.")
    if unapproved_images(campaign):
        raise NewsletterError("La campagna usa immagini non autorizzate per la pubblicazione.")


def send_test(campaign: Campaign, to: str, user) -> OutboundEmail:
    to = normalize_email(to)
    allowed = NewsletterSettings.load().test_recipient_list
    if to not in allowed:
        raise NewsletterError("Indirizzo non autorizzato per le prove (vedi Impostazioni › Newsletter).")
    _check_sendable(campaign)
    rendered = render_campaign(campaign, unsubscribe_url=settings.SITE_BASE_URL + "/newsletter/#prova")
    row = enqueue(
        kind=OutboundEmail.Kind.NEWSLETTER_TEST,
        stream=OutboundEmail.Stream.NEWSLETTER,
        to=to,
        subject=f"[PROVA] {rendered.subject}",
        body_text=rendered.text,
        body_html=rendered.html,
        from_email=settings.NEWSLETTER_FROM,
    )
    audit(campaign, "benedettine.newsletter.prova", user, {"destinatario": to})
    return row


@transaction.atomic
def schedule(campaign: Campaign, user, *, when=None, expected_count: int) -> Campaign:
    """Programma (when futuro) o avvia subito (when=None). Richiede il conteggio confermato."""
    locked = Campaign.objects.select_for_update().get(pk=campaign.pk)
    if locked.status != Campaign.Status.DRAFT:
        raise NewsletterError("La campagna non è in bozza.")
    _check_sendable(locked)
    count = eligible_subscribers(locked).count()
    if count == 0:
        raise NewsletterError("Nessun iscritto confermato tra i destinatari scelti.")
    if count != expected_count:
        raise NewsletterError(f"Il numero di destinatari è cambiato ({count}): ricontrolla e conferma di nuovo.")
    now = timezone.now()
    rendered = render_campaign(locked)
    locked.rendered_subject = rendered.subject
    locked.rendered_html = rendered.html
    locked.rendered_text = rendered.text
    locked.scheduled_at = when or now
    locked.scheduled_by = user
    locked.confirmed_recipient_count = count
    locked.status = Campaign.Status.SCHEDULED
    locked.save()
    # L'elenco confermato viene fissato ora; iscrizione e soppressioni si riverificano all'invio.
    CampaignRecipient.objects.bulk_create(
        [
            CampaignRecipient(campaign=locked, subscriber=s, email=s.email, next_attempt_at=locked.scheduled_at)
            for s in eligible_subscribers(locked)
        ],
        ignore_conflicts=True,  # deduplicazione per indirizzo
    )
    if not (when and when > now):
        from apps.mailqueue.services import schedule_inline_processing

        schedule_inline_processing()
    action = "benedettine.newsletter.programmata" if when and when > now else "benedettine.newsletter.inviata"
    audit(locked, action, user, {"destinatari": count, "quando": locked.scheduled_at.isoformat()})
    return locked


@transaction.atomic
def cancel(campaign: Campaign, user) -> Campaign:
    locked = Campaign.objects.select_for_update().get(pk=campaign.pk)
    if locked.status != Campaign.Status.SCHEDULED:
        raise NewsletterError("Si può annullare solo una campagna programmata e non ancora avviata.")
    locked.status = Campaign.Status.DRAFT
    locked.scheduled_at = None
    locked.save()
    locked.recipients.filter(status=DeliveryStatus.QUEUED).delete()
    audit(locked, "benedettine.newsletter.annullata", user, {})
    return locked


def start_due_campaigns(now=None) -> int:
    now = now or timezone.now()
    started = 0
    for campaign_id in Campaign.objects.filter(status=Campaign.Status.SCHEDULED, scheduled_at__lte=now).values_list("pk", flat=True):
        with transaction.atomic():
            campaign = Campaign.objects.select_for_update(skip_locked=True).filter(pk=campaign_id, status=Campaign.Status.SCHEDULED).first()
            if campaign is None:
                continue
            campaign.status = Campaign.Status.SENDING
            campaign.started_at = now
            campaign.save(update_fields=["status", "started_at"])
            campaign.recipients.filter(status=DeliveryStatus.QUEUED).update(next_attempt_at=None)
            started += 1
    return started


def _claim_recipient(now):
    with transaction.atomic():
        row = (
            CampaignRecipient.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("campaign", "subscriber")
            .filter(campaign__status=Campaign.Status.SENDING, status__in=[DeliveryStatus.QUEUED, DeliveryStatus.RETRY])
            .filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now))
            .order_by("pk")
            .first()
        )
        if row is None:
            return None
        # Verifica dell'iscrizione e delle soppressioni nel momento dell'invio.
        subscriber = row.subscriber
        if subscriber is not None:
            subscriber = Subscriber.objects.select_for_update().get(pk=subscriber.pk)
        reason = ""
        if subscriber is None:
            reason = "Iscritto rimosso"
        elif subscriber.status != Subscriber.Status.ACTIVE:
            reason = f"Stato al momento dell'invio: {subscriber.get_status_display()}"
        elif Suppression.objects.filter(email=row.email).exists():
            reason = "Indirizzo soppresso"
        if reason:
            row.status = DeliveryStatus.EXCLUDED
            row.excluded_reason = reason
            row.save(update_fields=["status", "excluded_reason", "updated_at"])
            return row
        row.status = DeliveryStatus.SENDING
        row.attempts += 1
        row.locked_until = now + timedelta(seconds=LEASE_SECONDS)
        row.save(update_fields=["status", "attempts", "locked_until", "updated_at"])
        return row


def _send_recipient(row: CampaignRecipient, connection, crash_hook=None):
    campaign = row.campaign
    link = unsubscribe_url(row.subscriber)
    headers = {
        "List-Unsubscribe": f"<{link}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        "Precedence": "bulk",
    }
    message = build_message(
        to=row.email,
        subject=campaign.rendered_subject,
        body_text=campaign.rendered_text.replace(UNSUBSCRIBE_PLACEHOLDER, link),
        body_html=campaign.rendered_html.replace(UNSUBSCRIBE_PLACEHOLDER, link),
        from_email=settings.NEWSLETTER_FROM,
        reply_to="",
        message_id=row.message_id,
        headers=headers,
        connection=connection,
    )
    try:
        connection.send_messages([message])
    except Exception as exc:  # noqa: BLE001
        row.last_error = short_error(exc)
        row.locked_until = None
        if is_permanent_error(exc) or row.attempts >= MAX_ATTEMPTS:
            row.status = DeliveryStatus.FAILED
        else:
            row.status = DeliveryStatus.RETRY
            row.next_attempt_at = timezone.now() + timedelta(seconds=RETRY_DELAYS[min(row.attempts - 1, len(RETRY_DELAYS) - 1)])
        row.save(update_fields=["status", "last_error", "locked_until", "next_attempt_at", "updated_at"])
        return row
    if crash_hook:
        crash_hook(row)
    row.status = DeliveryStatus.ACCEPTED
    row.accepted_at = timezone.now()
    row.locked_until = None
    row.provider_detail = "Accettata dal server SMTP"
    row.save(update_fields=["status", "accepted_at", "locked_until", "provider_detail", "updated_at"])
    return row


def process_campaigns(limit: int = 100, throttle: float = 0.0, crash_hook=None) -> int:
    import time

    processed = 0
    connection = None
    try:
        for _ in range(limit):
            row = _claim_recipient(timezone.now())
            if row is None:
                break
            processed += 1
            if row.status == DeliveryStatus.EXCLUDED:
                continue
            if connection is None:
                connection = newsletter_connection()
            _send_recipient(row, connection, crash_hook=crash_hook)
            if throttle:
                time.sleep(throttle)
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:  # noqa: BLE001
                pass
    complete_finished_campaigns()
    return processed


def recover_stale_recipients(now=None) -> int:
    now = now or timezone.now()
    return CampaignRecipient.objects.filter(status=DeliveryStatus.SENDING, locked_until__lt=now).update(
        status=DeliveryStatus.UNCERTAIN,
        locked_until=None,
        last_error="Invio interrotto a metà: esito incerto, non ripetuto automaticamente per evitare doppie consegne.",
    )


def complete_finished_campaigns() -> int:
    done = 0
    pending = [DeliveryStatus.QUEUED, DeliveryStatus.RETRY, DeliveryStatus.SENDING]
    for campaign in Campaign.objects.filter(status=Campaign.Status.SENDING):
        if not campaign.recipients.filter(status__in=pending).exists():
            campaign.status = Campaign.Status.DONE
            campaign.completed_at = timezone.now()
            campaign.save(update_fields=["status", "completed_at"])
            done += 1
    return done


def campaign_stats(campaign: Campaign) -> list[tuple[str, str, int]]:
    from django.db.models import Count

    counts = dict(campaign.recipients.values_list("status").annotate(n=Count("pk")))
    return [(code, label, counts.get(code, 0)) for code, label in DeliveryStatus.choices if counts.get(code)]
