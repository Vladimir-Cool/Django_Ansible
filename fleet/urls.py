from django.urls import path

from . import views

app_name = "fleet"

urlpatterns = [
    path("", views.home, name="home"),
    path("sites/", views.site_list, name="site_list"),
    path("sites/new/", views.site_new, name="site_new"),
    path("nodes/", views.node_list, name="node_list"),
    path("nodes/new/", views.node_new, name="node_new"),
    path("vms/", views.server_list, name="server_list"),
    path("scenarios/", views.scenario_list, name="scenario_list"),
    path("servers/new/", views.server_new, name="server_new"),
    path("scenarios/new/", views.scenario_new, name="scenario_new"),
    path("servers/<int:pk>/", views.server_detail, name="server"),
    path("servers/<int:pk>/check/", views.server_check, name="server_check"),
    path("servers/<int:pk>/apply/", views.server_apply, name="server_apply"),
    path("servers/<int:pk>/rollback/", views.server_rollback, name="server_rollback"),
    path("servers/<int:pk>/accept/", views.server_accept, name="server_accept"),
    path("runs/<int:pk>/", views.run_detail, name="run"),
]
