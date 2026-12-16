"""Ambiente E2E: 40 iscritti confermati e una campagna avviata subito (prova di interruzione)."""
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

assert "e2e" in settings.DATABASES["default"]["NAME"]
from apps.newsletter import services  # noqa: E402
from apps.newsletter.models import Campaign, Subscriber  # noqa: E402

run = os.environ["RUN_ID"]
for i in range(40):
    email = f"iscritto{i:02d}.{run}@example.org"
    s = services.request_subscription(email, source="prova E2E")
    s.refresh_from_db()
    services.confirm_subscription(services.confirm_token(s))
# Solo gli iscritti di questa esecuzione.
campaign = Campaign.objects.create(
    title=f"Prova interruzione {run}", subject=f"Prova interruzione {run}", preheader="Prova",
    body=[{"type": "paragraph", "value": "<p>Messaggio di prova.</p>"}],
    audience=Campaign.Audience.SELECTED,
)
campaign.selected_subscribers.set(Subscriber.objects.filter(email__endswith=f".{run}@example.org"))
campaign.save()  # ParentalManyToManyField: la selezione si salva con la campagna
admin = get_user_model().objects.get(email="admin.e2e@example.org")
services.schedule(campaign, admin, when=None, expected_count=40)
print(campaign.pk)
