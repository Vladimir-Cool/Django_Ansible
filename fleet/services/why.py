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


def load_why_for_diff(
    scenario: Scenario | None, diff_text: str | None
) -> list[dict[str, str]]:
    """«Зачем» только для изменившихся пунктов, когда это можно вывести из diff."""
    items = load_why_texts(scenario)
    return filter_why_by_diff(items, diff_text or "")


def filter_why_by_diff(
    items: list[dict[str, str]], diff_text: str
) -> list[dict[str, str]]:
    if not items:
        return []
    if _diff_has_no_changes(diff_text):
        return []
    matched = [item for item in items if _tag_mentioned_in_diff(item["tag"], diff_text)]
    # Если теги в diff не размечены — показать полный список (лучше, чем молчать).
    return matched if matched else items


def _diff_has_no_changes(diff_text: str) -> bool:
    text = (diff_text or "").strip().lower()
    if not text:
        return True
    if "расхождений нет" in text:
        return True
    if "no changes" in text:
        return True
    return False


def _tag_mentioned_in_diff(tag: str, diff_text: str) -> bool:
    lowered = diff_text.lower()
    needle = tag.strip().lower()
    if not needle:
        return False
    return needle in lowered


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
