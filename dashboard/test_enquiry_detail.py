import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client
from django.urls import reverse

from enquiries.models import Enquiry, EnquiryStatusChange

pytestmark = pytest.mark.django_db


def make_enquiry(**kwargs):
    defaults = {
        "name": "Hannah Clarke",
        "email": "hannah@example.com",
        "phone": "07700 900101",
        "postcode": "BS8 1AA",
        "project_description": "New kitchen and knock through to the dining room.",
    }
    defaults.update(kwargs)
    return Enquiry.objects.create(**defaults)


def detail_url(enquiry):
    return reverse("dashboard:enquiry_detail", args=[enquiry.pk])


def status_url(enquiry):
    return reverse("dashboard:enquiry_status", args=[enquiry.pk])


# --- Detail page --------------------------------------------------------------

def test_detail_requires_staff(client, user):
    enquiry = make_enquiry()
    assert client.get(detail_url(enquiry)).status_code == 302
    client.force_login(user)
    assert client.get(detail_url(enquiry)).status_code == 403


def test_detail_shows_enquiry(staff_client):
    enquiry = make_enquiry()
    content = staff_client.get(detail_url(enquiry)).content.decode()
    assert "Hannah Clarke" in content
    assert "mailto:hannah@example.com" in content
    assert "tel:07700900101" in content
    assert "New kitchen and knock through" in content


def test_unknown_enquiry_returns_404(staff_client):
    assert staff_client.get(reverse("dashboard:enquiry_detail", args=[99999])).status_code == 404


def test_list_links_to_detail(staff_client):
    enquiry = make_enquiry()
    assert detail_url(enquiry) in staff_client.get(reverse("dashboard:enquiries")).content.decode()


def test_timeline_shows_former_staff_label(staff_client, staff_user):
    enquiry = make_enquiry()
    enquiry.change_status(Enquiry.Status.CONTACTED, staff_user)
    staff_user.is_active = False
    staff_user.save()
    other = get_user_model().objects.create_user(username="other", password="test-pass-123")
    other.groups.add(*staff_user.groups.all())
    client = Client()
    client.force_login(other)
    assert "Former staff member" in client.get(detail_url(enquiry)).content.decode()


# --- Status updates -------------------------------------------------------------

def test_status_update_saves_and_records_history(staff_client, staff_user):
    enquiry = make_enquiry()
    response = staff_client.post(status_url(enquiry), {"status": "contacted"}, follow=True)
    enquiry.refresh_from_db()
    assert enquiry.status == Enquiry.Status.CONTACTED
    assert enquiry.status_changes.get().changed_by == staff_user
    assert "Status updated to Contacted." in response.content.decode()


def test_htmx_status_update_returns_panel_and_oob_updates(staff_client):
    enquiry = make_enquiry()
    response = staff_client.post(status_url(enquiry), {"status": "quoted"}, headers={"HX-Request": "true"})
    content = response.content.decode()
    assert response.status_code == 200
    assert 'id="status-panel"' in content
    assert 'id="header-status" hx-swap-oob="true"' in content
    assert 'id="messages" role="status"' in content and 'hx-swap-oob="true"' in content
    assert "Status updated to Quoted." in content
    assert "dashboard/base_dashboard.html" not in [t.name for t in response.templates]


def test_invalid_status_is_rejected(staff_client):
    enquiry = make_enquiry()
    response = staff_client.post(status_url(enquiry), {"status": "archived"})
    enquiry.refresh_from_db()
    assert response.status_code == 400
    assert enquiry.status == Enquiry.Status.NEW
    assert EnquiryStatusChange.objects.count() == 0


def test_same_status_records_nothing(staff_client):
    enquiry = make_enquiry()
    response = staff_client.post(status_url(enquiry), {"status": "new"}, follow=True)
    assert "Status is already New." in response.content.decode()
    assert EnquiryStatusChange.objects.count() == 0


def test_status_url_only_accepts_post(staff_client):
    assert staff_client.get(status_url(make_enquiry())).status_code == 405


def test_anonymous_status_update_is_refused(client):
    enquiry = make_enquiry()
    response = client.post(status_url(enquiry), {"status": "won"})
    enquiry.refresh_from_db()
    assert response.status_code == 302
    assert enquiry.status == Enquiry.Status.NEW


def test_non_staff_status_update_is_forbidden(client, user):
    enquiry = make_enquiry()
    client.force_login(user)
    assert client.post(status_url(enquiry), {"status": "won"}).status_code == 403
    enquiry.refresh_from_db()
    assert enquiry.status == Enquiry.Status.NEW


def test_view_only_user_cannot_change_status(client):
    viewer = get_user_model().objects.create_user(username="viewer", password="test-pass-123")
    viewer.user_permissions.add(Permission.objects.get(codename="view_enquiry"))
    enquiry = make_enquiry()
    client.force_login(viewer)
    assert client.get(detail_url(enquiry)).status_code == 200  # can view
    assert client.post(status_url(enquiry), {"status": "won"}).status_code == 403  # can't change
    enquiry.refresh_from_db()
    assert enquiry.status == Enquiry.Status.NEW


def test_status_update_requires_csrf_token(staff_user):
    enquiry = make_enquiry()
    client = Client(enforce_csrf_checks=True)
    client.force_login(staff_user)
    assert client.post(status_url(enquiry), {"status": "won"}).status_code == 403
    enquiry.refresh_from_db()
    assert enquiry.status == Enquiry.Status.NEW


def test_detail_query_count_is_bounded(staff_client, staff_user, django_assert_max_num_queries):
    enquiry = make_enquiry()
    for status in ["contacted", "quoted", "won", "lost", "new"]:
        enquiry.change_status(status, staff_user)
    with django_assert_max_num_queries(10):
        staff_client.get(detail_url(enquiry))