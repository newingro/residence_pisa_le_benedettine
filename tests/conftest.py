
import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command

from apps.accounts.models import NEWSLETTER_SENDER_GROUP
from apps.rates import services as rates
from apps.rates.models import PriceList

PASSWORD = "Una-password-di-prova-2026"


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    with django_db_blocker.unblock():
        if not PriceList.objects.exists():
            call_command("seed_anteprima", assets="/percorso/inesistente", verbosity=0)


@pytest.fixture
def make_user(db):
    def _make(email, *groups):
        user = get_user_model().objects.create_user(username=email, email=email, password=PASSWORD, first_name="Prova", last_name="Utente")
        user.groups.set([Group.objects.get(name=g) for g in groups])
        return user
    return _make


@pytest.fixture
def manager(make_user):
    return make_user("gestore@example.org", "Gestori")


@pytest.fixture
def admin_user(make_user):
    return make_user("admin@example.org", "Amministratori", "Gestori")


@pytest.fixture
def sender(make_user):
    return make_user("invio@example.org", "Gestori", NEWSLETTER_SENDER_GROUP)


@pytest.fixture
def seed_list(db):
    return PriceList.objects.get(name__startswith="Listino di riferimento")


@pytest.fixture
def published_list(seed_list, admin_user):
    """Il listino di riferimento pubblicato da oggi (solo nella base dati di test)."""
    seed_list.valid_from = rates.today_rome()
    seed_list.save()
    return rates.publish(seed_list, admin_user)


def login(client, user):
    client.force_login(user)
    return client
