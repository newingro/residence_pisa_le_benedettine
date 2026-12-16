from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from .models import RoomType


class RoomTypeViewSet(SnippetViewSet):
    model = RoomType
    icon = "home"
    menu_label = "Camere"
    menu_name = "camere"
    menu_order = 200
    add_to_admin_menu = True
    url_prefix = "camere"
    list_display = ["name", "occupancy", "kitchenette", "visible", "live"]
    ordering = ["sort_order", "pk"]


register_snippet(RoomTypeViewSet)
