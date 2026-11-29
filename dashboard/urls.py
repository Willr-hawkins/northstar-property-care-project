from django.urls import path

from .views import DashboardLoginView, DashboardLogoutView, EnquiryListView, OverviewView

app_name = "dashboard"

urlpatterns = [
    path("", OverviewView.as_view(), name="overview"),
    path("enquiries/", EnquiryListView.as_view(), name="enquiries"),
    path("login/", DashboardLoginView.as_view(), name="login"),
    path("logout/", DashboardLogoutView.as_view(), name="logout"),
]