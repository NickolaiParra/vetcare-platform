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
    path("register/", views.register, name="register"),
    path("invitations/<str:token>/", views.invitation, name="invitation"),
    path(
        "invitations/<str:token>/activate/",
        views.activate_invitation,
        name="invitation-activate",
    ),
    path("owners/<uuid:owner_id>/invite/", views.invite_owner, name="owner-invite"),
    path("owners/<uuid:owner_id>/deactivate/", views.deactivate_owner, name="owner-deactivate"),
    path("owners/<uuid:owner_id>/activate/", views.activate_owner, name="owner-activate"),
    *router.urls,
]
