"""Снимки Proxmox: API или mock для разработки без сети."""

from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from django.conf import settings
from django.utils import timezone

from fleet.models import Run, Server


class SnapshotError(Exception):
    pass


def _snapshot_name() -> str:
    return "before-accept-" + datetime.now().strftime("%Y%m%d-%H%M%S")


def _api_request(site, method: str, path: str, data: dict | None = None) -> dict:
    url = site.api_url.rstrip("/") + path
    body = None
    headers = {
        "Authorization": f"PVEAPIToken={site.token_id}={site.token_secret}",
    }
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"

    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    ctx = None
    if not site.verify_ssl:
        ctx = ssl._create_unverified_context()
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=60) as resp:
            payload = json.loads(resp.read().decode())
    except urllib.error.URLError as exc:
        raise SnapshotError(f"Proxmox API недоступен: {exc}") from exc
    return payload


def create_snapshot(server: Server) -> tuple[str, str]:
    """Вернуть (имя_снимка, лог)."""
    if settings.FLEET_MOCK_RUNNER or server.environment == Server.Environment.LOCAL:
        name = _snapshot_name()
        log = f"[mock] снимок {name} для {server.name}"
        if server.environment == Server.Environment.LOCAL:
            log += " (локальный контур — снимок условный)"
        return name, log

    if not server.site or not server.proxmox_node or not server.proxmox_vmid:
        raise SnapshotError(
            "У сервера не заполнены площадка Proxmox, узел или VMID."
        )
    if not server.site.token_id or not server.site.token_secret:
        raise SnapshotError("У площадки не задан API-токен.")

    name = _snapshot_name()
    path = (
        f"/api2/json/nodes/{server.proxmox_node}/qemu/{server.proxmox_vmid}/snapshot"
    )
    _api_request(
        server.site,
        "POST",
        path,
        {"snapname": name, "description": "before accept apply"},
    )
    return name, f"Создан снимок {name} на {server.site.name}"


def rollback_snapshot(server: Server, snapshot_name: str) -> str:
    if not snapshot_name:
        raise SnapshotError("Не указано имя снимка.")

    if settings.FLEET_MOCK_RUNNER or server.environment == Server.Environment.LOCAL:
        return f"[mock] откат снимка {snapshot_name} для {server.name}"

    if not server.site or not server.proxmox_node or not server.proxmox_vmid:
        raise SnapshotError("Нет привязки к Proxmox.")

    path = (
        f"/api2/json/nodes/{server.proxmox_node}/qemu/{server.proxmox_vmid}"
        f"/snapshot/{snapshot_name}/rollback"
    )
    _api_request(server.site, "POST", path, {})
    return f"Откат к снимку {snapshot_name} выполнен."


def record_rollback_run(server: Server, snapshot_name: str) -> Run:
    run = Run.objects.create(
        server=server,
        scenario=server.default_scenario,
        kind=Run.Kind.ROLLBACK,
        status=Run.Status.RUNNING,
        snapshot_name=snapshot_name,
        mock=settings.FLEET_MOCK_RUNNER
        or server.environment == Server.Environment.LOCAL,
    )
    try:
        log = rollback_snapshot(server, snapshot_name)
        run.log = log
        run.status = Run.Status.SUCCESS
    except SnapshotError as exc:
        run.log = str(exc)
        run.status = Run.Status.FAILED
    run.finished_at = timezone.now()
    run.save()
    return run
