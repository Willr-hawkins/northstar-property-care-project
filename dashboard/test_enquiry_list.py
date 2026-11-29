import pytest
from django.urls import reverse

from enquiries.models import Enquiry
from services.models import Service

pytestmark = pytest.mark.django_db

LIST_URL = reverse("dashboard:enquiries")


def make_enquiry(**kwargs):
    defaults = {
        "name": "Sam Example",
        "email": "sam@example.com",
        "postcode": "BS8 1AA",
        "project_description": "Kitchen extension.",
    }
    defaults.update(kwargs)
    return Enquiry.objects.create(**defaults)


def names(response):
    return [e.name for e in response.context["enquiries"]]


# --- Access --------------------------------------------------------------------

def test_list_requires_sign_in(client):
    assert client.get(LIST_URL).status_code == 302


def test_list_forbidden_for_non_staff(client, user):
    client.force_login(user)
    assert client.get(LIST_URL).status_code == 403


# --- Listing and pagination ------------------------------------------------------

def test_lists_newest_first_ten_per_page(staff_client):
    for i in range(12):
        make_enquiry(name=f"Customer {i:02d}")
    first = staff_client.get(LIST_URL)
    assert len(names(first)) == 10
    assert names(first)[0] == "Customer 11"
    assert names(staff_client.get(LIST_URL, {"page": 2})) == ["Customer 01", "Customer 00"]


def test_out_of_range_page_shows_last_page(staff_client):
    make_enquiry()
    response = staff_client.get(LIST_URL, {"page": 99})
    assert response.status_code == 200
    assert names(response) == ["Sam Example"]


def test_pagination_links_keep_filters(staff_client):
    for i in range(12):
        make_enquiry(name=f"Customer {i:02d}", status="new")
    content = staff_client.get(LIST_URL, {"status": "new"}).content.decode()
    assert "status=new&amp;page=2" in content


# --- Search ----------------------------------------------------------------------

def test_search_by_name_email_and_postcode(staff_client):
    make_enquiry(name="Hannah Clarke", email="hannah@example.com", postcode="BS8 1AA")
    make_enquiry(name="James Patel", email="james@example.com", postcode="BA1 5LS")
    assert names(staff_client.get(LIST_URL, {"q": "hannah"})) == ["Hannah Clarke"]
    assert names(staff_client.get(LIST_URL, {"q": "james@"})) == ["James Patel"]
    assert names(staff_client.get(LIST_URL, {"q": "BA1"})) == ["James Patel"]


def test_postcode_search_ignores_spaces_and_case(staff_client):
    make_enquiry(name="Hannah Clarke", postcode="BS8 1AA")
    assert names(staff_client.get(LIST_URL, {"q": "bs81aa"})) == ["Hannah Clarke"]


# --- Filters and sorting ------------------------------------------------------------

def test_filter_by_status(staff_client):
    make_enquiry(name="New One", status="new")
    make_enquiry(name="Won One", status="won")
    assert names(staff_client.get(LIST_URL, {"status": "won"})) == ["Won One"]


def test_filter_by_service(staff_client):
    kitchens = Service.objects.create(title="Kitchens", short_description="x", description="x", image_alt="x")
    make_enquiry(name="Kitchen Job", service=kitchens)
    make_enquiry(name="Other Job")
    assert names(staff_client.get(LIST_URL, {"service": kitchens.pk})) == ["Kitchen Job"]


def test_sort_options(staff_client):
    make_enquiry(name="Bravo")
    make_enquiry(name="Alpha")
    assert names(staff_client.get(LIST_URL, {"sort": "oldest"})) == ["Bravo", "Alpha"]
    assert names(staff_client.get(LIST_URL, {"sort": "name"})) == ["Alpha", "Bravo"]


def test_invalid_filter_values_are_ignored(staff_client):
    make_enquiry(name="Still Shown")
    response = staff_client.get(LIST_URL, {"status": "banana", "sort": "sideways", "service": "999"})
    assert response.status_code == 200
    assert names(response) == ["Still Shown"]


def test_no_matches_shows_filtered_empty_state(staff_client):
    make_enquiry()
    content = staff_client.get(LIST_URL, {"q": "nobody-matches-this"}).content.decode()
    assert "No enquiries match these filters." in content


# --- HTMX ------------------------------------------------------------------------------

def test_htmx_request_returns_results_fragment(staff_client):
    make_enquiry()
    response = staff_client.get(LIST_URL, {"status": "new"}, headers={"HX-Request": "true"})
    templates = [t.name for t in response.templates]
    assert "dashboard/partials/enquiry_results.html" in templates
    assert "dashboard/base_dashboard.html" not in templates
    assert 'hx-swap-oob="true"' in response.content.decode()


def test_htmx_history_restore_returns_full_page(staff_client):
    headers = {"HX-Request": "true", "HX-History-Restore-Request": "true"}
    response = staff_client.get(LIST_URL, headers=headers)
    assert "dashboard/base_dashboard.html" in [t.name for t in response.templates]


# --- Overview links and performance ------------------------------------------------

def test_overview_tiles_link_to_filtered_list(staff_client):
    content = staff_client.get(reverse("dashboard:overview")).content.decode()
    assert f'href="{LIST_URL}?status=new"' in content


def test_list_query_count_does_not_grow_with_enquiries(staff_client, django_assert_max_num_queries):
    service = Service.objects.create(title="Kitchens", short_description="x", description="x", image_alt="x")
    for i in range(10):
        make_enquiry(name=f"Customer {i}", service=service)
    with django_assert_max_num_queries(10):
        staff_client.get(LIST_URL)