from django.urls import path

from . import views

app_name = "production"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("farms/", views.farm_list, name="farm_list"),
    path("farms/register/", views.farm_create, name="farm_create"),
    path("farms/<int:pk>/", views.farm_detail, name="farm_detail"),
    path("farms/<int:pk>/edit/", views.farm_update, name="farm_update"),
    path("farms/<int:farm_id>/plots/add/", views.plot_create, name="plot_create"),
    path("plots/<int:pk>/edit/", views.plot_update, name="plot_update"),
]
