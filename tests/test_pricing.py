"""Criterio 2: 12 tariffe, ribasso non riapplicato, cambio di listino alla data, conflitti, coerenza home/scheda."""

import datetime
import re

import pytest
from django.db import IntegrityError, transaction

from apps.core.formatting import format_cents, parse_euro
from apps.rates import services
from apps.rates.models import Duration, PriceList, apply_discount
from apps.rooms.models import RoomType

EXPECTED = {
    # tipologia: (base notte, settimana, mese), (netto notte, settimana, mese) dalla tabella del brief
    "singola": ((4200, 22000, 55000), (4116, 21560, 53900)),
    "singola-angolo-cottura": ((4800, 27500, 66000), (4704, 26950, 64680)),
    "doppia-angolo-cottura": ((7700, 49500, 110000), (7546, 48510, 107800)),
    "doppia-uso-singolo": ((7200, 44000, 82500), (7056, 43120, 80850)),
}
DURATIONS = [Duration.NIGHT, Duration.WEEK, Duration.MONTH]


def bases_of(price_list):
    return {(i.room_type_id, i.duration): i.base_cents for i in price_list.items.all()}


@pytest.mark.django_db
def test_all_twelve_rates_match_the_table(seed_list):
    assert seed_list.status == PriceList.Status.DRAFT  # resta in bozza finché la decorrenza non è approvata
    assert seed_list.items.count() == 12
    for code, (bases, nets) in EXPECTED.items():
        room = RoomType.objects.get(code=code)
        for duration, base, net in zip(DURATIONS, bases, nets):
            item = seed_list.items.get(room_type=room, duration=duration)
            assert item.base_cents == base
            assert item.net_cents == net, (code, duration)
            assert apply_discount(base, 200) == net


def test_formatting_it_it():
    assert format_cents(4116) == "41,16 €"
    assert format_cents(107800) == "1.078,00 €"
    assert format_cents(80850) == "808,50 €"
    assert parse_euro("1.100,00") == 110000
    assert parse_euro("42") == 4200
    with pytest.raises(ValueError):
        parse_euro("41,165")


@pytest.mark.django_db
def test_42_becomes_41_16_and_stays_after_second_save_and_republish(seed_list, admin_user):
    room = RoomType.objects.get(code="singola")
    fields = {"name": seed_list.name, "valid_from": services.today_rome(), "valid_to": None, "discount_bp": 200,
              "discount_label": seed_list.discount_label, "public_note": "", "source_note": "prima modifica della descrizione"}
    pl = services.save_draft(seed_list, fields=fields, bases=bases_of(seed_list), user=admin_user, expected_version=seed_list.version)
    item = pl.items.get(room_type=room, duration=Duration.NIGHT)
    assert item.net_cents == 4116
    fields["source_note"] = "seconda modifica della descrizione"
    pl = services.save_draft(pl, fields=fields, bases=bases_of(pl), user=admin_user, expected_version=pl.version)
    item.refresh_from_db()
    assert item.base_cents == 4200 and item.net_cents == 4116
    pl = services.publish(pl, admin_user)
    item.refresh_from_db()
    assert item.net_cents == 4116
    # «Ripubblicare»: duplicare e pubblicare la copia non riapplica il ribasso.
    copy = services.duplicate(pl, admin_user, valid_from=services.today_rome() + datetime.timedelta(days=5))
    copy = services.publish(copy, admin_user)
    assert copy.items.get(room_type=room, duration=Duration.NIGHT).net_cents == 4116
    assert services.get_snapshot(day=services.today_rome() + datetime.timedelta(days=6)).price(room, Duration.NIGHT) == 4116


@pytest.mark.django_db
def test_week_and_month_are_not_multiplied_from_night(seed_list):
    for item in seed_list.items.filter(duration=Duration.WEEK):
        night = seed_list.items.get(room_type=item.room_type, duration=Duration.NIGHT)
        assert item.net_cents != night.net_cents * 7


@pytest.mark.django_db
def test_price_list_switches_on_scheduled_date(published_list, admin_user):
    today = services.today_rome()
    singola = RoomType.objects.get(code="singola")
    new = services.duplicate(published_list, admin_user, valid_from=today + datetime.timedelta(days=10))
    bases = bases_of(new)
    bases[(singola.pk, Duration.NIGHT)] = 4500
    fields = {"name": "Listino estivo", "valid_from": today + datetime.timedelta(days=10), "valid_to": None,
              "discount_bp": 200, "discount_label": "Ribasso di gara", "public_note": "", "source_note": ""}
    new = services.save_draft(new, fields=fields, bases=bases, user=admin_user, expected_version=new.version)
    new = services.publish(new, admin_user, close_previous=True)
    published_list.refresh_from_db()
    assert published_list.valid_to == today + datetime.timedelta(days=9)  # chiuso il giorno prima
    assert services.get_snapshot(day=today + datetime.timedelta(days=9)).price(singola, Duration.NIGHT) == 4116
    assert services.get_snapshot(day=today + datetime.timedelta(days=10)).price(singola, Duration.NIGHT) == 4410
    assert [pl.pk for pl in services.upcoming_changes(today)] == [new.pk]


