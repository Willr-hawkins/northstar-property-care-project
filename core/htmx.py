def is_htmx_partial(request):
    """
    True for HTMX requets that want a fragment, not a full page.

    History-restore requests (Back button after a cache miss) need the full page.
    """
    return (
        request.headers.get("HX-Request") == "true"
        and request.headers.get("HX-History-Restore-Request") != "true"
    )