from collections import deque
from urllib.parse import urlsplit

import pytest
from django.core.management import call_command
from django.urls import reverse

from core.a11y_audit import audit_html
from enquiries.models import Enquiry

pytestmark = pytest.mark.django_db

# Areas the public crawl should not follow: staff-only, files, or dev-only previews
SKIP_PREFIXES = ("/admin", "/dashboard", "/media", "/static", "/_preview")


def crawl_public_site(client, start="/", limit=80):
    """ Follow every internal link from the homepage and return {path: response}. """
    seen, queue, pages = set(), deque([start]), {}
    while queue and len(pages) < limit:
        path = queue.popleft()
        if path in seen:
            continue
        seen.add(path)
        response = client.get(path)
        pages[path] = response
        if response.status_code != 200 or "text/html" not in response.get("Content-Type", ""):
            continue
        for href in audit_html(response.content.decode()).hrefs:
            parts = urlsplit(href)
            if parts.scheme or parts.netloc or not parts.path.startswith("/"):
                continue  # external, mailto:, tel:, or a bare #fragment
            if parts.path.startswith(SKIP_PREFIXES):
                continue
            queue.append(parts.path)
    return pages


def format_problems(results):
    return "\n".join(f"{path}: {problem}" for path, problems in results.items() for problem in problems)


@pytest.fixture
def public_pages(client):
    call_command("seed_demo")
    return crawl_public_site(client)


# --- The auditor itself -----------------------------------------------------------

def test_auditor_passes_well_formed_html():
    html = (
        '<html lang="en-GB"><head><title>Home</title></head><body>'
        '<a href="#main">Skip to content</a><main id="main"><h1>Title</h1><h2>Section</h2>'
        '<a href="/s/" tabindex="-1" aria-hidden="true"><img src="a.jpg" alt=""></a>'
        '<img src="a.jpg" alt=""><label for="id_q">Search</label><input id="id_q" name="q">'
        '<button aria-label="Open menu"><svg></svg></button></main></body></html>'
    )
    assert audit_html(html).problems() == []


def test_auditor_catches_common_problems():
    html = (
        '<html><head><title></title></head><body><a href="#missing">Skip</a>'
        '<h2>No h1</h2><h4>Skipped level</h4><div id="x"></div><div id="x"></div>'
        '<img src="b.jpg"><input name="q"><button><svg></svg></button>'
        '<a href="/z/" aria-hidden="true"><img src="c.jpg" alt=""></a></body></html>'
    )
    problems = "\n".join(audit_html(html).problems())
    for expected in ["no lang", "no <title>", "one <h1>", "h2 to h4", 'id="x"', "#missing", "no alt", "no label", "accessible name", "still focusable"]:
        assert expected in problems


# --- Public site --------------------------------------------------------------------

def test_crawl_finds_the_main_public_pages_with_no_broken_links(public_pages):
    assert len(public_pages) >= 10, f"Only found: {sorted(public_pages)}"
    broken = {path: r.status_code for path, r in public_pages.items() if r.status_code != 200}
    assert not broken, f"Broken internal links: {broken}"


def test_public_pages_pass_structural_accessibility_checks(public_pages):
    results = {
        path: audit_html(response.content.decode()).problems()
        for path, response in public_pages.items()
        if response.status_code == 200 and "text/html" in response.get("Content-Type", "")
    }
    assert not any(results.values()), "\n" + format_problems(results)


def test_404_page_passes_structural_accessibility_checks(client):
    response = client.get("/this-page-does-not-exist/")
    assert response.status_code == 404
    assert audit_html(response.content.decode()).problems() == []


# --- Dashboard ----------------------------------------------------------------------

def test_dashboard_login_passes_structural_accessibility_checks(client):
    response = client.get(reverse("dashboard:login"))
    assert audit_html(response.content.decode()).problems() == []


def test_dashboard_pages_pass_structural_accessibility_checks(staff_client):
    call_command("seed_demo")
    enquiry = Enquiry.objects.filter(notes__isnull=False).first()
    paths = ["/dashboard/", "/dashboard/enquiries/", reverse("dashboard:enquiry_detail", args=[enquiry.pk])]
    results = {}
    for path in paths:
        response = staff_client.get(path)
        assert response.status_code == 200, path
        results[path] = audit_html(response.content.decode()).problems()
    assert not any(results.values()), "\n" + format_problems(results)