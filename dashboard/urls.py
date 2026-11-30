from django.urls import path

from .views import (
    DashboardLoginView,
    DashboardLogoutView,
    EnquiryDetailView,
    EnquiryListView,
    EnquiryStatusUpdateView,
    OverviewView,
    EnquiryNoteCreateView,
)

app_name = "dashboard"

urlpatterns = [
    path("", OverviewView.as_view(), name="overview"),
    path("enquiries/", EnquiryListView.as_view(), name="enquiries"),
    path("enquiries/<int:pk>/", EnquiryDetailView.as_view(), name="enquiry_detail"),
    path("enquiries/<int:pk>/status/", EnquiryStatusUpdateView.as_view(), name="enquiry_status"),
    path("enquiries/<int:pk>/notes/", EnquiryNoteCreateView.as_view(), name="enquiry_note_add"),
    path("login/", DashboardLoginView.as_view(), name="login"),
    path("logout/", DashboardLogoutView.as_view(), name="logout"),
]