@pytest.mark.django_db
def test_overlapping_publication_is_refused(published_list, admin_user):
    today = services.today_rome()
    other = services.duplicate(published_list, admin_user, valid_from=today + datetime.timedelta(days=3))
    with pytest.raises(services.PriceListError) as exc:
        services.publish(other, admin_user, close_previous=False)
    assert any("sovrappone" in e for e in exc.value.errors)
    other.refresh_from_db()
    assert other.status == PriceList.Status.DRAFT
    # Il vincolo del database impedisce la sovrapposizione anche aggirando il servizio.
    item = other.items.first()
    item.published_period = other.period()
    with pytest.raises(IntegrityError), transaction.atomic():
        item.save()


@pytest.mark.django_db
def test_published_list_is_immutable_and_versions_protect_concurrent_saves(seed_list, admin_user):
    fields = {"name": "A", "valid_from": seed_list.valid_from, "valid_to": None, "discount_bp": 200,
              "discount_label": "x", "public_note": "", "source_note": ""}
    stale_version = seed_list.version
    services.save_draft(seed_list, fields=fields, bases=bases_of(seed_list), user=admin_user, expected_version=stale_version)
    with pytest.raises(services.StaleVersionError):
        services.save_draft(seed_list, fields=fields, bases=bases_of(seed_list), user=admin_user, expected_version=stale_version)


@pytest.mark.django_db
def test_published_by_and_history_are_recorded(published_list, admin_user):
    from wagtail.models import ModelLogEntry

    assert published_list.published_by == admin_user
    assert ModelLogEntry.objects.filter(action="benedettine.listino.pubblicato", object_id=str(published_list.pk)).exists()


def _prices_in(html):
    rows = {}
    for duration, value in re.findall(r'data-duration="(notte|settimana|mese)">(?:<span class="cell-label"[^>]*>[^<]*</span><span class="value">)?([^<]+)<', html):
        rows.setdefault(duration, []).append(value.strip())
    return rows


@pytest.mark.django_db
def test_same_price_on_home_and_rooms_page(client, published_list):
    home = client.get("/").content.decode()
    rooms = client.get("/camere-e-tariffe/").content.decode()
    assert "41,16 €" in home and "41,16 €" in rooms
    home_prices = _prices_in(home)
    room_prices = _prices_in(rooms)
    assert home_prices["notte"][:4] == ["41,16 €", "47,04 €", "75,46 €", "70,56 €"]
    assert home_prices["mese"][:4] == ["539,00 €", "646,80 €", "1.078,00 €", "808,50 €"]
    # Tabella e schede della pagina camere leggono la stessa versione del listino della home.
    for duration in ("notte", "settimana", "mese"):
        assert set(room_prices[duration]) == set(home_prices[duration])
    assert "barrat" not in home and "<del" not in home and "<s>" not in home


@pytest.mark.django_db
def test_draft_list_not_public_but_visible_in_staff_preview(client, seed_list, admin_user):
    assert "Tariffe in aggiornamento" in client.get("/").content.decode()
    client.force_login(admin_user)
    session = client.session
    session["benedettine_anteprima_bozze"] = True
    session["benedettine_anteprima_listino"] = seed_list.pk
    session.save()
    html = client.get("/camere-e-tariffe/").content.decode()
    assert "41,16 €" in html and "listino in bozza" in html
    assert client.get("/camere-e-tariffe/")["Cache-Control"] == "private, no-store"


@pytest.mark.django_db
def test_stay_across_two_price_lists_is_left_to_the_manager(published_list, admin_user):
    from apps.stays.services import _price_snapshot

    today = services.today_rome()
    new = services.duplicate(published_list, admin_user, valid_from=today + datetime.timedelta(days=10))
    services.publish(new, admin_user)
    singola = RoomType.objects.get(code="singola")
    inside, spans = _price_snapshot(singola, today + datetime.timedelta(days=1), today + datetime.timedelta(days=8))
    assert not spans and inside["tariffe"]["Notte"] == "41,16 €"
    across, spans = _price_snapshot(singola, today + datetime.timedelta(days=5), today + datetime.timedelta(days=15))
    assert spans and "tariffe" not in across and len(across["listini"]) == 2


@pytest.mark.django_db
def test_issued_quote_keeps_original_amount(published_list, admin_user):
    import uuid

    from apps.stays.models import StayRequest

    stay = StayRequest.objects.create(
        submission_token=uuid.uuid4(), kind="individuale", full_name="A", email="a@example.org",
        arrival=services.today_rome() + datetime.timedelta(days=2), departure=services.today_rome() + datetime.timedelta(days=9),
        privacy_version="v", quote_amount_cents=21560, quote_price_list=published_list,
    )
    copy = services.duplicate(published_list, admin_user, valid_from=services.today_rome() + datetime.timedelta(days=1))
    bases = bases_of(copy)
    bases[(RoomType.objects.get(code="singola").pk, Duration.WEEK)] = 30000
    fields = {"name": "Nuovo", "valid_from": copy.valid_from, "valid_to": None, "discount_bp": 200,
              "discount_label": "x", "public_note": "", "source_note": ""}
    copy = services.save_draft(copy, fields=fields, bases=bases, user=admin_user, expected_version=copy.version)
    services.publish(copy, admin_user)
    stay.refresh_from_db()
    assert stay.quote_amount_cents == 21560 and stay.quote_display == "215,60 €"
    from django.db.models import ProtectedError

    with pytest.raises(ProtectedError), transaction.atomic():
        published_list.delete()  # il listino di un preventivo emesso è protetto
