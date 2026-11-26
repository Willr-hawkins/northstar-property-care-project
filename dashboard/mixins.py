from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponse

from .permissions import DASHBOARD_PERMISSION


class StaffRequiredMixin(LoginRequiredMixin, PermissionRequiredMixin):
    """
    Use on every dashboard view.
    Not signed in -> sign-in page (or an HX-Redirect for HTMX requests).
    Signed in without permission -> 403 forbidden.
    """

    permission_required = DASHBOARD_PERMISSION

    def handle_no_permission(self):
        request = self.request
        if not request.user.is_authenticated and request.headers.get("HX-Request") == "true":
            # Send the whole page to sign in, returning to the page the user was on (not the fragment url).
            return_to = request.headers.get("HX-Current-URL", request.get_full_path())
            login = redirect_to_login(return_to, self.get_login_url(), self.get_redirect_field_name())
            response = HttpResponse()
            response["HX-Redirect"] = login["Location"]
            return response
        return super().handle_no_permission()