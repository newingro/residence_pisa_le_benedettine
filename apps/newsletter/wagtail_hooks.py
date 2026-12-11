from django.urls import path, reverse
from wagtail import hooks
from wagtail.admin.ui.tables import Column
from wagtail.admin.menu import Menu, SubmenuMenuItem
from wagtail.admin.viewsets.model import ModelViewSet
from wagtail.admin.widgets.button import ListingButton
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from . import admin_views
from .models import Campaign, Subscriber, Suppression


class CampaignViewSet(SnippetViewSet):
    model = Campaign
    icon = "mail"
    menu_label = "Campagne"
    add_to_admin_menu = False
    url_prefix = "newsletter/campagne"
    list_display = [
        "title",
        "subject",
        Column("status", label="Stato", accessor="get_status_display"),
        Column("scheduled_at", label="Invio"),
    ]
    list_filter = ["status"]
    copy_view_enabled = True


class SubscriberViewSet(ModelViewSet):
    model = Subscriber
    icon = "user"
    menu_label = "Iscritti"
    add_to_admin_menu = False
    url_prefix = "newsletter/iscritti"
    list_display = [
        "email",
        Column("status", label="Stato", accessor="get_status_display"),
        "source",
        "privacy_version",
        "requested_at",
        "confirmed_at",
    ]
    list_filter = ["status"]
    search_fields = ["email"]
    inspect_view_enabled = True
    inspect_view_fields = ["email", "status", "source", "privacy_version", "requested_at", "confirmed_at", "unsubscribed_at"]
    # Nessun inserimento manuale: si entra solo con iscrizione volontaria e conferma.
    form_fields = ["status"]
    copy_view_enabled = False


class SuppressionViewSet(ModelViewSet):
    model = Suppression
    icon = "cross"
    menu_label = "Soppressioni"
    add_to_admin_menu = False
    url_prefix = "newsletter/soppressioni"
    list_display = ["email", Column("reason", label="Motivo", accessor="get_reason_display"), "note", "created_at"]
    list_filter = ["reason"]
    search_fields = ["email"]
    form_fields = ["email", "reason", "note"]
    copy_view_enabled = False


register_snippet(CampaignViewSet)


@hooks.register("register_admin_viewset")
def register_subscribers():
    return SubscriberViewSet("iscritti")


@hooks.register("register_admin_viewset")
def register_suppressions():
    return SuppressionViewSet("soppressioni")


@hooks.register("register_admin_menu_item")
def newsletter_menu():
    from apps.core.wagtail_hooks import PermMenuItem

    items = [
        PermMenuItem("Campagne", "/gestionale/newsletter/campagne/", icon_name="mail", order=1, perms=("newsletter.view_campaign",)),
        PermMenuItem("Iscritti", "/gestionale/newsletter/iscritti/", icon_name="user", order=2, perms=("newsletter.view_subscriber",)),
        PermMenuItem("Soppressioni", "/gestionale/newsletter/soppressioni/", icon_name="cross", order=3, perms=("newsletter.view_suppression",)),
    ]
    return SubmenuMenuItem("Newsletter", Menu(items=items), name="newsletter", icon_name="mail", order=600)


@hooks.register("register_admin_urls")
def newsletter_urls():
    return [path("newsletter/campagne/<int:pk>/invio/", admin_views.send_view, name="newsletter_send")]


@hooks.register("register_snippet_listing_buttons")
def campaign_send_button(snippet, user, next_url=None):
    if isinstance(snippet, Campaign):
        yield ListingButton("Invio e risultati", reverse("newsletter_send", args=[snippet.pk]), icon_name="mail", priority=5)


@hooks.register("register_snippet_action_menu_item")
def campaign_send_action(model):
    from wagtail.snippets.action_menu import ActionMenuItem

    if model is not Campaign:
        return None

    class SendMenuItem(ActionMenuItem):
        label = "Invio e risultati"
        name = "action-send"
        icon_name = "mail"
        order = 90

        def get_url(self, context):
            instance = context.get("instance")
            return reverse("newsletter_send", args=[instance.pk]) if instance and instance.pk else None

        def is_shown(self, context):
            return context.get("view") == "edit"

    return SendMenuItem(order=90)
