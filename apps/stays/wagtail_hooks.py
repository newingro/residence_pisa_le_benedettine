from django.urls import path, reverse
from wagtail import hooks
from wagtail.admin.ui.tables import Column, StatusTagColumn
from wagtail.admin.viewsets.model import ModelViewSet
from wagtail.admin.views.generic import IndexView

from . import admin_views
from .models import StayRequest


class NotificationColumn(Column):
    def get_value(self, instance):
        email = instance.notification
        return email.get_status_display() if email else "—"


class StayIndexView(IndexView):
    def get_edit_url(self, instance):
        return reverse("stays_detail", args=[instance.pk])

    def get_inspect_url(self, instance):
        return reverse("stays_detail", args=[instance.pk])

    def get_header_more_buttons(self):
        from wagtail.admin.widgets.button import Button

        buttons = list(super().get_header_more_buttons())
        if self.request.user.has_perm("stays.export_stayrequest"):
            buttons.append(Button("Esporta CSV", url=reverse("stays_export"), icon_name="download", priority=10))
        return buttons


class StayRequestViewSet(ModelViewSet):
    model = StayRequest
    icon = "mail"
    menu_label = "Richieste"
    menu_name = "richieste"
    menu_order = 500
    add_to_admin_menu = True
    url_prefix = "richieste"
    index_view_class = StayIndexView
    list_display = [
        "reference",
        "requester_name",
        Column("kind", label="Tipo", accessor="get_kind_display"),
        Column("arrival", label="Arrivo"),
        Column("departure", label="Partenza"),
        StatusTagColumn("status", label="Stato", accessor="get_status_display", primary=lambda r: r.status == StayRequest.Status.NEW),
        NotificationColumn("notifica", label="Notifica email"),
        Column("created_at", label="Ricevuta"),
    ]
    list_filter = ["status", "kind", "spans_price_lists", "created_at"]
    search_fields = ["reference", "full_name", "email", "department", "contact_name", "affiliation"]
    form_fields = ["status"]
    copy_view_enabled = False
    inspect_view_enabled = False
    list_per_page = 30


@hooks.register("register_admin_viewset")
def register_stays_viewset():
    return StayRequestViewSet("richieste")


@hooks.register("register_admin_urls")
def stays_urls():
    return [
        path("richieste/<int:pk>/scheda/", admin_views.detail, name="stays_detail"),
        path("richieste/esporta.csv", admin_views.export_csv, name="stays_export"),
    ]
