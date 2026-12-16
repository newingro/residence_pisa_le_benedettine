import csv

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from apps.core.audit import audit
from apps.core.formatting import parse_euro
from apps.mailqueue.services import requeue

from .models import StayRequest, StayRequestNote


def _require(request, perm):
    if not request.user.has_perm(perm):
        raise PermissionDenied


def detail(request, pk):
    _require(request, "stays.view_stayrequest")
    stay = get_object_or_404(StayRequest.objects.select_related("preferred_room", "handled_by"), pk=pk)
    if request.method == "POST":
        _require(request, "stays.change_stayrequest")
        action = request.POST.get("action")
        if action == "status":
            new_status = request.POST.get("status")
            if new_status in StayRequest.Status.values and new_status != stay.status:
                old = stay.get_status_display()
                stay.status = new_status
                stay.handled_by = stay.handled_by or request.user
                stay.save(update_fields=["status", "handled_by", "updated_at"])
                audit(stay, "benedettine.richiesta.stato", request.user, {"da": old, "a": stay.get_status_display()})
                messages.success(request, f"Stato aggiornato: {stay.get_status_display()}.")
        elif action == "note":
            text = request.POST.get("text", "").strip()
            if text:
                StayRequestNote.objects.create(request=stay, author=request.user, text=text[:4000])
                audit(stay, "benedettine.richiesta.nota", request.user, {})
                messages.success(request, "Nota interna aggiunta.")
            else:
                messages.error(request, "La nota è vuota.")
        elif action == "quote":
            raw = request.POST.get("quote_amount", "").strip()
            try:
                stay.quote_amount_cents = parse_euro(raw) if raw else None
            except ValueError:
                messages.error(request, "Importo del preventivo non valido (es. 215,60).")
            else:
                from django.utils import timezone

                from apps.rates.models import PriceList

                list_id = request.POST.get("quote_price_list") or None
                stay.quote_price_list = PriceList.objects.filter(pk=list_id).first() if list_id else None
                stay.quote_sent_at = timezone.now() if stay.quote_amount_cents is not None else None
                stay.save(update_fields=["quote_amount_cents", "quote_price_list", "quote_sent_at", "updated_at"])
                messages.success(request, "Preventivo registrato: l'importo resta invariato anche se il listino cambia.")
        elif action == "retry":
            email = stay.emails.filter(pk=request.POST.get("email_id")).first()
            if email:
                requeue(email)
                audit(stay, "benedettine.email.ritentata", request.user, {"email": email.pk})
                messages.success(request, "Nuovo tentativo di invio accodato.")
        return redirect("stays_detail", pk=stay.pk)
    from apps.rates.models import PriceList

    return render(
        request,
        "stays/admin/detail.html",
        {
            "page_title": f"Richiesta {stay.reference}",
            "stay": stay,
            "notes": stay.internal_notes.select_related("author"),
            "emails": stay.emails.order_by("created_at"),
            "statuses": StayRequest.Status.choices,
            "price_lists": PriceList.objects.published().order_by("-valid_from")[:10],
            "can_change": request.user.has_perm("stays.change_stayrequest"),
        },
    )


def export_csv(request):
    _require(request, "stays.export_stayrequest")
    qs = StayRequest.objects.select_related("preferred_room").order_by("created_at")
    status = request.GET.get("status")
    if status in StayRequest.Status.values:
        qs = qs.filter(status=status)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="richieste-soggiorno.csv"'
    response["Cache-Control"] = "private, no-store"
    response.write("﻿")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(["Riferimento", "Tipo", "Stato", "Ricevuta", "Nome/Referente", "Email", "Categoria", "Afferenza/Dipartimento",
                     "Arrivo", "Partenza", "Ospiti", "Camere", "Camera preferita", "Preferenze", "Note"])
    for s in qs:
        writer.writerow([
            s.reference, s.get_kind_display(), s.get_status_display(), s.created_at.strftime("%d/%m/%Y %H:%M"),
            s.requester_name, s.email, s.get_category_display(), s.department or s.affiliation,
            s.arrival.strftime("%d/%m/%Y"), s.departure.strftime("%d/%m/%Y"), s.guests, s.rooms,
            s.preferred_room.name if s.preferred_room else "", s.preferences, s.notes,
        ])
    audit(request.user, "benedettine.richiesta.esportazione", request.user, {"righe": qs.count(), "stato": status or "tutti"})
    return response
