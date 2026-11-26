from django.contrib.auth.views import LoginView, LogoutView
from django.views.generic import TemplateView

from .forms import StaffAuthenticationForm
from .mixins import StaffRequiredMixin


class DashboardLoginView(LoginView):
    template_name = "dashboard/login.html"
    authentication_form = StaffAuthenticationForm
    redirect_authenticated_user = True


class DashboardLogoutView(LogoutView):
    """ POST only (Django 5+), so another site can't sign staff out with a link. """


class OverviewView(StaffRequiredMixin, TemplateView):
    template_name = "dashboard/overview.html"
