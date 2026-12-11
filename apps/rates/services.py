"""Logica dei listini: lettura coerente, salvataggio unico, pubblicazione e confronto.

Regole chiave
- I prezzi pubblici si ricalcolano sempre dal prezzo base e dal ribasso del listino:
  salvare o ripubblicare più volte non riapplica il ribasso.
- Settimana e mese sono importi propri, mai moltiplicati dalla notte.
- Le date sono giorni di calendario nel fuso Europe/Rome.
- Un listino pubblicato non si modifica: si duplica, si cambia la copia e la si programma.
- Il database rifiuta periodi pubblicati sovrapposti per la stessa tipologia e durata.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.audit import audit
from apps.rooms.models import RoomType

from .models import DURATION_ORDER, Duration, PriceList, PriceListItem, apply_discount


class PriceListError(Exception):
    def __init__(self, message, errors=None):
        super().__init__(message)
        self.errors = errors or []


class StaleVersionError(PriceListError):
    pass


@dataclass
class RoomPrices:
    room: RoomType
    rates: list[tuple[str, str, int]]  # (codice durata, etichetta, centesimi)

    def get(self, duration):
        for code, _label, cents in self.rates:
            if code == duration:
                return cents
        return None


@dataclass
class PriceSnapshot:
    """Fotografia dei prezzi applicabili, letta una sola volta per richiesta."""

    day: datetime.date
    prices: dict[tuple[int, str], int] = field(default_factory=dict)
    lists: list[PriceList] = field(default_factory=list)
    is_draft_preview: bool = False

    @property
    def has_prices(self) -> bool:
        return bool(self.prices)

    @property
    def primary_list(self) -> PriceList | None:
        return self.lists[0] if self.lists else None

    @property
    def public_note(self) -> str:
        return self.primary_list.public_note if self.primary_list else ""

    def price(self, room: RoomType, duration: str) -> int | None:
        return self.prices.get((room.pk, duration))

    def for_room(self, room: RoomType) -> RoomPrices:
        rates = []
        for duration in DURATION_ORDER:
            cents = self.prices.get((room.pk, duration))
            if cents is not None:
                rates.append((duration.value, duration.label, cents))
        return RoomPrices(room=room, rates=rates)

    def rows(self, rooms) -> list[RoomPrices]:
        return [self.for_room(room) for room in rooms]

    def min_night(self) -> int | None:
        nights = [cents for (room_id, duration), cents in self.prices.items() if duration == Duration.NIGHT]
        return min(nights) if nights else None

    @property
    def version_key(self) -> str:
        return "-".join(f"{pl.pk}.{pl.version}" for pl in self.lists) or "nessuno"


def today_rome() -> datetime.date:
    return timezone.localdate()


def _published_snapshot(day: datetime.date) -> PriceSnapshot:
    items = (
        PriceListItem.objects.filter(
            price_list__status=PriceList.Status.PUBLISHED, published_period__contains=day
        )
        .select_related("price_list")
        .order_by("price_list__valid_from")
    )
    snapshot = PriceSnapshot(day=day)
    seen = {}
    for item in items:
        snapshot.prices[(item.room_type_id, item.duration)] = item.net_cents
        seen[item.price_list_id] = item.price_list
    snapshot.lists = sorted(seen.values(), key=lambda pl: pl.valid_from, reverse=True)
    return snapshot


def _list_snapshot(price_list: PriceList, day: datetime.date) -> PriceSnapshot:
    snapshot = PriceSnapshot(day=day, lists=[price_list], is_draft_preview=price_list.status != PriceList.Status.PUBLISHED)
    for item in price_list.items.all():
        snapshot.prices[(item.room_type_id, item.duration)] = apply_discount(item.base_cents, price_list.discount_bp)
    return snapshot


def get_snapshot(request=None, day: datetime.date | None = None) -> PriceSnapshot:
    """Prezzi applicabili. Una sola lettura per richiesta: home, camere e blocchi coincidono."""
    if request is not None and day is None and hasattr(request, "_price_snapshot"):
        return request._price_snapshot
    day = day or (getattr(request, "today", None) if request is not None else None) or today_rome()
    snapshot = None
    if request is not None and getattr(request, "preview_drafts", False):
        list_id = getattr(request, "preview_price_list_id", None)
        if list_id:
            price_list = PriceList.objects.filter(pk=list_id).first()
            if price_list:
                snapshot = _list_snapshot(price_list, day)
        if snapshot is None:
            snapshot = _published_snapshot(day)
            if not snapshot.has_prices:
                draft = PriceList.objects.filter(status=PriceList.Status.DRAFT).order_by("-updated_at").first()
                if draft:
                    snapshot = _list_snapshot(draft, day)
    if snapshot is None:
        snapshot = _published_snapshot(day)
    if request is not None:
        request._price_snapshot = snapshot
    return snapshot


def lists_for_stay(arrival: datetime.date, departure: datetime.date) -> list[PriceList]:
    """Listini pubblicati che coprono le notti del soggiorno (dall'arrivo al giorno prima della partenza)."""
    last_night = departure - datetime.timedelta(days=1)
    return list(
        PriceList.objects.published()
        .filter(valid_from__lte=last_night)
        .filter(models_q_valid_to_gte(arrival))
        .order_by("valid_from")
    )


def models_q_valid_to_gte(day):
    from django.db.models import Q

    return Q(valid_to__isnull=True) | Q(valid_to__gte=day)


def upcoming_changes(day: datetime.date | None = None):
    day = day or today_rome()
    return PriceList.objects.published().filter(valid_from__gt=day).order_by("valid_from")


# --- Modifica ---------------------------------------------------------------------------------


def ensure_items(price_list: PriceList) -> None:
    """Garantisce le 12 righe (4 tipologie × 3 durate) nel listino."""
    existing = {(i.room_type_id, i.duration) for i in price_list.items.all()}
    for room in RoomType.objects.order_by("sort_order", "pk"):
        for duration in DURATION_ORDER:
            if (room.pk, duration) not in existing:
                PriceListItem.objects.create(
                    price_list=price_list, room_type=room, duration=duration, base_cents=0, net_cents=0
                )


@transaction.atomic
def save_draft(price_list: PriceList, *, fields: dict, bases: dict, user, expected_version: int) -> PriceList:
    """Salva intestazione e tariffe in un'unica operazione, con controllo di versione."""
    locked = PriceList.objects.select_for_update().get(pk=price_list.pk)
    if locked.version != expected_version:
        raise StaleVersionError(
            "Un'altra persona ha salvato questo listino dopo che l'hai aperto. Ricarica la pagina: "
            "le tue modifiche non sono state applicate."
        )
    if not locked.is_editable:
        raise PriceListError("Un listino pubblicato non si modifica: duplicalo e programma la copia.")
    for name, value in fields.items():
        setattr(locked, name, value)
    locked.updated_by = user
    locked.version += 1
    locked.full_clean(exclude=["created_by", "updated_by", "published_by", "duplicated_from"])
    locked.save()
    items = {(i.room_type_id, i.duration): i for i in locked.items.select_for_update()}
    for key, base_cents in bases.items():
        item = items.get(key)
        if item is None:
            item = PriceListItem(price_list=locked, room_type_id=key[0], duration=key[1])
        item.base_cents = base_cents
        item.recompute(locked.discount_bp)
        item.save()
    # Anche le righe non toccate seguono un eventuale nuovo ribasso (sempre dalla base).
    for key, item in items.items():
        if key not in bases:
            item.recompute(locked.discount_bp)
            item.save(update_fields=["net_cents"])
    audit(locked, "benedettine.listino.salvato", user, {"versione": locked.version})
    return locked


@transaction.atomic
def duplicate(price_list: PriceList, user, *, valid_from: datetime.date | None = None) -> PriceList:
    start = valid_from or max(today_rome() + datetime.timedelta(days=1), price_list.valid_from + datetime.timedelta(days=1))
    copy = PriceList.objects.create(
        name=f"Copia di {price_list.name}",
        status=PriceList.Status.DRAFT,
        valid_from=start,
        valid_to=None,
        discount_bp=price_list.discount_bp,
        discount_label=price_list.discount_label,
        source_note=price_list.source_note,
        public_note=price_list.public_note,
        duplicated_from=price_list,
        created_by=user,
        updated_by=user,
    )
    for item in price_list.items.all():
        PriceListItem.objects.create(
            price_list=copy,
            room_type_id=item.room_type_id,
            duration=item.duration,
            base_cents=item.base_cents,
            net_cents=apply_discount(item.base_cents, copy.discount_bp),
        )
    ensure_items(copy)
    audit(copy, "benedettine.listino.duplicato", user, {"origine": price_list.pk})
    return copy


# --- Pubblicazione ----------------------------------------------------------------------------


@dataclass
class PublishPlan:
    errors: list[str]
    warnings: list[str]
    to_close: list[tuple[PriceList, datetime.date]]
    conflicts: list[PriceList]


def plan_publish(price_list: PriceList, *, close_previous: bool = True, today: datetime.date | None = None) -> PublishPlan:
    today = today or today_rome()
    errors, warnings, to_close, conflicts = [], [], [], []
    if price_list.status != PriceList.Status.DRAFT:
        errors.append("Si possono pubblicare solo i listini in bozza.")
    if price_list.valid_from < today:
        errors.append("La decorrenza non può essere nel passato: lo storico dei prezzi resta invariato.")
    if price_list.valid_to and price_list.valid_to < price_list.valid_from:
        errors.append("La data di fine precede la decorrenza.")
    rooms = list(RoomType.objects.filter(visible=True))
    items = {(i.room_type_id, i.duration): i for i in price_list.items.all()}
    for room in rooms:
        for duration in DURATION_ORDER:
            item = items.get((room.pk, duration))
            if item is None or item.base_cents <= 0:
                errors.append(f"Manca il prezzo base «{duration.label}» per «{room.name}».")
    others = PriceList.objects.published().exclude(pk=price_list.pk)
    new_start, new_end = price_list.valid_from, price_list.valid_to
    for other in others:
        other_end = other.valid_to
        overlaps = (other_end is None or other_end >= new_start) and (new_end is None or other.valid_from <= new_end)
        if not overlaps:
            continue
        can_close = (
            close_previous
            and other.valid_from < new_start
            and (new_end is None or (other_end is not None and other_end <= new_end))
        )
        if can_close:
            to_close.append((other, new_start - datetime.timedelta(days=1)))
        else:
            conflicts.append(other)
            errors.append(
                f"Il periodo si sovrappone al listino pubblicato «{other.name}» ({other.period_display()}). "
                "Modificare le date oppure scegliere di chiudere il listino precedente."
            )
    if new_end is not None:
        following = others.filter(valid_from__gt=new_end).exists()
        if not following:
            warnings.append(
                f"Dopo il {new_end:%d/%m/%Y} non risulta un listino programmato: il sito mostrerà "
                "«tariffe in aggiornamento» finché non ne viene pubblicato uno."
            )
    return PublishPlan(errors=errors, warnings=warnings, to_close=to_close, conflicts=conflicts)


@transaction.atomic
def publish(price_list: PriceList, user, *, close_previous: bool = True, expected_version: int | None = None) -> PriceList:
    # Serializza le pubblicazioni: un solo listino alla volta può cambiare lo stato pubblicato.
    list(PriceList.objects.select_for_update().filter(status=PriceList.Status.PUBLISHED))
    locked = PriceList.objects.select_for_update().get(pk=price_list.pk)
    if expected_version is not None and locked.version != expected_version:
        raise StaleVersionError("Il listino è stato modificato da un'altra persona: ricarica il confronto.")
    plan = plan_publish(locked, close_previous=close_previous)
    if plan.errors:
        raise PriceListError("Pubblicazione non possibile.", plan.errors)
    for other, new_end in plan.to_close:
        other.valid_to = new_end
        other.version += 1
        other.save(update_fields=["valid_to", "version", "updated_at"])
        other.items.update(published_period=other.period())
        audit(other, "benedettine.listino.chiuso", user, {"fino_al": new_end.isoformat(), "sostituito_da": locked.pk})
    ensure_items(locked)
    locked.status = PriceList.Status.PUBLISHED
    locked.published_at = timezone.now()
    locked.published_by = user
    locked.version += 1
    locked.save()
    try:
        with transaction.atomic():
            for item in locked.items.select_for_update():
                item.recompute(locked.discount_bp)
                item.published_period = locked.period()
                item.save(update_fields=["net_cents", "published_period"])
    except IntegrityError as exc:
        raise PriceListError(
            "Il database ha rifiutato la pubblicazione: esiste già un periodo pubblicato sovrapposto.",
            [str(exc).splitlines()[0]],
        ) from exc
    audit(
        locked,
        "benedettine.listino.pubblicato",
        user,
        {"dal": locked.valid_from.isoformat(), "al": locked.valid_to.isoformat() if locked.valid_to else None},
    )
    return locked


@transaction.atomic
def withdraw(price_list: PriceList, user) -> PriceList:
    locked = PriceList.objects.select_for_update().get(pk=price_list.pk)
    if locked.status != PriceList.Status.PUBLISHED or locked.valid_from <= today_rome():
        raise PriceListError("Si possono ritirare solo i listini programmati e non ancora in vigore.")
    locked.status = PriceList.Status.WITHDRAWN
    locked.version += 1
    locked.save(update_fields=["status", "version", "updated_at"])
    locked.items.update(published_period=None)
    audit(locked, "benedettine.listino.ritirato", user, {})
    return locked


def compare(price_list: PriceList, against_day: datetime.date | None = None):
    """Confronto prima/dopo: prezzi pubblici in vigore alla decorrenza (senza il nuovo) e nuovi prezzi."""
    day = against_day or price_list.valid_from
    before = _published_snapshot(day)
    if price_list.status == PriceList.Status.PUBLISHED and price_list in before.lists:
        before = _published_snapshot(day - datetime.timedelta(days=1))
    after = _list_snapshot(price_list, day)
    rows = []
    for room in RoomType.objects.order_by("sort_order", "pk"):
        cells = []
        for duration in DURATION_ORDER:
            old = before.prices.get((room.pk, duration))
            new = after.prices.get((room.pk, duration))
            cells.append(
                {
                    "duration": duration.label,
                    "old": old,
                    "new": new,
                    "delta": (new - old) if (old is not None and new is not None) else None,
                    "changed": old != new,
                }
            )
        rows.append({"room": room, "cells": cells})
    return {"before": before, "after": after, "rows": rows}
