from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("ex_trade_service", views.ex_trade_service, name="ex_trade_service"),
    path("example", views.example, name="example"),
    path("signup/", views.signup, name="signup"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("logout/", views.logout_view, name="logout"),
    path("diversity/", views.diversity, name="diversity"),
    path("stock/<str:ticker>/", views.stock, name="stock")
]