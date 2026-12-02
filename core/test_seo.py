from collections import Counter
from html.parser import HTMLParser

import pytest
from django.conf import settings
from django.core.management import call_command
from django.urls import reverse

from core.templatetags.seo import absolute_url
from core.test_accessibility import crawl_public_site
from projects.models import Project
from services.models import Service

pytestmark = pytest.mark.django_db
SITE = settings.SITE_URL


class HeadTags(HTMLParser):
    """Collects <title>, <meta> and the canonical <link> from a page."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.meta, self.canonical, self.title = {}, None, ""
        self._in_title = self._seen_title = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        key = attrs.get("name") or attrs.get("property")
        if tag == "meta" and key:
            self.meta[key] = attrs.get("content", "")
        elif tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs.get("href")
        elif tag == "title" and not self._seen_title:
            self._in_title = True

    def handle_endtag(self, tag):
        if tag == "title" and self._in_title:
            self._in_title, self._seen_title = False, True

    def handle_data(self, data):
        if self._in_title:
            self.title += data


def head(response):
    return HeadTags(response.content.decode())


@pytest.fixture
def seeded():
    call_command("seed_demo")


@pytest.fixture
def public_heads(client, seeded):
    pages = crawl_public_site(client)
    return {
        path: head(response)
        for path, response in pages.items()
        if response.status_code == 200 and "text/html" in response.get("Content-Type", "")
    }


def loc(path):
    return f"<loc>{SITE}{path}</loc>"


# --- Sitemap and robots.txt ------------------------------------------------------------

def test_sitemap_lists_static_pages_active_services_and_published_projects(client, seeded):
    xml = client.get("/sitemap.xml").content.decode()
    for name in ["core:home", "services:list", "projects:list", "core:about", "enquiries:quote", "core:privacy"]:
        assert loc(reverse(name)) in xml, name
    for service in Service.objects.active():
        assert loc(service.get_absolute_url()) in xml
    for project in Project.objects.published():
        assert loc(project.get_absolute_url()) in xml


def test_sitemap_excludes_unpublished_projects_and_inactive_services(client, seeded):
    hidden_project = Project.objects.filter(is_published=False).first()
    assert hidden_project is not None
    service = Service.objects.first()
    Service.objects.filter(pk=service.pk).update(is_active=False)
    xml = client.get("/sitemap.xml").content.decode()
    assert loc(hidden_project.get_absolute_url()) not in xml
    assert loc(service.get_absolute_url()) not in xml


def test_sitemap_never_lists_staff_pages(client, seeded):
    xml = client.get("/sitemap.xml").content.decode()
    assert "/dashboard/" not in xml and "/admin/" not in xml


def test_robots_txt_blocks_dashboard_and_points_to_sitemap(client):
    response = client.get("/robots.txt")
    content = response.content.decode()
    assert response.status_code == 200
    assert response["Content-Type"].startswith("text/plain")
    assert "Disallow: /dashboard/" in content
    assert f"Sitemap: {SITE}/sitemap.xml" in content


# --- Page metadata -------------------------------------------------------------------------

def test_every_public_page_has_a_unique_title_and_description(public_heads):
    titles = Counter(h.title.strip() for h in public_heads.values())
    descriptions = Counter(h.meta.get("description", "").strip() for h in public_heads.values())
    assert "" not in titles and "" not in descriptions
    duplicate_titles = {t: [p for p, h in public_heads.items() if h.title.strip() == t] for t, n in titles.items() if n > 1}
    duplicate_descriptions = {d[:60]: [p for p, h in public_heads.items() if h.meta.get("description", "").strip() == d] for d, n in descriptions.items() if n > 1}
    assert not duplicate_titles, f"Duplicate titles: {duplicate_titles}"
    assert not duplicate_descriptions, f"Duplicate descriptions: {duplicate_descriptions}"


def test_every_public_page_has_canonical_and_social_tags(public_heads):
    problems = []
    for path, h in public_heads.items():
        expected = f"{SITE}{path}"
        checks = {
            "canonical": h.canonical == expected,
            "og:url": h.meta.get("og:url") == expected,
            "og:title": h.meta.get("og:title") == h.title.strip(),
            "og:description": h.meta.get("og:description") == h.meta.get("description"),
            "og:image": h.meta.get("og:image", "").startswith("http"),
            "twitter:card": h.meta.get("twitter:card") == "summary_large_image",
        }
        problems += [f"{path}: {tag}" for tag, ok in checks.items() if not ok]
    assert not problems, "\n" + "\n".join(problems)


def test_canonical_ignores_query_strings(client, seeded):
    h = head(client.get(reverse("projects:list") + "?utm_source=newsletter"))
    assert h.canonical == f"{SITE}{reverse('projects:list')}"


def test_project_page_shares_its_own_photo(client, seeded):
    project = Project.objects.published().exclude(featured_image="").first()
    h = head(client.get(project.get_absolute_url()))
    assert h.meta["og:image"] == absolute_url(project.featured_image.url)


def test_pages_without_their_own_photo_use_the_default_share_image(client):
    h = head(client.get(reverse("core:home")))
    assert h.meta["og:image"].startswith(SITE)
    assert "og-default" in h.meta["og:image"]


def test_absolute_url_filter():
    assert absolute_url("/media/a.jpg") == f"{SITE}/media/a.jpg"
    assert absolute_url("https://cdn.example.com/a.jpg") == "https://cdn.example.com/a.jpg"
    assert absolute_url("") == ""


def test_dashboard_is_not_indexable(client):
    h = head(client.get(reverse("dashboard:login")))
    assert "noindex" in h.meta.get("robots", "")