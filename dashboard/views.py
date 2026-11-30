from django.contrib import messages
from django.contrib.auth.views import LoginView, LogoutView
from django.db.models import Count, Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView, ListView, TemplateView

from core.htmx import is_htmx_partial
from enquiries.models import Enquiry

from .forms import EnquiryFilterForm, EnquiryStatusForm, StaffAuthenticationForm
from .mixins import StaffRequiredMixin


class DashboardLoginView(LoginView):
    template_name = "dashboard/login.html"
    authentication_form = StaffAuthenticationForm
    redirect_authenticated_user = True


class DashboardLogoutView(LogoutView):
    """POST only (Django 5+), so another site can't sign staff out with a link."""


class OverviewView(StaffRequiredMixin, TemplateView):
    template_name = "dashboard/overview.html"
    recent_limit = 6

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        Status = Enquiry.Status

        # One query: each Count only counts rows matching its filter.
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
                {"label": "New", "value": counts["new"], "hint": "Not yet contacted", "status": Status.NEW},
                {"label": "Awaiting follow-up", "value": counts["contacted"], "hint": "Contacted, no quote sent yet", "status": Status.CONTACTED},
                {"label": "Quotes issued", "value": counts["quoted"], "hint": "Waiting on a decision", "status": Status.QUOTED},
                {"label": "Won", "value": counts["won"], "hint": "Accepted quotes", "status": Status.WON},
            ],
            failed_notifications=counts["failed_notifications"],
            recent_enquiries=Enquiry.objects.select_related("service")[: self.recent_limit],
        )
        return context


class EnquiryListView(StaffRequiredMixin, ListView):
    template_name = "dashboard/enquiry_list.html"
    partial_template_name = "dashboard/partials/enquiry_results.html"
    context_object_name = "enquiries"
    paginate_by = 10

    def get_queryset(self):
        self.filter_form = EnquiryFilterForm(self.request.GET)
        return self.filter_form.filter(Enquiry.objects.select_related("service"))

    def paginate_queryset(self, queryset, page_size):
        # get_page() tolerates bad or out-of-range page numbers instead of raising a 404.
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_template_names(self):
        if is_htmx_partial(self.request):
            return [self.partial_template_name]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        page = context["page_obj"]
        total = page.paginator.count
        if total:
            noun = "enquiry" if total == 1 else "enquiries"
            summary = f"Showing {page.start_index()}–{page.end_index()} of {total} {noun}"
        else:
            summary = "No enquiries to show"

        context.update(
            filter_form=self.filter_form,
            is_filtered=self.filter_form.is_filtered(),
            results_summary=summary,
            is_htmx=is_htmx_partial(self.request),
        )
        return context
    

def status_panel_context(enquiry):
    """ Everything the Progress panel needs: shared by the detail page and the HTMX update. """
    return {
        "enquiry": enquiry,
        "status_form": EnquiryStatusForm(initial={"status": enquiry.status}),
        "timeline": enquiry.status_changes.select_related("changed_by"),
    }


class EnquiryDetailView(StaffRequiredMixin, DetailView):
    template_name = "dashboard/enquiry_detail.html"
    context_object_name = "enquiry"

    def get_queryset(self):
        return Enquiry.objects.select_related("service")
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(status_panel_context(self.object))
        return context
    

class EnquiryStatusUpdateView(StaffRequiredMixin, View):
    permission_required = ("enquiries.view_enquiry", "enquiries.change_enquiry")
    http_method_names = ["post"]

    def post(self, request, pk):
        enquiry = get_object_or_404(Enquiry, pk=pk)
        form = EnquiryStatusForm(request.POST)
        if not form.is_valid():
            # Only reachable by tampering with the form: nothing is changed.
            return HttpResponseBadRequest("That isn't a valid status.")
        
        if enquiry.change_status(form.cleaned_data["status"], request.user):
            messages.success(request, f"Status updated to {enquiry.get_status_display()}.")
        else:
            messages.info(request, f"Status is already {enquiry.get_status_display()}.")

        if is_htmx_partial(request):
            return render(request, "dashboard/partials/status_update_response.html", status_panel_context(enquiry))
        return redirect("dashboard:enquiry_detail", pk=enquiry.pk)