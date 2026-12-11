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
