"""Короткие «зачем» из why.yml рядом с playbook сценария."""

from __future__ import annotations

from pathlib import Path

from django.conf import settings

from fleet.models import Scenario


def why_path_for(scenario: Scenario) -> Path:
    return Path(settings.SCENARIOS_DIR) / Path(scenario.playbook_path).parent / "why.yml"


def load_why_texts(scenario: Scenario | None) -> list[dict[str, str]]:
    """Вернуть [{tag, text}, ...] из why.yml; нет файла или ошибка — []."""
    if scenario is None:
        return []
    path = why_path_for(scenario)
    if not path.is_file():
        return []
    try:
        return _parse_why_file(path)
    except OSError:
        return []


def _parse_why_file(path: Path) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, rest = line.partition(":")
        tag = key.strip()
        text = rest.strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in {'"', "'"}:
            text = text[1:-1]
        if tag and text:
            items.append({"tag": tag, "text": text})
    return items
