"""Запуск Ansible: inventory из карточки сервера, check/apply."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from fleet.models import Run, Scenario, Server


def _playbook_path(scenario: Scenario) -> Path:
    return Path(settings.SCENARIOS_DIR) / scenario.playbook_path


def _write_inventory(server: Server, directory: Path) -> Path:
    inventory = directory / "inventory.ini"
    key_line = f" ansible_ssh_private_key_file={server.ssh_key_path}" if server.ssh_key_path else ""
    line = (
        f"{server.name} ansible_host={server.ssh_host} "
        f"ansible_port={server.ssh_port} ansible_user={server.ssh_user}"
        f"{key_line} ansible_python_interpreter=auto_silent\n"
    )
    inventory.write_text(f"[targets]\n{line}", encoding="utf-8")
    return inventory


def _mock_check(server: Server, scenario: Scenario) -> tuple[str, str, bool, str, int]:
    applied = Run.objects.filter(
        server=server,
        scenario=scenario,
        kind=Run.Kind.APPLY,
        status=Run.Status.SUCCESS,
    ).exists()
    command = f"ansible-playbook (mock) --check {scenario.slug}"
    if applied:
        log = (
            f"[mock] check · сервер={server.name} · сценарий={scenario.slug}\n"
            "ok: состояние соответствует сценарию\n"
            "PLAY RECAP: changed=0 failed=0\n"
        )
        return log, "расхождений нет\n", True, command, 0

    log = (
        f"[mock] check · сервер={server.name} · сценарий={scenario.slug}\n"
        "ok: sshd PasswordAuthentication уже no\n"
        "changed: пакет curl отсутствует — был бы установлен\n"
        "changed: служба chrony не active — была бы запущена\n"
    )
    diff = (
        "--- before\n+++ after\n"
        "-# PasswordAuthentication yes\n"
        "+PasswordAuthentication no\n"
        "# tag: ssh\n"
        "+package: curl (present)\n"
        "# tag: packages\n"
        "+service: chrony (started)\n"
        "# tag: time\n"
    )
    return log, diff, True, command, 0


def _mock_apply(server: Server, scenario: Scenario) -> tuple[str, str, bool, str, int]:
    command = f"ansible-playbook (mock) {scenario.slug}"
    log = (
        f"[mock] apply · сервер={server.name} · сценарий={scenario.slug}\n"
        "changed: установлены пакеты\n"
        "changed: sshd_config\n"
        "changed: chrony started\n"
        "PLAY RECAP: changed=3 failed=0\n"
    )
    return log, "(изменено в mock)", True, command, 0


def _missing_ssh_key_message() -> str:
    return (
        "Для живой проверки/применения укажите путь к SSH-ключу в карточке сервера. "
        "Без ключа Ansible не запускается (в mock-режиме ключ не обязателен)."
    )


def _run_ansible(
    server: Server, scenario: Scenario, *, check: bool
) -> tuple[str, str, bool, str, int]:
    if not (server.ssh_key_path or "").strip():
        return _missing_ssh_key_message(), "", False, "", 1

    playbook = _playbook_path(scenario)
    if not playbook.is_file():
        return f"Playbook не найден: {playbook}", "", False, "", 1

    binary = settings.ANSIBLE_PLAYBOOK_BIN
    if not shutil.which(binary) and not Path(binary).exists():
        return (
            f"ansible-playbook не найден ({binary}). "
            "Поставьте Ansible или включите FLEET_MOCK_RUNNER=1.",
            "",
            False,
            binary,
            127,
        )

    with tempfile.TemporaryDirectory(prefix="fleet-ansible-") as tmp:
        tmp_path = Path(tmp)
        inventory = _write_inventory(server, tmp_path)
        cmd = [
            binary,
            str(playbook),
            "-i",
            str(inventory),
            "--diff",
        ]
        if check:
            cmd.append("--check")
        tags = scenario.tag_list()
        if tags:
            cmd.extend(["--tags", ",".join(tags)])

        command = " ".join(cmd)
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        ok = proc.returncode == 0
        return output, output, ok, command, proc.returncode


def run_check(server: Server, scenario: Scenario) -> Run:
    run = Run.objects.create(
        server=server,
        scenario=scenario,
        kind=Run.Kind.CHECK,
        status=Run.Status.RUNNING,
        mock=settings.FLEET_MOCK_RUNNER,
    )
    if settings.FLEET_MOCK_RUNNER:
        log, diff, ok, command, exit_code = _mock_check(server, scenario)
    else:
        log, diff, ok, command, exit_code = _run_ansible(server, scenario, check=True)

    run.log = log
    run.diff_text = diff
    run.command = command
    run.exit_code = exit_code
    run.status = Run.Status.SUCCESS if ok else Run.Status.FAILED
    run.finished_at = timezone.now()
    run.save()
    return run


def run_apply(server: Server, scenario: Scenario, *, snapshot_name: str = "") -> Run:
    run = Run.objects.create(
        server=server,
        scenario=scenario,
        kind=Run.Kind.APPLY,
        status=Run.Status.RUNNING,
        snapshot_name=snapshot_name,
        mock=settings.FLEET_MOCK_RUNNER,
    )
    if settings.FLEET_MOCK_RUNNER:
        log, diff, ok, command, exit_code = _mock_apply(server, scenario)
    else:
        log, diff, ok, command, exit_code = _run_ansible(server, scenario, check=False)

    run.log = log
    run.diff_text = diff
    run.command = command
    run.exit_code = exit_code
    run.status = Run.Status.SUCCESS if ok else Run.Status.FAILED
    run.finished_at = timezone.now()
    run.save()
    return run
