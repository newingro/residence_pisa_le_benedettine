from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.urls import path
from wagtail import hooks
from wagtail.admin.menu import Menu, SubmenuMenuItem

from . import views
from .models import SecuritySettings


@hooks.register("register_admin_urls")
def account_urls():
    return [
        path("2fa/", views.manage, name="twofactor_manage"),
        path("2fa/codici/", views.regenerate_codes, name="twofactor_regenerate"),
        path("2fa/disattiva/", views.disable, name="twofactor_disable"),
        path("utenti/sicurezza/", views.security_overview, name="security_overview"),
        path("utenti/sicurezza/<int:user_id>/reimposta/", views.reset_2fa, name="reset_2fa"),
        path("utenti/inviti/", views.invitation_list, name="invitation_list"),
        path("utenti/inviti/nuovo/", views.invitation_create, name="invitation_create"),
        path("utenti/inviti/<int:pk>/revoca/", views.invitation_revoke, name="invitation_revoke"),
    ]


@hooks.register("register_admin_menu_item")
def users_menu():
    from apps.core.wagtail_hooks import PermMenuItem

    items = [
        PermMenuItem("Utenti", "/gestionale/users/", icon_name="user", order=1, perms=("auth.change_user",)),
        PermMenuItem("Inviti", "/gestionale/utenti/inviti/", icon_name="mail", order=2, perms=("accounts.manage_staff",)),
        PermMenuItem("Ruoli e permessi", "/gestionale/groups/", icon_name="group", order=3, perms=("auth.change_group",)),
        PermMenuItem("Sicurezza degli account", "/gestionale/utenti/sicurezza/", icon_name="lock", order=4, perms=("accounts.manage_staff",)),
    ]
    return SubmenuMenuItem("Utenti", Menu(items=items), name="utenti", icon_name="group", order=10500)


@hooks.register("register_account_menu_item")
def twofactor_account_item(request):
    from . import twofactor

    return {
        "url": "/gestionale/2fa/",
        "label": "Verifica in due passaggi",
        "help_text": twofactor.account_status_label(request.user),
    }


@receiver(pre_save, sender=SecuritySettings)
def audit_enforcement_change(sender, instance, **kwargs):
    if not instance.pk:
        return
    previous = SecuritySettings.objects.filter(pk=instance.pk).values_list("require_2fa", flat=True).first()
    if previous is not None and previous != instance.require_2fa:
        from apps.core.middleware import current_user

        views.security_settings_changed(current_user.get(), instance.require_2fa)
