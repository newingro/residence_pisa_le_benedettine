"""Limitatore di frequenza su database (condiviso fra i processi gunicorn e il worker)."""

import hashlib
from datetime import timedelta

from django.utils import timezone

from .models import RateLimitHit


def _key(scope: str, ident: str) -> str:
    digest = hashlib.sha256(ident.encode("utf-8")).hexdigest()[:40]
    return f"{scope}:{digest}"


def client_ip(request) -> str:
    # Dietro il proxy del server (Caddy) l'IP reale arriva in X-Forwarded-For.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def is_limited(scope: str, ident: str, limit: tuple[int, int]) -> bool:
    max_hits, window = limit
    since = timezone.now() - timedelta(seconds=window)
    return RateLimitHit.objects.filter(key=_key(scope, ident), created_at__gte=since).count() >= max_hits


def hit(scope: str, ident: str) -> None:
    RateLimitHit.objects.create(key=_key(scope, ident), created_at=timezone.now())


def reset(scope: str, ident: str) -> None:
    RateLimitHit.objects.filter(key=_key(scope, ident)).delete()


def purge_old(max_age_seconds: int = 24 * 3600) -> int:
    deleted, _ = RateLimitHit.objects.filter(
        created_at__lt=timezone.now() - timedelta(seconds=max_age_seconds)
    ).delete()
    return deleted
