"""Routes d'authentification (montées sous /api/auth/)."""

from django.urls import path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .annuaire import AnnuaireView
from .comptes import CompteViewSet
from .views import (
    ChangementMotDePasseView,
    ConnexionView,
    DeconnexionView,
    InscriptionView,
    MoiView,
)

routeur = DefaultRouter(trailing_slash=True)
routeur.include_root_view = False
routeur.register("comptes", CompteViewSet, basename="compte")

urlpatterns = [
    path("login/", ConnexionView.as_view(), name="login"),
    path("refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("me/", MoiView.as_view(), name="moi"),
    path("register/", InscriptionView.as_view(), name="register"),
    path("change-password/", ChangementMotDePasseView.as_view(), name="change-password"),
    path("logout/", DeconnexionView.as_view(), name="logout"),
    path("utilisateurs/<str:role>/", AnnuaireView.as_view(), name="annuaire"),
] + routeur.urls
