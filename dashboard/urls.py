from django.urls import path

from .views import DashboardLoginView, DashboardLogoutView, OverviewView

app_name = "dashboard"

urlpatterns = [
    path("", OverviewView.as_view(), name="overview"),
    path("login/", DashboardLoginView.as_view(), name="login"),
    path("logout/", DashboardLogoutView.as_view(), name="logout"),
]