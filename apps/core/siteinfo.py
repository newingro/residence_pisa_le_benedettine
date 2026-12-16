"""Lettura dei dati ricorrenti (SiteInfo) coerente per tutta la richiesta."""

from .models import SiteInfo


def get_site_info(request=None):
    """Versione pubblicata; in modalità anteprima bozze, l'ultima revisione."""
    cache_attr = "_benedettine_siteinfo"
    if request is not None and hasattr(request, cache_attr):
        return getattr(request, cache_attr)
    obj = SiteInfo.objects.order_by("pk").first()
    if obj is not None:
        if request is not None and getattr(request, "preview_drafts", False):
            obj = obj.get_latest_revision_as_object()
        elif not obj.live:
            obj = obj.live_revision.as_object() if obj.live_revision_id else None
    if request is not None:
        setattr(request, cache_attr, obj)
    return obj
