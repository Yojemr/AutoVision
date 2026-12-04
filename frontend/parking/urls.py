from django.urls import path

from . import views

urlpatterns = [path("", views.dashboard, name="dashboard"), path("movimientos/", views.movements, name="movements"), path("consulta/", views.lookup, name="lookup")]
