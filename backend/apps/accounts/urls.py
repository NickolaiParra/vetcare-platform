from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("staff", views.StaffViewSet, basename="staff")

urlpatterns = [
    path("login/", views.login, name="login"),
    path("token/refresh/", views.refresh, name="token-refresh"),
    path("logout/", views.logout, name="logout"),
    path("me/", views.me, name="me"),
    *router.urls,
]
