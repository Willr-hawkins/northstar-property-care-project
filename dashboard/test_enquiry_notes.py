from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from enquiries.models import Enquiry, EnquiryNote

pytestmark = pytest.mark.django_db


def make_enquiry(**kwargs):
    defaults = {
        "name": "Hannah Clarke",
        "email": "hannah@example.com",
        "postcode": "BS8 1AA",
        "project_description": "New kitchen and knock through to the dining room.",
    }
    defaults.update(kwargs)
    return Enquiry.objects.create(**defaults)


def notes_url(enquiry):
    return reverse("dashboard:enquiry_note_add", args=[enquiry.pk])


def detail_url(enquiry):
    return reverse("dashboard:enquiry_detail", args=[enquiry.pk])


# --- Adding notes ---------------------------------------------------------------

def test_note_is_saved_with_signed_in_author(staff_client, staff_user):
    enquiry = make_enquiry()
    response = staff_client.post(notes_url(enquiry), {"body": "Site visit booked for Thursday."}, follow=True)
    note = EnquiryNote.objects.get()
    assert note.enquiry == enquiry
    assert note.author == staff_user
    assert "Note added." in response.content.decode()


def test_author_cannot_be_forged(staff_client, staff_user):
    other = get_user_model().objects.create_user(username="someone-else", password="test-pass-123")
    enquiry = make_enquiry()
    staff_client.post(notes_url(enquiry), {"body": "Genuine note.", "author": other.pk})
    assert EnquiryNote.objects.get().author == staff_user


def test_htmx_add_returns_panel_with_note_and_message(staff_client):
    enquiry = make_enquiry()
    response = staff_client.post(notes_url(enquiry), {"body": "Called back."}, headers={"HX-Request": "true"})
    content = response.content.decode()
    assert response.status_code == 200
    assert 'id="notes-panel"' in content
    assert "Called back." in content
    assert "Note added." in content and 'hx-swap-oob="true"' in content


def test_adding_a_note_updates_enquiry_activity(staff_client):
    enquiry = make_enquiry()
    Enquiry.objects.filter(pk=enquiry.pk).update(updated_at=timezone.now() - timedelta(days=3))
    staff_client.post(notes_url(enquiry), {"body": "Followed up."})
    enquiry.refresh_from_db()
    assert timezone.now() - enquiry.updated_at < timedelta(minutes=1)


# --- Validation ------------------------------------------------------------------

def test_empty_note_htmx_returns_422_with_error(staff_client):
    enquiry = make_enquiry()
    response = staff_client.post(notes_url(enquiry), {"body": "   "}, headers={"HX-Request": "true"})
    content = response.content.decode()
    assert response.status_code == 422
    assert "Write a note before saving it." in content
    assert 'aria-invalid="true"' in content
    assert EnquiryNote.objects.count() == 0


def test_empty_note_without_htmx_rerenders_page_with_error(staff_client):
    enquiry = make_enquiry()
    response = staff_client.post(notes_url(enquiry), {"body": ""})
    assert response.status_code == 422
    assert "Write a note before saving it." in response.content.decode()
    assert "dashboard/enquiry_detail.html" in [t.name for t in response.templates]


# --- Display -------------------------------------------------------------------------

def test_notes_listed_newest_first_with_count(staff_client, staff_user):
    enquiry = make_enquiry()
    EnquiryNote.objects.create(enquiry=enquiry, author=staff_user, body="First note.")
    EnquiryNote.objects.create(enquiry=enquiry, author=staff_user, body="Second note.")
    content = staff_client.get(detail_url(enquiry)).content.decode()
    assert "Internal notes (2)" in content
    assert content.index("Second note.") < content.index("First note.")


def test_former_staff_note_shows_former_label(staff_client):
    enquiry = make_enquiry()
    leaver = get_user_model().objects.create_user(username="leaver", password="x", is_active=False)
    EnquiryNote.objects.create(enquiry=enquiry, author=leaver, body="Old note.")
    content = staff_client.get(detail_url(enquiry)).content.decode()
    assert "Former staff member" in content


def test_notes_query_count_does_not_grow(staff_client, staff_user, django_assert_max_num_queries):
    enquiry = make_enquiry()
    for i in range(10):
        EnquiryNote.objects.create(enquiry=enquiry, author=staff_user, body=f"Note {i}.")
    with django_assert_max_num_queries(10):
        staff_client.get(detail_url(enquiry))


# --- Access and security --------------------------------------------------------------

def test_anonymous_and_non_staff_cannot_add_notes(client, user):
    enquiry = make_enquiry()
    assert client.post(notes_url(enquiry), {"body": "Sneaky."}).status_code == 302
    client.force_login(user)
    assert client.post(notes_url(enquiry), {"body": "Sneaky."}).status_code == 403
    assert EnquiryNote.objects.count() == 0


def test_view_only_user_cannot_add_notes(client):
    viewer = get_user_model().objects.create_user(username="viewer", password="test-pass-123")
    viewer.user_permissions.add(Permission.objects.get(codename="view_enquiry"))
    client.force_login(viewer)
    assert client.post(notes_url(make_enquiry()), {"body": "Nope."}).status_code == 403
    assert EnquiryNote.objects.count() == 0


def test_notes_url_only_accepts_post(staff_client):
    assert staff_client.get(notes_url(make_enquiry())).status_code == 405


def test_adding_a_note_requires_csrf_token(staff_user):
    client = Client(enforce_csrf_checks=True)
    client.force_login(staff_user)
    assert client.post(notes_url(make_enquiry()), {"body": "Forged."}).status_code == 403
    assert EnquiryNote.objects.count() == 0


def test_dashboard_swaps_422_validation_responses(staff_client):
    content = staff_client.get(reverse("dashboard:overview")).content.decode()
    assert 'name="htmx-config"' in content and '"code":"422","swap":true' in content