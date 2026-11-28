from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.login, name="login"),
    path("token/refresh/", views.refresh, name="token-refresh"),
    path("logout/", views.logout, name="logout"),
    path("me/", views.me, name="me"),
]
