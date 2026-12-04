from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("example", views.example, name="example"),
    path("ex_trade_service", views.ex_trade_service, name="ex_trade_service"),
]