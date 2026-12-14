from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import CapturedEmail
from .services import run_queue_cycle


def captured_detail(request, pk):
    if not request.user.has_perm("mailqueue.view_capturedemail"):
        raise PermissionDenied
    email = get_object_or_404(CapturedEmail, pk=pk)
    return render(request, "mailqueue/admin/captured_detail.html", {"page_title": email.subject, "email": email})


def captured_html(request, pk):
    if not request.user.has_perm("mailqueue.view_capturedemail"):
        raise PermissionDenied
    email = get_object_or_404(CapturedEmail, pk=pk)
    response = HttpResponse(email.body_html or "<p>Nessuna versione HTML.</p>")
    # Contenuto mostrato in isolamento: niente script, niente moduli, niente accesso alla sessione.
    response["Content-Security-Policy"] = "sandbox allow-popups allow-popups-to-escape-sandbox; default-src 'none'; img-src * data:; style-src 'unsafe-inline'"
    response["X-Frame-Options"] = "SAMEORIGIN"
    return response


@require_POST
def process_queue_now(request):
    if not request.user.has_perm("mailqueue.view_outboundemail"):
        raise PermissionDenied
    result = run_queue_cycle(batch=100, campaign_batch=1000)
    messages.success(
        request,
        f"Coda elaborata: {result['transazionali']} email, {result['destinatari_campagne']} destinatari di campagne, "
        f"{result['campagne_avviate']} campagne avviate.",
    )
    target = request.POST.get("next") or "/gestionale/"
    return redirect(target if target.startswith("/gestionale/") else "/gestionale/")
