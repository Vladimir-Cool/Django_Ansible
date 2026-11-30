from django.contrib import admin

from .models import ProxmoxSite, Run, Scenario, Server


@admin.register(ProxmoxSite)
class ProxmoxSiteAdmin(admin.ModelAdmin):
    list_display = ("name", "api_url", "is_lab", "verify_ssl")
    list_filter = ("is_lab",)
    search_fields = ("name", "api_url")


@admin.register(Scenario)
class ScenarioAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "playbook_path", "is_active")
    list_filter = ("is_active",)
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name", "slug", "playbook_path")


@admin.register(Server)
class ServerAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "ssh_host",
        "role_label",
        "environment",
        "site",
        "proxmox_vmid",
        "acceptance_status",
    )
    list_filter = ("environment", "acceptance_status", "role_label")
    search_fields = ("name", "ssh_host")
    autocomplete_fields = ("site", "default_scenario")


@admin.register(Run)
class RunAdmin(admin.ModelAdmin):
    list_display = ("id", "server", "kind", "status", "snapshot_name", "mock", "created_at")
    list_filter = ("kind", "status", "mock")
    search_fields = ("server__name", "snapshot_name")
    readonly_fields = ("log", "diff_text", "created_at", "finished_at")
