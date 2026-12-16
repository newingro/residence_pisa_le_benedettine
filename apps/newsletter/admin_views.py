from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import services
from .models import Campaign, NewsletterSettings


def send_view(request, pk):
    if not request.user.has_perm("newsletter.view_campaign"):
        raise PermissionDenied
    campaign = get_object_or_404(Campaign, pk=pk)
    can_send = request.user.has_perm("newsletter.send_campaign")
    if request.method == "POST":
        # Il permesso di invio si controlla sempre lato server, a prescindere dai pulsanti mostrati.
        if not can_send:
            raise PermissionDenied
        action = request.POST.get("action")
        try:
            if action == "test":
                services.send_test(campaign, request.POST.get("to", ""), request.user)
                messages.success(request, "Prova accodata: arriverà all'indirizzo autorizzato entro pochi istanti.")
            elif action == "schedule":
                if request.POST.get("confirm") != "1":
                    raise services.NewsletterError("Spunta la conferma esplicita prima di programmare o inviare.")
                expected = int(request.POST.get("expected_count") or -1)
                when = None
                if request.POST.get("mode") == "later":
                    raw = request.POST.get("when", "")
                    when = parse_datetime(raw)
                    if when is None:
                        raise services.NewsletterError("Indica data e ora dell'invio programmato.")
                    if timezone.is_naive(when):
                        when = timezone.make_aware(when)
                    if when <= timezone.now():
                        raise services.NewsletterError("L'orario programmato deve essere nel futuro.")
                services.schedule(campaign, request.user, when=when, expected_count=expected)
                messages.success(
                    request,
                    "Campagna programmata." if when else "Invio avviato: il worker email consegna i messaggi in coda.",
                )
            elif action == "cancel":
                services.cancel(campaign, request.user)
                messages.success(request, "Programmazione annullata: la campagna è tornata in bozza.")
        except services.NewsletterError as exc:
            messages.error(request, str(exc))
        except ValueError:
            messages.error(request, "Dati non validi.")
        return redirect("newsletter_send", pk=campaign.pk)
    recipients = campaign.recipients.select_related("subscriber").order_by("pk")
    page = Paginator(recipients, 50).get_page(request.GET.get("p"))
    return render(
        request,
        "newsletter/admin/send.html",
        {
            "page_title": f"Invio · {campaign.title}",
            "campaign": campaign,
            "eligible_count": services.eligible_subscribers(campaign).count(),
            "test_recipients": NewsletterSettings.load().test_recipient_list,
            "can_send": can_send,
            "sender_ready": services.sender_ready(),
            "stats": services.campaign_stats(campaign),
            "page": page,
            "now": timezone.localtime(),
        },
    )
