from apps.core.preview import is_verified_staff

from .models import Photo


def can_view_private_media(request) -> bool:
    return request is not None and is_verified_staff(request)


def image_visible(request, image) -> bool:
    """Le immagini non autorizzate si vedono solo nel gestionale e nell'anteprima bozze."""
    if image is None:
        return False
    if image.is_public:
        return True
    if not can_view_private_media(request):
        return False
    return bool(getattr(request, "preview_drafts", False)) or request.path.startswith("/gestionale/")


def public_photos():
    from .models import PUBLIC_STATUSES

    return Photo.objects.filter(publication_status__in=PUBLIC_STATUSES)
