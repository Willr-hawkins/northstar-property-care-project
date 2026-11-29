import io

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import CommandError, call_command
from django.urls import reverse

from dashboard.permissions import STAFF_GROUP_NAME, STAFF_PERMISSION_CODENAMES, ensure_staff_group

from enquiries.models import Enquiry
from services.models import Service

pytestmark = pytest.mark.django_db

OVERVIEW = reverse("dashboard:overview")
LOGIN = reverse("dashboard:login")
LOGOUT = reverse("dashboard:logout")


# --- Access control ---------------------------------------------------------

def test_anonymous_user_is_sent_to_sign_in(client):
    response = client.get(OVERVIEW)
    assert response.status_code == 302
    assert response.url.startswith(LOGIN)
    assert "next=" in response.url


def test_signed_in_non_staff_user_is_forbidden(client, user):
    client.force_login(user)
    assert client.get(OVERVIEW).status_code == 403


def test_staff_member_can_open_dashboard(staff_client):
    assert staff_client.get(OVERVIEW).status_code == 200


def test_superuser_can_open_dashboard(admin_client):
    assert admin_client.get(OVERVIEW).status_code == 200


def test_htmx_request_without_session_gets_hx_redirect(client):
    headers = {"HX-Request": "true", "HX-Current-URL": "http://testserver/dashboard/"}
    response = client.get(OVERVIEW, headers=headers)
    assert response["HX-Redirect"].startswith(LOGIN)


def test_dashboard_pages_are_not_indexed(staff_client):
    assert 'name="robots" content="noindex, nofollow"' in staff_client.get(OVERVIEW).content.decode()


# --- Sign in and out ---------------------------------------------------------

def test_staff_can_sign_in(client, staff_user):
    response = client.post(LOGIN, {"username": "staff", "password": "test-pass-123"})
    assert response.status_code == 302
    assert response.url == OVERVIEW


def test_non_staff_account_cannot_sign_in(client, user):
    response = client.post(LOGIN, {"username": "visitor", "password": "test-pass-123"})
    assert response.status_code == 200
    assert "doesn&#x27;t have access" in response.content.decode()
    assert "_auth_user_id" not in client.session


def test_deactivated_staff_cannot_sign_in(client, staff_user):
    staff_user.is_active = False
    staff_user.save()
    client.post(LOGIN, {"username": "staff", "password": "test-pass-123"})
    assert "_auth_user_id" not in client.session


def test_sign_out_requires_post(staff_client):
    assert staff_client.get(LOGOUT).status_code == 405
    response = staff_client.post(LOGOUT)
    assert response.url == LOGIN
    assert staff_client.get(OVERVIEW).status_code == 302  # signed out


# --- Staff group and account command ------------------------------------------

def test_staff_group_has_exactly_the_enquiry_permissions():
    ensure_staff_group()
    group = ensure_staff_group()  # safe to run twice
    assert Group.objects.filter(name=STAFF_GROUP_NAME).count() == 1
    codenames = set(group.permissions.values_list("codename", flat=True))
    assert codenames == set(STAFF_PERMISSION_CODENAMES)


def test_create_staff_user_command(monkeypatch):
    monkeypatch.setenv("DJANGO_STAFF_PASSWORD", "a-long-Secure-passphrase-42")
    call_command("create_staff_user", "priya", "--first-name", "Priya", stdout=io.StringIO())
    user = get_user_model().objects.get(username="priya")
    assert user.check_password("a-long-Secure-passphrase-42")
    assert user.groups.filter(name=STAFF_GROUP_NAME).exists()
    assert not user.is_staff  # dashboard staff don't get Django admin access


def test_create_staff_user_rejects_weak_password(monkeypatch):
    monkeypatch.setenv("DJANGO_STAFF_PASSWORD", "password")
    with pytest.raises(CommandError):
        call_command("create_staff_user", "weak", stdout=io.StringIO())
    assert not get_user_model().objects.filter(username="weak").exists()


# --- Overview ---------------------------------------------------------------

def make_enquiry(**kwargs):
    defaults = {
        "name": "Sam Example",
        "email": "sam@example.com",
        "postcode": "BS8 1AA",
        "project_description": "Kitchen extension.",
    }
    defaults.update(kwargs)
    return Enquiry.objects.create(**defaults)


def metric_values(response):
    return {m["label"]: m["value"] for m in response.context["metrics"]}


def test_metrics_reflect_database_records(staff_client):
    for status, count in [("new", 3), ("contacted", 2), ("quoted", 1), ("won", 4), ("lost", 5)]:
        for i in range(count):
            make_enquiry(name=f"{status} {i}", status=status)
    values = metric_values(staff_client.get(OVERVIEW))
    assert values == {"New": 3, "Awaiting follow-up": 2, "Quotes issued": 1, "Won": 4}


def test_recent_enquiries_are_newest_first_and_limited(staff_client):
    for i in range(8):
        make_enquiry(name=f"Customer {i}")
    recent = list(staff_client.get(OVERVIEW).context["recent_enquiries"])
    assert len(recent) == 6
    assert recent[0].name == "Customer 7"


def test_failed_notification_banner_only_when_needed(staff_client):
    make_enquiry()
    assert "Notification emails failed" not in staff_client.get(OVERVIEW).content.decode()

    make_enquiry(name="Failed", notification_status=Enquiry.NotificationStatus.FAILED)
    assert "Notification emails failed for 1 enquiry." in staff_client.get(OVERVIEW).content.decode()


def test_empty_state_when_no_enquiries(staff_client):
    assert "No enquiries yet." in staff_client.get(OVERVIEW).content.decode()


def test_status_badges_show_text_labels(staff_client):
    make_enquiry(status="quoted")
    assert ">Quoted</span>" in staff_client.get(OVERVIEW).content.decode()


def test_overview_query_count_does_not_grow_with_enquiries(staff_client, django_assert_max_num_queries):
    service = Service.objects.create(title="Kitchens", short_description="x", description="x", image_alt="x")
    for i in range(6):
        make_enquiry(name=f"Customer {i}", service=service)
    with django_assert_max_num_queries(8):
        staff_client.get(OVERVIEW)


def test_dashboard_pages_have_messages_area(staff_client):
    # htmx-errors.js and Django messages both need #messages on dashboard pages.
    assert 'id="messages"' in staff_client.get(OVERVIEW).content.decode()