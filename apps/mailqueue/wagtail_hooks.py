from wagtail import hooks
from wagtail.admin.ui.tables import Column
from wagtail.admin.viewsets.model import ModelViewSet

from .models import OutboundEmail


class OutboundEmailViewSet(ModelViewSet):
    model = OutboundEmail
    icon = "mail"
    menu_label = "Coda email"
    add_to_settings_menu = True
    url_prefix = "impostazioni/coda-email"
    list_display = [
        "subject",
        "to",
        Column("kind", label="Tipo", accessor="get_kind_display"),
        Column("status", label="Stato", accessor="get_status_display"),
        "attempts",
        "last_error",
        "created_at",
    ]
    list_filter = ["status", "kind", "stream"]
    search_fields = ["to", "subject"]
    inspect_view_enabled = True
    inspect_view_fields = ["kind", "stream", "to", "subject", "status", "attempts", "last_error", "provider_detail",
                           "created_at", "sent_at", "delivered_at", "message_id", "body_text"]
    form_fields = ["status"]
    copy_view_enabled = False


@hooks.register("register_admin_viewset")
def register_outbox():
    return OutboundEmailViewSet("coda_email")


from django.urls import path, reverse  # noqa: E402
from wagtail.admin.views.generic import IndexView  # noqa: E402

from . import admin_views  # noqa: E402
from .models import CapturedEmail  # noqa: E402


class CapturedIndexView(IndexView):
    def get_edit_url(self, instance):
        return reverse("captured_email_detail", args=[instance.pk])

    def get_inspect_url(self, instance):
        return reverse("captured_email_detail", args=[instance.pk])


class CapturedEmailViewSet(ModelViewSet):
    model = CapturedEmail
    icon = "mail"
    menu_label = "Posta dell'anteprima"
    add_to_settings_menu = True
    url_prefix = "impostazioni/posta-anteprima"
    index_view_class = CapturedIndexView
    list_display = ["subject", "to", "mailer", "created_at"]
    list_filter = ["mailer"]
    search_fields = ["to", "subject"]
    form_fields = ["subject"]
    copy_view_enabled = False
    inspect_view_enabled = False


@hooks.register("register_admin_viewset")
def register_captured():
    return CapturedEmailViewSet("posta_anteprima")


@hooks.register("register_admin_urls")
def mailqueue_admin_urls():
    return [
        path("impostazioni/posta-anteprima/<int:pk>/leggi/", admin_views.captured_detail, name="captured_email_detail"),
        path("impostazioni/posta-anteprima/<int:pk>/html/", admin_views.captured_html, name="captured_email_html"),
        path("coda/elabora/", admin_views.process_queue_now, name="process_queue_now"),
    ]
