from django.conf import settings
from django.http import HttpResponse
from django.urls import include, path, re_path
from django.views.generic import RedirectView
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.contrib.sitemaps.views import sitemap
from wagtail.documents import urls as wagtaildocs_urls

from apps.accounts import views as account_views
from apps.mailqueue.views import cron_queue, email_webhook
from apps.media.views import serve_media
from apps.newsletter import views as newsletter_views


def robots(request):
    lines = ["User-agent: *"]
    if settings.SITE_ENVIRONMENT_LABEL:
        lines.append("Disallow: /")
    else:
        lines += ["Disallow: /gestionale/", "Disallow: /newsletter/conferma/", "Disallow: /newsletter/disiscrizione/",
                  f"Sitemap: {settings.SITE_BASE_URL}/sitemap.xml"]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


def healthz(request):
    return HttpResponse("ok", content_type="text/plain")


urlpatterns = [
    path("healthz/", healthz),
    path("robots.txt", robots),
    path("sitemap.xml", sitemap),
    # Accesso, inviti e 2FA (prima delle URL di Wagtail)
    path("gestionale/login/", account_views.RateLimitedLoginView.as_view(), name="wagtailadmin_login"),
    path("gestionale/primo-accesso/", account_views.bootstrap_admin, name="bootstrap_admin"),
    path("gestionale/invito/<str:token>/", account_views.accept_invitation, name="accept_invitation"),
    path("gestionale/2fa/verifica/", account_views.verify, name="twofactor_verify"),
    path("gestionale/2fa/configura/", account_views.setup, name="twofactor_setup"),
    path("gestionale/2fa/recupero/", account_views.recovery, name="twofactor_recovery"),
    path("gestionale/users/add/", account_views.users_add_redirect),
    path("gestionale/", include(wagtailadmin_urls)),
    path("documenti/", include(wagtaildocs_urls)),
    re_path(r"^media/(?P<path>.+)$", serve_media, name="serve_media"),
    path("newsletter/conferma/<str:token>/", newsletter_views.confirm, name="newsletter_confirm"),
    path("newsletter/disiscrizione/<str:token>/", newsletter_views.unsubscribe_view, name="newsletter_unsubscribe"),
    path("webhooks/email/", email_webhook, name="email_webhook"),
    path("cron/coda-email/", cron_queue, name="cron_queue"),
    path("admin/", RedirectView.as_view(url="/gestionale/", permanent=False)),
    path("", include(wagtail_urls)),
]
