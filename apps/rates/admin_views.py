"""Gestionale delle tariffe: una sola griglia con base, ribasso e prezzi pubblici."""

import datetime

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core.formatting import format_basis_points, format_cents, parse_euro
from apps.core.preview import SESSION_DATE_KEY, SESSION_KEY, SESSION_PRICE_LIST_KEY
from apps.rooms.models import RoomType

from . import services
from .models import DURATION_ORDER, PriceList, apply_discount


def _require(request, perm):
    if not request.user.has_perm(perm):
        raise PermissionDenied


def index(request):
    _require(request, "rates.view_pricelist")
    today = services.today_rome()
    lists = list(PriceList.objects.select_related("published_by", "updated_by"))
    groups = {"in_vigore": [], "programmati": [], "bozze": [], "storico": []}
    for pl in lists:
        state = pl.state_on(today)
        if state == "In vigore":
            groups["in_vigore"].append(pl)
        elif state == "Programmato":
            groups["programmati"].append(pl)
        elif pl.status == PriceList.Status.DRAFT:
            groups["bozze"].append(pl)
        else:
            groups["storico"].append(pl)
    groups["programmati"].sort(key=lambda pl: pl.valid_from)
    return render(
        request,
        "rates/admin/index.html",
        {"page_title": "Tariffe", "groups": groups, "today": today, "can_add": request.user.has_perm("rates.add_pricelist")},
    )


def _grid(price_list):
    items = {(i.room_type_id, i.duration): i for i in price_list.items.all()}
    rows = []
    for room in RoomType.objects.order_by("sort_order", "pk"):
        cells = []
        for duration in DURATION_ORDER:
            item = items.get((room.pk, duration))
            base = item.base_cents if item else 0
            cells.append(
                {
                    "name": f"base-{room.pk}-{duration.value}",
                    "duration": duration,
                    "base": base,
                    "base_text": format_cents(base, symbol=False) if base else "",
                    "net": apply_discount(base, price_list.discount_bp),
                }
            )
        rows.append({"room": room, "cells": cells})
    return rows


def detail(request, pk):
    _require(request, "rates.view_pricelist")
    price_list = get_object_or_404(PriceList, pk=pk)
    services.ensure_items(price_list) if price_list.is_editable else None
    errors = {}
    form_values = {}
    if request.method == "POST":
        _require(request, "rates.change_pricelist")
        fields, bases, errors, form_values = _parse_form(request, price_list)
        if not errors:
            try:
                price_list = services.save_draft(
                    price_list,
                    fields=fields,
                    bases=bases,
                    user=request.user,
                    expected_version=int(request.POST.get("version", "0")),
                )
            except services.StaleVersionError as exc:
                messages.error(request, str(exc))
            except services.PriceListError as exc:
                messages.error(request, str(exc))
            except Exception as exc:  # errori di convalida del modello
                from django.core.exceptions import ValidationError

                if isinstance(exc, ValidationError):
                    for msg in exc.messages:
                        messages.error(request, msg)
                else:
                    raise
            else:
                messages.success(request, "Listino salvato. I prezzi pubblici sono stati ricalcolati dal prezzo base.")
                if request.POST.get("then") == "publish":
                    return redirect("rates_publish", pk=price_list.pk)
                return redirect("rates_detail", pk=price_list.pk)
        else:
            messages.error(request, "Il listino non è stato salvato: correggi i campi evidenziati.")
    grid = _grid(price_list)
    if form_values:
        for row in grid:
            for cell in row["cells"]:
                if cell["name"] in form_values:
                    cell["base_text"] = form_values[cell["name"]]
                cell["error"] = errors.get(cell["name"])
    return render(
        request,
        "rates/admin/detail.html",
        {
            "page_title": price_list.name,
            "price_list": price_list,
            "grid": grid,
            "errors": errors,
            "form_values": form_values,
            "today": services.today_rome(),
            "state": price_list.state_on(services.today_rome()),
            "discount_text": form_values.get("discount", format_basis_points(price_list.discount_bp).replace(" %", "")),
            "can_change": request.user.has_perm("rates.change_pricelist") and price_list.is_editable,
            "can_publish": request.user.has_perm("rates.publish_pricelist"),
            "can_add": request.user.has_perm("rates.add_pricelist"),
            "can_withdraw": request.user.has_perm("rates.publish_pricelist")
            and price_list.status == PriceList.Status.PUBLISHED
            and price_list.valid_from > services.today_rome(),
        },
    )


