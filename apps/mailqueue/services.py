"""Coda email: accodamento transazionale, invio con lease, ritentativi e recupero dopo interruzioni.

Garanzia: nessun doppio invio. Ogni messaggio viene «preso in carico» in una transazione
separata prima della consegna SMTP; se il processo si interrompe a metà, al riavvio il
messaggio risulta «esito incerto» e non viene ripetuto in automatico (salvo le notifiche
interne marcate resend_if_uncertain, per le quali un eventuale doppione è innocuo).
"""

from __future__ import annotations

import logging
import smtplib
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, mailers
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import RETRY_DELAYS, DeliveryStatus, OutboundEmail

logger = logging.getLogger("benedettine")

LEASE_SECONDS = 120


def enqueue(*, kind, to, subject, body_text, body_html="", reply_to="", stream=OutboundEmail.Stream.TRANSACTIONAL,
            stay_request=None, idempotency_key=None, resend_if_uncertain=False, extra_headers=None, from_email="") -> OutboundEmail:
    """Accoda un'email. Da chiamare dentro la transazione che salva il dato di origine."""
    if idempotency_key:
        existing = OutboundEmail.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing
    row = OutboundEmail.objects.create(
        kind=kind,
        stream=stream,
        to=to,
        subject=subject,
        body_text=body_text,
        body_html=body_html,
        reply_to=reply_to,
        stay_request=stay_request,
        idempotency_key=idempotency_key,
        resend_if_uncertain=resend_if_uncertain,
        extra_headers=extra_headers or {},
        from_email=from_email,
        next_attempt_at=timezone.now(),
    )
    # Dopo il salvataggio: on_commit esegue subito se non c'è una transazione aperta.
    schedule_inline_processing()
    return row


def transactional_connection():
    return mailers["default"]


def newsletter_connection():
    return mailers["newsletter"]


def build_message(*, to, subject, body_text, body_html, from_email, reply_to, message_id, headers, connection):
    all_headers = {"Message-ID": message_id, "Auto-Submitted": "auto-generated"}
    all_headers.update(headers or {})
    message = EmailMultiAlternatives(
        subject=subject,
        body=body_text,
        from_email=from_email or settings.DEFAULT_FROM_EMAIL,
        to=[to],
        reply_to=[reply_to] if reply_to else None,
        headers=all_headers,
    )
    if body_html:
        message.attach_alternative(body_html, "text/html")
    return message


def is_permanent_error(exc: Exception) -> bool:
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        codes = [code for code, _msg in exc.recipients.values()]
        return all(500 <= code < 600 for code in codes)
    if isinstance(exc, smtplib.SMTPResponseException):
        return 500 <= exc.smtp_code < 600 and exc.smtp_code not in (421, 450, 451, 452)
    return False


def short_error(exc: Exception) -> str:
    text = f"{exc.__class__.__name__}: {exc}"
    return text[:480]


def _claim_one(now):
    with transaction.atomic():
        row = (
            OutboundEmail.objects.select_for_update(skip_locked=True)
            .filter(status__in=[DeliveryStatus.QUEUED, DeliveryStatus.RETRY])
            .filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now))
            .order_by("next_attempt_at", "pk")
            .first()
        )
        if row is None:
            return None
        row.status = DeliveryStatus.SENDING
        row.attempts += 1
        row.locked_until = now + timedelta(seconds=LEASE_SECONDS)
        row.save(update_fields=["status", "attempts", "locked_until", "updated_at"])
        return row


