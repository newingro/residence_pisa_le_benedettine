from django.urls import path
from wagtail import hooks
from wagtail.admin.menu import MenuItem

from . import admin_views


class RatesMenuItem(MenuItem):
    def is_shown(self, request):
        return request.user.has_perm("rates.view_pricelist")


@hooks.register("register_admin_menu_item")
def rates_menu():
    return RatesMenuItem("Tariffe", "/gestionale/tariffe/", name="tariffe", icon_name="table", order=300)


@hooks.register("register_admin_urls")
def rates_urls():
    return [
        path("tariffe/", admin_views.index, name="rates_index"),
        path("tariffe/nuovo/", admin_views.new_view, name="rates_new"),
        path("tariffe/<int:pk>/", admin_views.detail, name="rates_detail"),
        path("tariffe/<int:pk>/pubblica/", admin_views.publish_view, name="rates_publish"),
        path("tariffe/<int:pk>/duplica/", admin_views.duplicate_view, name="rates_duplicate"),
        path("tariffe/<int:pk>/ritira/", admin_views.withdraw_view, name="rates_withdraw"),
        path("tariffe/<int:pk>/anteprima/", admin_views.preview_view, name="rates_preview"),
    ]