def _parse_form(request, price_list):
    post = request.POST
    errors, form_values, bases = {}, {}, {}
    fields = {}
    form_values["name"] = post.get("name", "").strip()
    form_values["valid_from"] = post.get("valid_from", "")
    form_values["valid_to"] = post.get("valid_to", "")
    form_values["discount"] = post.get("discount", "").strip()
    form_values["discount_label"] = post.get("discount_label", "").strip()
    form_values["public_note"] = post.get("public_note", "").strip()
    form_values["source_note"] = post.get("source_note", "").strip()
    if not form_values["name"]:
        errors["name"] = "Indica un nome per il listino."
    fields["name"] = form_values["name"]
    try:
        fields["valid_from"] = datetime.date.fromisoformat(form_values["valid_from"])
    except ValueError:
        errors["valid_from"] = "Indica la data di decorrenza."
    if form_values["valid_to"]:
        try:
            fields["valid_to"] = datetime.date.fromisoformat(form_values["valid_to"])
        except ValueError:
            errors["valid_to"] = "Data di fine non valida."
    else:
        fields["valid_to"] = None
    if fields.get("valid_to") and fields.get("valid_from") and fields["valid_to"] < fields["valid_from"]:
        errors["valid_to"] = "La fine non può precedere la decorrenza."
    try:
        discount_cents = parse_euro(form_values["discount"])  # 2,00 -> 200 (centesimi di punto)
        if discount_cents > 10000:
            raise ValueError
        fields["discount_bp"] = discount_cents
    except ValueError:
        errors["discount"] = "Ribasso non valido: usa un numero tra 0 e 100 con al massimo due decimali (es. 2,00)."
    fields["discount_label"] = form_values["discount_label"] or "Ribasso di gara"
    fields["public_note"] = form_values["public_note"]
    fields["source_note"] = form_values["source_note"]
    for room in RoomType.objects.all():
        for duration in DURATION_ORDER:
            name = f"base-{room.pk}-{duration.value}"
            raw = post.get(name, "").strip()
            form_values[name] = raw
            try:
                cents = parse_euro(raw)
                if cents <= 0:
                    raise ValueError
                bases[(room.pk, duration.value)] = cents
            except ValueError:
                errors[name] = f"Prezzo «{duration.label}» di «{room.name}» non valido."
    return fields, bases, errors, form_values


def publish_view(request, pk):
    _require(request, "rates.view_pricelist")
    price_list = get_object_or_404(PriceList, pk=pk)
    close_previous = request.POST.get("close_previous", "1" if request.method == "GET" else "") == "1"
    if request.method == "POST":
        _require(request, "rates.publish_pricelist")
        if request.POST.get("confirm") != "1":
            messages.error(request, "Spunta la conferma per pubblicare.")
        else:
            try:
                services.publish(
                    price_list, request.user, close_previous=close_previous,
                    expected_version=int(request.POST.get("version", "0")),
                )
            except services.PriceListError as exc:
                messages.error(request, str(exc))
                for err in exc.errors:
                    messages.error(request, err)
            else:
                price_list.refresh_from_db()
                verb = "programmato" if price_list.valid_from > services.today_rome() else "pubblicato"
                messages.success(request, f"Listino {verb}: {price_list.period_display()}.")
                return redirect("rates_detail", pk=price_list.pk)
    plan = services.plan_publish(price_list, close_previous=close_previous)
    comparison = services.compare(price_list)
    return render(
        request,
        "rates/admin/publish.html",
        {
            "page_title": f"Confronto e pubblicazione · {price_list.name}",
            "price_list": price_list,
            "plan": plan,
            "comparison": comparison,
            "close_previous": close_previous,
            "can_publish": request.user.has_perm("rates.publish_pricelist") and not plan.errors,
            "scheduled": price_list.valid_from > services.today_rome(),
        },
    )


@require_POST
def duplicate_view(request, pk):
    _require(request, "rates.add_pricelist")
    price_list = get_object_or_404(PriceList, pk=pk)
    copy = services.duplicate(price_list, request.user)
    messages.success(request, "Copia creata in bozza: modifica le tariffe o il ribasso, imposta la decorrenza e pubblica.")
    return redirect("rates_detail", pk=copy.pk)


@require_POST
def withdraw_view(request, pk):
    _require(request, "rates.publish_pricelist")
    price_list = get_object_or_404(PriceList, pk=pk)
    try:
        services.withdraw(price_list, request.user)
    except services.PriceListError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Listino ritirato: non entrerà in vigore.")
    return redirect("rates_detail", pk=pk)


@require_POST
def preview_view(request, pk):
    _require(request, "rates.view_pricelist")
    price_list = get_object_or_404(PriceList, pk=pk)
    request.session[SESSION_KEY] = True
    request.session[SESSION_PRICE_LIST_KEY] = price_list.pk
    day = max(price_list.valid_from, services.today_rome())
    request.session[SESSION_DATE_KEY] = day.isoformat()
    messages.info(request, f"Anteprima del sito con il listino «{price_list.name}» alla data {day:%d/%m/%Y}.")
    return redirect("/camere-e-tariffe/")


@require_POST
def new_view(request):
    _require(request, "rates.add_pricelist")
    source = PriceList.objects.published().order_by("-valid_from").first() or PriceList.objects.order_by("-pk").first()
    if source is None:
        copy = PriceList.objects.create(
            name="Nuovo listino", valid_from=services.today_rome() + datetime.timedelta(days=1),
            created_by=request.user, updated_by=request.user,
        )
        services.ensure_items(copy)
    else:
        copy = services.duplicate(source, request.user)
    return redirect(reverse("rates_detail", args=[copy.pk]))
