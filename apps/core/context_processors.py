from django.conf import settings
from django.utils.functional import SimpleLazyObject

from .siteinfo import get_site_info


def site(request):
    return {
        "site_info": SimpleLazyObject(lambda: get_site_info(request)),
        "environment_label": settings.SITE_ENVIRONMENT_LABEL,
        "preview_drafts": getattr(request, "preview_drafts", False),
        "site_base_url": settings.SITE_BASE_URL,
    }
