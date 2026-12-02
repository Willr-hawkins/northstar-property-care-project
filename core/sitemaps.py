from types import SimpleNamespace
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from projects.models import Project
from services.models import Service


class SiteURLSitemap(Sitemap):
    """Build every <loc> from SITE_URL so the sitemap always matches the canonical URLs."""

    def get_urls(self, page=1, site=None, protocol=None):
        parts = urlsplit(settings.SITE_URL)
        return super().get_urls(page=page, site=SimpleNamespace(domain=parts.netloc), protocol=parts.scheme)
    

class StaticViewSitemap(SiteURLSitemap):
    def items(self):
        return ["core:home", "services:list", "projects:list", "core:about", "enquiries:quote", "core:privacy"]
    
    def location(self, item):
        return reverse(item)
    

class ServiceSitemap(SiteURLSitemap):
    def items(self):
        return Service.objects.active().order_by("display_order", "pk")
    

class ProjectSitemap(SiteURLSitemap):
    def items(self):
        return Project.objects.published().order_by("pk")
    

SITEMAPS = {"static": StaticViewSitemap, "services": ServiceSitemap, "projects": ProjectSitemap}