"""Prepara la base dati E2E (mai quella di anteprima): listino pubblicato da oggi,
utenti di prova con password casuale scritta solo nel file indicato da E2E_SECRETS_FILE."""

import json
import os
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group

assert "e2e" in settings.DATABASES["default"]["NAME"], "Usare solo con la base dati E2E"

from apps.accounts.models import NEWSLETTER_SENDER_GROUP  # noqa: E402
from apps.newsletter.models import NewsletterSettings  # noqa: E402
from apps.rates import services  # noqa: E402
from apps.rates.models import PriceList  # noqa: E402

pl = PriceList.objects.get(name__startswith="Listino di riferimento")
if pl.status == PriceList.Status.DRAFT:
    pl.valid_from = services.today_rome()
    pl.save()
    services.publish(pl, None)

users = {}
for email, groups in (
    ("admin.e2e@example.org", ["Amministratori", "Gestori", NEWSLETTER_SENDER_GROUP]),
    ("gestore.e2e@example.org", ["Gestori"]),
):
    password = secrets.token_urlsafe(18)
    user, _ = get_user_model().objects.get_or_create(username=email, defaults={"email": email, "first_name": "E2E", "last_name": email.split(".")[0]})
    user.set_password(password)
    user.save()
    user.groups.set([Group.objects.get(name=g) for g in groups])
    users[email] = password

cfg = NewsletterSettings.load()
cfg.test_recipients = "lebenedettine@siglobal.it\nadmin.e2e@example.org"
cfg.save()

with open(os.environ["E2E_SECRETS_FILE"], "w") as fh:
    json.dump(users, fh)
print("E2E pronto")
