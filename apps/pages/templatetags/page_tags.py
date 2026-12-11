from django import template
from wagtail.models import Page, Site

from apps.rates.services import get_snapshot
from apps.rooms.models import RoomType

register = template.Library()


@register.simple_tag(takes_context=True)
def main_menu(context):
    request = context["request"]
    site = Site.find_for_request(request)
    if site is None:
        return []
    qs = site.root_page.get_children().filter(show_in_menus=True)
    if not getattr(request, "preview_drafts", False):
        qs = qs.live().public()
    return list(qs.specific())


@register.simple_tag(takes_context=True)
def site_root(context):
    request = context["request"]
    site = Site.find_for_request(request)
    return site.root_page if site else None


@register.simple_tag(takes_context=True)
def price_snapshot(context):
    """Unica lettura dei prezzi per tutta la richiesta: home, camere e blocchi coincidono."""
    return get_snapshot(context["request"])


@register.simple_tag(takes_context=True)
def published_rooms(context):
    request = context["request"]
    cache_attr = "_benedettine_rooms"
    if hasattr(request, cache_attr):
        return getattr(request, cache_attr)
    if getattr(request, "preview_drafts", False):
        rooms = [r.get_latest_revision_as_object() for r in RoomType.objects.order_by("sort_order", "pk")]
        rooms = [r for r in rooms if r.visible]
    else:
        rooms = list(RoomType.objects.published().select_related("photo"))
    setattr(request, cache_attr, rooms)
    return rooms


@register.simple_tag(takes_context=True)
def page_url_by_type(context, model_name, kind=None):
    """URL della prima pagina pubblicata di un tipo (es. modulo di richiesta individuale)."""
    from apps.pages.models import StayRequestPage

    request = context["request"]
    qs = StayRequestPage.objects.all() if model_name == "request" else Page.objects.none()
    if kind:
        qs = qs.filter(kind=kind)
    if not getattr(request, "preview_drafts", False):
        qs = qs.live()
    page = qs.first()
    return page.get_url(request) if page else ""


@register.filter
def is_ancestor_or_self(page, current):
    if current is None or page is None:
        return False
    return current.path.startswith(page.path)


@register.filter
def room_rates(snapshot, room):
    return snapshot.for_room(room)
