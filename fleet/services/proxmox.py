"""Снимки Proxmox: API или mock для разработки без сети."""

from __future__ import annotations

import json
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from django.conf import settings
from django.utils import timezone

from fleet.models import Run, Scenario, Server


class SnapshotError(Exception):
    pass


def _snapshot_name() -> str:
    return "before-accept-" + datetime.now().strftime("%Y%m%d-%H%M%S")


def _site_env_slug(site_name: str) -> str:
    """Lab Proxmox (demo) → LAB_PROXMOX_DEMO."""
    slug = re.sub(r"[^A-Za-z0-9]+", "_", site_name.strip()).strip("_").upper()
    return slug


def resolve_proxmox_tokens(site) -> tuple[str, str]:
    """Токен из env (per-site или общий), иначе поля площадки."""
    slug = _site_env_slug(getattr(site, "name", "") or "")
    token_id = (
        (os.environ.get(f"PROXMOX_TOKEN_ID_{slug}") if slug else None)
        or os.environ.get("PROXMOX_TOKEN_ID")
        or getattr(site, "token_id", "")
        or ""
    )
    token_secret = (
        (os.environ.get(f"PROXMOX_TOKEN_SECRET_{slug}") if slug else None)
        or os.environ.get("PROXMOX_TOKEN_SECRET")
        or getattr(site, "token_secret", "")
        or ""
    )
    return token_id.strip(), token_secret.strip()


def _api_request(site, method: str, path: str, data: dict | None = None) -> dict:
    token_id, token_secret = resolve_proxmox_tokens(site)
    url = site.api_url.rstrip("/") + path
    body = None
    headers = {
        "Authorization": f"PVEAPIToken={token_id}={token_secret}",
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


def _snapshot_api_path(server: Server) -> str:
    return (
        f"/api2/json/nodes/{server.proxmox_node_name}/qemu/{server.proxmox_vmid}/snapshot"
    )


def create_snapshot(server: Server) -> tuple[str, str, str]:
    """Вернуть (имя_снимка, лог, command)."""
    if settings.FLEET_MOCK_RUNNER or server.environment == Server.Environment.LOCAL:
        name = _snapshot_name()
        log = f"[mock] снимок {name} для {server.name}"
        if server.environment == Server.Environment.LOCAL:
            log += " (локальный контур — снимок условный)"
        command = f"POST (mock) {_snapshot_api_path(server) if server.proxmox_node_name else '/api2/json/nodes/?/qemu/?/snapshot'}"
        return name, log, command

    if not server.site or not server.node_id or not server.proxmox_vmid:
        raise SnapshotError(
            "У сервера не заполнены площадка Proxmox, узел или VMID."
        )
    token_id, token_secret = resolve_proxmox_tokens(server.site)
    if not token_id or not token_secret:
        raise SnapshotError(
            "У площадки не задан API-токен "
            "(поля площадки или PROXMOX_TOKEN_ID / PROXMOX_TOKEN_SECRET)."
        )

    name = _snapshot_name()
    path = _snapshot_api_path(server)
    command = f"POST {path}"
    _api_request(
        server.site,
        "POST",
        path,
        {"snapname": name, "description": "before accept apply"},
    )
    return name, f"Создан снимок {name} на {server.site.name}", command


def record_snapshot_run(server: Server, scenario: Scenario | None = None) -> Run:
    mock = settings.FLEET_MOCK_RUNNER or server.environment == Server.Environment.LOCAL
    run = Run.objects.create(
        server=server,
        scenario=scenario or server.default_scenario,
        kind=Run.Kind.SNAPSHOT,
        status=Run.Status.RUNNING,
        mock=mock,
        command=_snapshot_api_path(server) if server.proxmox_node_name else "POST /api2/json/nodes/…/snapshot",
    )
    try:
        name, log, command = create_snapshot(server)
        run.snapshot_name = name
        run.log = log
        run.command = command
        run.exit_code = 0
        run.status = Run.Status.SUCCESS
    except SnapshotError as exc:
        run.log = str(exc)
        run.exit_code = 1
        run.status = Run.Status.FAILED
    run.finished_at = timezone.now()
    run.save()
    return run


def rollback_snapshot(server: Server, snapshot_name: str) -> tuple[str, str]:
    if not snapshot_name:
        raise SnapshotError("Не указано имя снимка.")

    path = (
        f"/api2/json/nodes/{server.proxmox_node_name}/qemu/{server.proxmox_vmid}"
        f"/snapshot/{snapshot_name}/rollback"
    )
    command = f"POST {path}"

    if settings.FLEET_MOCK_RUNNER or server.environment == Server.Environment.LOCAL:
        return f"[mock] откат снимка {snapshot_name} для {server.name}", f"POST (mock) {path}"

    if not server.site or not server.node_id or not server.proxmox_vmid:
        raise SnapshotError("Нет привязки к Proxmox.")

    _api_request(server.site, "POST", path, {})
    return f"Откат к снимку {snapshot_name} выполнен.", command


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
        log, command = rollback_snapshot(server, snapshot_name)
        run.log = log
        run.command = command
        run.exit_code = 0
        run.status = Run.Status.SUCCESS
    except SnapshotError as exc:
        run.log = str(exc)
        run.exit_code = 1
        run.status = Run.Status.FAILED
    run.finished_at = timezone.now()
    run.save()
    return run
