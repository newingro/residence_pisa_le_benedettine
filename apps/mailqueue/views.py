"""Webhook del provider di posta: esiti di consegna, rimbalzi e reclami.

Formato generico (adattabile al provider scelto):
POST /webhooks/email/  con intestazione X-Webhook-Token: <EMAIL_WEBHOOK_SECRET>
{"event": "delivered|bounced|complained|deferred", "message_id": "<...>", "permanent": true, "detail": "..."}
"""

import hmac
import json

from django.conf import settings
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

require_GET_or_POST = require_http_methods(["GET", "POST"])

from .models import DeliveryStatus, OutboundEmail


def apply_event(message_id: str, event: str, permanent: bool = True, detail: str = "") -> str:
    from apps.newsletter.models import CampaignRecipient, Suppression
    from apps.newsletter.services import suppress

    detail = (detail or "")[:480]
    now = timezone.now()
    target = OutboundEmail.objects.filter(message_id=message_id).first() or CampaignRecipient.objects.filter(message_id=message_id).first()
    if target is None:
        return "sconosciuto"
    is_campaign = isinstance(target, CampaignRecipient)
    target.provider_detail = f"{event}: {detail}".strip(": ")[:500]
    if event == "delivered":
        if target.status in (DeliveryStatus.ACCEPTED, DeliveryStatus.UNCERTAIN, DeliveryStatus.SENDING):
            target.status = DeliveryStatus.DELIVERED
            target.delivered_at = now
    elif event == "bounced":
        if permanent:
            target.status = DeliveryStatus.BOUNCED
            if is_campaign or target.stream == OutboundEmail.Stream.NEWSLETTER:
                suppress(target.email if is_campaign else target.to, Suppression.Reason.BOUNCE, note=detail)
    elif event == "complained":
        target.status = DeliveryStatus.COMPLAINED
        suppress(target.email if is_campaign else target.to, Suppression.Reason.COMPLAINT, note=detail)
    elif event == "deferred":
        pass
    else:
        return "evento non gestito"
    target.save()
    return "ok"


@csrf_exempt
@require_POST
def email_webhook(request):
    secret = settings.EMAIL_WEBHOOK_SECRET
    supplied = request.headers.get("X-Webhook-Token", "")
    if not secret or not hmac.compare_digest(secret, supplied):
        return JsonResponse({"errore": "non autorizzato"}, status=403)
    try:
        payload = json.loads(request.body.decode("utf-8"))
        events = payload if isinstance(payload, list) else [payload]
        results = [
            apply_event(str(e["message_id"]), str(e["event"]), bool(e.get("permanent", True)), str(e.get("detail", "")))
            for e in events
        ]
    except (ValueError, KeyError, TypeError):
        return JsonResponse({"errore": "formato non valido"}, status=400)
    return JsonResponse({"esiti": results})


@require_GET_or_POST
def cron_queue(request):
    """Vercel Cron: GET con «Authorization: Bearer <CRON_SECRET>». Esegue un giro della coda."""
    from .services import run_queue_cycle

    secret = settings.CRON_SECRET
    supplied = request.headers.get("Authorization", "")
    if not secret or not hmac.compare_digest(f"Bearer {secret}", supplied):
        return JsonResponse({"errore": "non autorizzato"}, status=401)
    return JsonResponse(run_queue_cycle(batch=200, campaign_batch=2000))
