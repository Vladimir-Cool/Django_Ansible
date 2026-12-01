from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from fleet.models import ProxmoxNode, ProxmoxSite, Scenario, Server


class Command(BaseCommand):
    help = (
        "Создаёт демо-данные для защиты: площадку Proxmox, узел, сценарий baseline, "
        "учебный и локальный сервер."
    )

    def handle(self, *args, **options):
        site, _ = ProxmoxSite.objects.update_or_create(
            name="Lab Proxmox (demo)",
            defaults={
                "api_url": "https://pve-lab.example:8006",
                "token_id": "",
                "token_secret": "",
                "verify_ssl": False,
                "is_lab": True,
                "notes": "Заглушка для mock-демо. Подставьте URL и токен тестовой площадки.",
            },
        )
        node, _ = ProxmoxNode.objects.update_or_create(
            site=site,
            name="pve1",
            defaults={},
        )
        scenario, _ = Scenario.objects.update_or_create(
            slug="baseline-debian",
            defaults={
                "name": "Обычный Debian-сервер",
                "description": "SSH без пароля, базовые пакеты, chrony.",
                "playbook_path": "baseline/playbook.yml",
                "allowed_tags": "baseline,packages,ssh,time",
                "is_active": True,
            },
        )
        key_path = str((Path(settings.BASE_DIR) / "ssh" / "id_ed25519").resolve())
        lab, _ = Server.objects.update_or_create(
            name="lab-debian-01",
            defaults={
                "ssh_host": "127.0.0.1",
                "ssh_port": 22,
                "ssh_user": "debian",
                "ssh_key_path": key_path,
                "role_label": "обычный",
                "environment": Server.Environment.LAB,
                "site": site,
                "node": node,
                "proxmox_vmid": 101,
                "default_scenario": scenario,
            },
        )
        local, _ = Server.objects.update_or_create(
            name="local-dev",
            defaults={
                "ssh_host": "127.0.0.1",
                "ssh_port": 22,
                "ssh_user": "dev",
                "ssh_key_path": key_path,
                "role_label": "обычный",
                "environment": Server.Environment.LOCAL,
                "site": None,
                "node": None,
                "proxmox_vmid": None,
                "default_scenario": scenario,
            },
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Готово: площадка «{site.name}», узел «{node.name}», "
                f"сценарий «{scenario.name}», "
                f"учебный «{lab.name}», локальный «{local.name}». "
                "Демо: список -> check -> confirm -> снимок -> apply -> recheck -> приёмка "
                "(см. README)."
            )
        )
