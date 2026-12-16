"""Registrazione delle richieste: prima si salva e si assegna il riferimento, poi si conferma.

La notifica alla casella operativa e la ricevuta al richiedente sono accodate nella stessa
transazione: se l'invio fallisce, la richiesta resta registrata e l'errore è visibile in gestionale.
"""

import datetime

from django.db import IntegrityError, transaction
from django.template.loader import render_to_string

from apps.core.formatting import format_cents
from apps.core.siteinfo import get_site_info
from apps.mailqueue.models import OutboundEmail
from apps.mailqueue.services import enqueue
from apps.rates.models import DURATION_ORDER
from apps.rates.services import get_snapshot, lists_for_stay
from apps.rooms.models import RoomType

from .forms import PRIVACY_VERSION
from .models import StayRequest


def build_reference(obj: StayRequest) -> str:
    return f"BEN-{obj.created_at:%Y}-{obj.pk:05d}"


def _price_snapshot(room: RoomType | None, arrival, departure):
    lists = lists_for_stay(arrival, departure)
    snapshot = {"listini": [{"id": pl.pk, "nome": pl.name, "dal": pl.valid_from.isoformat()} for pl in lists]}
    if room is not None and len(lists) == 1:
        day_snapshot = get_snapshot(day=max(arrival, lists[0].valid_from))
        snapshot["camera"] = room.name
        snapshot["tariffe"] = {
            duration.label: format_cents(day_snapshot.price(room, duration)) for duration in DURATION_ORDER
            if day_snapshot.price(room, duration) is not None
        }
    return snapshot, len(lists) > 1


def create_stay_request(*, kind: str, data: dict, request=None) -> tuple[StayRequest, bool]:
    """Restituisce (richiesta, creata). Un secondo invio dello stesso modulo restituisce la prima."""
    token = data["submission_token"]
    existing = StayRequest.objects.filter(submission_token=token).first()
    if existing:
        return existing, False

    room = None
    if kind == StayRequest.Kind.INDIVIDUAL and data.get("preferred_room"):
        room = RoomType.objects.filter(code=data["preferred_room"]).first()
    preferences = ""
    if kind == StayRequest.Kind.DEPARTMENT and data.get("preferences"):
        names = dict(RoomType.objects.filter(code__in=data["preferences"]).values_list("code", "name"))
        preferences = ", ".join(names[c] for c in data["preferences"] if c in names)

    snapshot, spans = _price_snapshot(room, data["arrival"], data["departure"])
    info = get_site_info(None)

    try:
        with transaction.atomic():
            obj = StayRequest.objects.create(
                submission_token=token,
                kind=kind,
                full_name=data.get("full_name", ""),
                email=data["email"],
                category=data.get("category", ""),
                affiliation=data.get("affiliation", ""),
                department=data.get("department", ""),
                contact_name=data.get("contact_name", ""),
                guests=data.get("guests") or 1,
                rooms=data.get("rooms") or 1,
                arrival=data["arrival"],
                departure=data["departure"],
                preferred_room=room,
                preferences=preferences,
                notes=data.get("notes", ""),
                privacy_version=PRIVACY_VERSION,
                price_snapshot=snapshot,
                spans_price_lists=spans,
            )
            obj.reference = build_reference(obj)
            obj.save(update_fields=["reference"])
            _enqueue_emails(obj, info)
    except IntegrityError:
        # Doppio invio concorrente con lo stesso token: vale la prima richiesta registrata.
        return StayRequest.objects.get(submission_token=token), False
    return obj, True


def _enqueue_emails(obj: StayRequest, info):
    context = {"stay": obj, "info": info}
    notification_to = info.notification_email if info else "lebenedettine@siglobal.it"
    kind_label = "Dipartimento" if obj.kind == StayRequest.Kind.DEPARTMENT else "Individuale"
    enqueue(
        kind=OutboundEmail.Kind.STAY_NOTIFICATION,
        to=notification_to,
        reply_to=obj.email,
        subject=f"[{obj.reference}] Nuova richiesta di soggiorno · {kind_label}",
        body_text=render_to_string("stays/email/notification.txt", context),
        stay_request=obj,
        idempotency_key=f"stay:{obj.pk}:notifica",
        resend_if_uncertain=True,
    )
    enqueue(
        kind=OutboundEmail.Kind.STAY_RECEIPT,
        to=obj.email,
        reply_to=info.operational_email if info else "",
        subject=f"Richiesta ricevuta · riferimento {obj.reference}",
        body_text=render_to_string("stays/email/receipt.txt", context),
        body_html=render_to_string("stays/email/receipt.html", context),
        stay_request=obj,
        idempotency_key=f"stay:{obj.pk}:ricevuta",
    )


def stay_nights_label(arrival: datetime.date, departure: datetime.date) -> str:
    nights = (departure - arrival).days
    return "1 notte" if nights == 1 else f"{nights} notti"
