import mimetypes
import posixpath
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.views.decorators.http import require_GET

from .access import can_view_private_media
from .models import Attachment, Photo, PhotoRendition


def _resolve_owner(path: str):
    if path.startswith("original_images/"):
        return Photo.objects.filter(file=path).first()
    if path.startswith("images/"):
        rendition = PhotoRendition.objects.select_related("image").filter(file=path).first()
        return rendition.image if rendition else None
    if path.startswith("documents/"):
        return Attachment.objects.filter(file=path).first()
    return None


@require_GET
def serve_media(request, path):
    """Unica porta d'accesso ai file caricati.

    Pubblici: immagini autorizzate (o segnaposto). Tutto il resto solo al personale verificato.
    I documenti pubblici passano dalla vista documenti di Wagtail (/documenti/...).
    """
    normalized = posixpath.normpath(path).lstrip("/")
    if normalized.startswith("..") or normalized != path:
        raise Http404
    owner = _resolve_owner(normalized)
    private_ok = can_view_private_media(request)
    if owner is None:
        raise Http404
    is_document = isinstance(owner, Attachment)
    public = (not is_document) and owner.is_public
    if not public and not private_ok:
        raise Http404
    full_path = Path(settings.MEDIA_ROOT) / normalized
    if not full_path.is_file():
        raise Http404
    content_type = mimetypes.guess_type(full_path.name)[0] or "application/octet-stream"
    if settings.MEDIA_ACCEL_REDIRECT_PREFIX:
        response = HttpResponse(content_type=content_type)
        response["X-Accel-Redirect"] = settings.MEDIA_ACCEL_REDIRECT_PREFIX.rstrip("/") + "/" + normalized
    else:
        response = FileResponse(full_path.open("rb"), content_type=content_type)
    if public:
        response["Cache-Control"] = "public, max-age=3600"
    else:
        response["Cache-Control"] = "private, no-store"
        response["X-Robots-Tag"] = "noindex, nofollow"
    response["X-Content-Type-Options"] = "nosniff"
    return response
