"""Gestionale: menu in italiano nell'ordine richiesto, bacheca operativa, anteprima bozze."""

from django.contrib import messages
from django.shortcuts import redirect
from django.templatetags.static import static
from django.urls import path, reverse
from django.utils.html import format_html
from django.views.decorators.http import require_POST
from laces.components import Component
from wagtail import hooks
from wagtail.admin.menu import Menu, MenuItem, SubmenuMenuItem
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from .audit import ACTIONS
from .models import SiteInfo
from .preview import SESSION_DATE_KEY, SESSION_KEY, SESSION_PRICE_LIST_KEY, is_verified_staff


class SiteInfoViewSet(SnippetViewSet):
    model = SiteInfo
    icon = "site"
    add_to_admin_menu = False
    menu_label = "Recapiti, orari e gestore"
    url_prefix = "impostazioni/recapiti"
    list_display = ["__str__", "live", "latest_revision_created_at"]


register_snippet(SiteInfoViewSet)


@hooks.register("register_log_actions")
def register_benedettine_actions(actions):
    for action, (label, message) in ACTIONS.items():
        actions.register_action(action, label, message)


@hooks.register("insert_global_admin_css")
def admin_css():
    return format_html('<link rel="stylesheet" href="{}">', static("admin/benedettine-admin.css"))


# --- Anteprima bozze ---------------------------------------------------------------------------


@require_POST
def preview_on(request):
    if not is_verified_staff(request):
        messages.error(request, "Anteprima disponibile solo al personale con accesso verificato.")
        return redirect("wagtailadmin_home")
    request.session[SESSION_KEY] = True
    request.session.pop(SESSION_PRICE_LIST_KEY, None)
    request.session.pop(SESSION_DATE_KEY, None)
    return redirect("/")


@require_POST
def preview_off(request):
    for key in (SESSION_KEY, SESSION_PRICE_LIST_KEY, SESSION_DATE_KEY):
        request.session.pop(key, None)
    target = request.POST.get("next") or reverse("wagtailadmin_home")
    if not target.startswith("/"):
        target = reverse("wagtailadmin_home")
    return redirect(target)


def site_info_edit(request):
    info = SiteInfo.objects.order_by("pk").first()
    if info is None:
        return redirect(reverse("wagtailsnippets_core_siteinfo:add"))
    return redirect(reverse("wagtailsnippets_core_siteinfo:edit", args=[info.pk]))


@hooks.register("register_admin_urls")
def core_admin_urls():
    return [
        path("anteprima/attiva/", preview_on, name="benedettine_preview_on"),
        path("anteprima/disattiva/", preview_off, name="benedettine_preview_off"),
        path("impostazioni/recapiti-orari/", site_info_edit, name="benedettine_siteinfo"),
    ]


# --- Menu --------------------------------------------------------------------------------------