def send_claimed(row: OutboundEmail, connection=None, crash_hook=None) -> OutboundEmail:
    connection = connection or (
        newsletter_connection() if row.stream == OutboundEmail.Stream.NEWSLETTER else transactional_connection()
    )
    message = build_message(
        to=row.to,
        subject=row.subject,
        body_text=row.body_text,
        body_html=row.body_html,
        from_email=row.from_email,
        reply_to=row.reply_to,
        message_id=row.message_id,
        headers=row.extra_headers,
        connection=connection,
    )
    try:
        connection.send_messages([message])
    except Exception as exc:  # noqa: BLE001 - ogni errore SMTP va registrato
        now = timezone.now()
        row.last_error = short_error(exc)
        row.locked_until = None
        if is_permanent_error(exc) or row.attempts >= row.max_attempts:
            row.status = DeliveryStatus.FAILED
            row.next_attempt_at = None
        else:
            delay = RETRY_DELAYS[min(row.attempts - 1, len(RETRY_DELAYS) - 1)]
            row.status = DeliveryStatus.RETRY
            row.next_attempt_at = now + timedelta(seconds=delay)
        row.save(update_fields=["status", "last_error", "locked_until", "next_attempt_at", "updated_at"])
        logger.warning("email %s non inviata (tentativo %s): %s", row.pk, row.attempts, row.last_error)
        return row
    if crash_hook:
        crash_hook(row)
    row.status = DeliveryStatus.ACCEPTED
    row.sent_at = timezone.now()
    row.locked_until = None
    row.last_error = ""
    row.provider_detail = "Accettata dal server SMTP"
    row.save(update_fields=["status", "sent_at", "locked_until", "last_error", "provider_detail", "updated_at"])
    return row


def process_outbox(limit: int = 50, crash_hook=None) -> int:
    sent = 0
    connections = {}
    try:
        for _ in range(limit):
            row = _claim_one(timezone.now())
            if row is None:
                break
            if row.stream not in connections:
                connections[row.stream] = (
                    newsletter_connection() if row.stream == OutboundEmail.Stream.NEWSLETTER else transactional_connection()
                )
            send_claimed(row, connections[row.stream], crash_hook=crash_hook)
            sent += 1
    finally:
        for conn in connections.values():
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
    return sent


def recover_stale(now=None) -> int:
    """Messaggi rimasti «in invio» oltre il lease (processo interrotto)."""
    now = now or timezone.now()
    stale = OutboundEmail.objects.filter(status=DeliveryStatus.SENDING, locked_until__lt=now)
    count = 0
    for row in stale:
        if row.resend_if_uncertain:
            row.status = DeliveryStatus.RETRY
            row.next_attempt_at = now
            row.last_error = "Invio interrotto: nuovo tentativo automatico (casella interna)."
        else:
            row.status = DeliveryStatus.UNCERTAIN
            row.last_error = "Invio interrotto a metà: verificare la ricezione prima di reinviare."
        row.locked_until = None
        row.save(update_fields=["status", "next_attempt_at", "last_error", "locked_until", "updated_at"])
        count += 1
    return count


def requeue(row: OutboundEmail) -> OutboundEmail:
    """Nuovo tentativo deciso dall'operatore (errore o esito incerto)."""
    if row.status not in (DeliveryStatus.FAILED, DeliveryStatus.UNCERTAIN, DeliveryStatus.RETRY):
        return row
    row.status = DeliveryStatus.QUEUED
    row.next_attempt_at = timezone.now()
    row.max_attempts = max(row.max_attempts, row.attempts + 3)
    row.save(update_fields=["status", "next_attempt_at", "max_attempts", "updated_at"])
    return row


def schedule_inline_processing() -> None:
    """Senza worker permanente (anteprima su Vercel): elabora la coda dopo il commit corrente."""
    if not getattr(settings, "QUEUE_PROCESS_INLINE", False):
        return
    transaction.on_commit(run_queue_cycle_safely)


def run_queue_cycle(batch: int = 50, campaign_batch: int = 500) -> dict:
    """Un giro completo del worker: usato dal comando run_worker --once, dal cron e dal gestionale."""
    from apps.core.ratelimit import purge_old
    from apps.newsletter.services import (
        complete_finished_campaigns,
        process_campaigns,
        recover_stale_recipients,
        start_due_campaigns,
    )

    result = {"recuperati": recover_stale() + recover_stale_recipients()}
    result["campagne_avviate"] = start_due_campaigns()
    result["transazionali"] = process_outbox(limit=batch)
    result["destinatari_campagne"] = process_campaigns(limit=campaign_batch)
    result["campagne_completate"] = complete_finished_campaigns()
    purge_old()
    return result


def run_queue_cycle_safely() -> None:
    try:
        run_queue_cycle(batch=20, campaign_batch=200)
    except Exception:  # noqa: BLE001 - la richiesta dell'utente non deve fallire per la coda
        logger.exception("elaborazione immediata della coda non riuscita: riproverà il cron")
