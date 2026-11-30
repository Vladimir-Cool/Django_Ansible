from django.urls import path

from . import views

app_name = "fleet"

urlpatterns = [
    path("", views.home, name="home"),
    path("servers/<int:pk>/", views.server_detail, name="server"),
    path("servers/<int:pk>/check/", views.server_check, name="server_check"),
    path("servers/<int:pk>/apply/", views.server_apply, name="server_apply"),
    path("servers/<int:pk>/rollback/", views.server_rollback, name="server_rollback"),
    path("servers/<int:pk>/accept/", views.server_accept, name="server_accept"),
    path("runs/<int:pk>/", views.run_detail, name="run"),
]