class PermMenuItem(MenuItem):
    def __init__(self, *args, perms=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.perms = perms

    def is_shown(self, request):
        return all(request.user.has_perm(p) for p in self.perms)


@hooks.register("register_settings_menu_item")
def siteinfo_settings_item():
    return PermMenuItem(
        "Recapiti, orari e gestore", "/gestionale/impostazioni/recapiti-orari/", icon_name="site", order=1,
        perms=("core.change_siteinfo",),
    )


@hooks.register("register_settings_menu_item")
def activity_log_item():
    return PermMenuItem(
        "Registro attività", "/gestionale/reports/site-history/", icon_name="history", order=900,
        perms=("wagtailadmin.access_admin",),
    )


MAIN_ORDER = ["explorer", "camere", "tariffe", "mediateca", "richieste", "newsletter", "settings", "utenti"]


@hooks.register("construct_main_menu")
def reorganize_main_menu(request, menu_items):
    by_name = {item.name: item for item in menu_items}
    media_items = [by_name.pop(n) for n in ("images", "documents") if n in by_name]
    for name in ("reports", "help", "snippets"):
        by_name.pop(name, None)
    if media_items:
        by_name["mediateca"] = SubmenuMenuItem("Mediateca", Menu(items=media_items), name="mediateca", icon_name="image", order=400)
    ordered = [by_name.pop(n) for n in MAIN_ORDER if n in by_name]
    menu_items[:] = ordered + list(by_name.values())


@hooks.register("construct_settings_menu")
def tidy_settings_menu(request, menu_items):
    menu_items[:] = [item for item in menu_items if item.name not in ("users", "groups", "workflows", "workflow-tasks")]


# --- Bacheca -----------------------------------------------------------------------------------


class DashboardPanel(Component):
    order = 50

    def __init__(self, request, template, order, context_func):
        self.request = request
        self.template_name = template
        self.order = order
        self.context_func = context_func

    def get_context_data(self, parent_context=None):
        return {"request": self.request, **self.context_func(self.request)}


def _requests_context(request):
    from apps.mailqueue.models import PROBLEM_STATUSES, OutboundEmail
    from apps.stays.models import StayRequest

    if not request.user.has_perm("stays.view_stayrequest"):
        return {"hidden": True}
    return {
        "new_count": StayRequest.objects.filter(status=StayRequest.Status.NEW).count(),
        "latest": StayRequest.objects.filter(status__in=[StayRequest.Status.NEW, StayRequest.Status.IN_PROGRESS])[:6],
        "email_problems": OutboundEmail.objects.filter(status__in=PROBLEM_STATUSES).count(),
    }


def _rates_context(request):
    from apps.rates.models import PriceList
    from apps.rates.services import get_snapshot, upcoming_changes

    if not request.user.has_perm("rates.view_pricelist"):
        return {"hidden": True}
    snapshot = get_snapshot(day=request.today if hasattr(request, "today") else None)
    return {
        "current": snapshot.lists,
        "upcoming": list(upcoming_changes()),
        "drafts": list(PriceList.objects.filter(status=PriceList.Status.DRAFT)[:5]),
    }


def _drafts_context(request):
    from wagtail.models import Page

    from apps.rooms.models import RoomType

    pages = Page.objects.filter(depth__gt=1).filter(has_unpublished_changes=True).order_by("-latest_revision_created_at")[:10]
    info = SiteInfo.objects.first()
    snippets = []
    if info and info.has_unpublished_changes:
        snippets.append(("Recapiti, orari e gestore", reverse("benedettine_siteinfo")))
    for room in RoomType.objects.filter(has_unpublished_changes=True):
        snippets.append((f"Camera: {room.name}", reverse("wagtailsnippets_rooms_roomtype:edit", args=[room.pk])))
    from apps.media.models import Photo, PublicationStatus

    pending_media = Photo.objects.exclude(publication_status__in=[PublicationStatus.APPROVED, PublicationStatus.PLACEHOLDER]).count()
    return {"pages": pages, "snippets": snippets, "pending_media": pending_media}


def _campaigns_context(request):
    from apps.newsletter.models import Campaign, Subscriber

    if not request.user.has_perm("newsletter.view_campaign"):
        return {"hidden": True}
    return {
        "campaigns": Campaign.objects.filter(status__in=[Campaign.Status.DRAFT, Campaign.Status.SCHEDULED, Campaign.Status.SENDING])[:6],
        "subscribers": Subscriber.objects.filter(status=Subscriber.Status.ACTIVE).count(),
    }


def _preview_context(request):
    from apps.accounts import twofactor

    return {
        "preview_on": bool(request.session.get(SESSION_KEY)),
        "account_status": twofactor.account_status_label(request.user),
        "global_status": twofactor.global_status_label(),
        "has_2fa": twofactor.has_2fa(request.user),
    }


@hooks.register("construct_homepage_panels")
def operational_dashboard(request, panels):
    keep = [p for p in panels if p.__class__.__name__ in ("RecentEditsPanel", "LockedPagesPanel")]
    panels[:] = [
        DashboardPanel(request, "core/dashboard/preview.html", 5, _preview_context),
        DashboardPanel(request, "core/dashboard/requests.html", 10, _requests_context),
        DashboardPanel(request, "core/dashboard/rates.html", 20, _rates_context),
        DashboardPanel(request, "core/dashboard/drafts.html", 30, _drafts_context),
        DashboardPanel(request, "core/dashboard/campaigns.html", 40, _campaigns_context),
        *keep,
    ]


@hooks.register("construct_homepage_summary_items")
def no_summary(request, items):
    items.clear()
