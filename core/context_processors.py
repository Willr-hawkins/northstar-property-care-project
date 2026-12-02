from django.conf import settings
from django.templatetags.static import static


def seo(request):
    """ Absolute URLs every page needs for its <head>: canonical address and the default share image. """
    return {
        "site_url": settings.SITE_URL,
        "canonical_url": f"{settings.SITE_URL}{request.path}",
        "default_og_image": static("images/og-default.png")
    }