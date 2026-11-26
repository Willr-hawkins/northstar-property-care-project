from django.contrib.auth.views import LoginView, LogoutView
from django.views.generic import TemplateView
from django.db.models import Count, Q

from .forms import StaffAuthenticationForm
from .mixins import StaffRequiredMixin
from enquiries.models import Enquiry


class DashboardLoginView(LoginView):
    template_name = "dashboard/login.html"
    authentication_form = StaffAuthenticationForm
    redirect_authenticated_user = True


class DashboardLogoutView(LogoutView):
    """ POST only (Django 5+), so another site can't sign staff out with a link. """


class OverviewView(StaffRequiredMixin, TemplateView):
    template_name = "dashboard/overview.html"
    recent_limit = 6

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        Status = Enquiry.Status

        # One query: each Count only counts rows matching its filler.
        counts = Enquiry.objects.aggregate(
            new=Count("pk", filter=Q(status=Status.NEW)),
            contacted=Count("pk", filter=Q(status=Status.CONTACTED)),
            quoted=Count("pk", filter=Q(status=Status.QUOTED)),
            won=Count("pk", filter=Q(status=Status.WON)),
            failed_notifications=Count(
                "pk", filter=Q(notification_status=Enquiry.NotificationStatus.FAILED)
            ),
        )

        context.update(
            metrics=[
                {"label": "New", "value": counts["new"], "hint": "Not yet contacted"},
                {"label": "Awaiting follow-up", "value": counts["contacted"], "hint": "Contacted, no quote sent yet"},
                {"label": "Quotes issued", "value": counts["quoted"], "hint": "Waiting on a decision"},
                {"label": "Won", "value": counts["won"], "hint": "Accepted quotes"},
            ],
            failed_notifications=counts["failed_notifications"],
            recent_enquiries=Enquiry.objects.select_related("service")[: self.recent_limit],
        )
        return context
