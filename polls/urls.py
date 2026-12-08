from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("ex_trade_service", views.ex_trade_service, name="ex_trade_service"),
    # path("example", views.example, name="example"),
    path("signup/", views.signup, name="signup"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("get_dashboard_chart/<int:user_id>/", views.get_dashboard_chart, name="get_dashboard_chart"),
    path("deposit/", views.deposit_view, name="deposit"),
    path("withdraw/", views.withdraw_view, name="withdraw"),
    path("get_diversity_chart/<int:user_id>/", views.get_diversity_chart, name="get_diversity_chart"),
    path("logout/", views.logout_view, name="logout"),
    path("diversity/", views.diversity, name="diversity"),
    path("stock/search/", views.search_stock, name="search_stock"),
    path("stock/<str:ticker>/", views.stock, name="stock"),
    path("stock/<str:ticker>/buy/", views.buy_stock, name="buy_stock"),
    path("stock/<str:ticker>/sell/", views.sell_stock, name="sell_stock"),
    path("stock/<str:ticker>/chart/", views.get_stock_chart, name="stock_chart"),
]