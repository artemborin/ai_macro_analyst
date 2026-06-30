"""Editable YAML rule handling for macro news classification."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


REQUIRED_RULE_FIELDS = {
    "id",
    "enabled",
    "topic",
    "priority",
    "include_terms",
    "exclude_terms",
    "impact_channels",
    "affected_sectors",
    "rationale",
}


@dataclass
class NewsRule:
    id: str
    enabled: bool
    topic: str
    priority: int
    include_terms: list[str]
    required_terms: list[str] = field(default_factory=list)
    exclude_terms: list[str] = field(default_factory=list)
    impact_channels: list[str] = field(default_factory=list)
    affected_sectors: list[str] = field(default_factory=list)
    rationale: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NewsRule":
        missing = REQUIRED_RULE_FIELDS - set(data)
        if missing:
            raise ValueError(f"rule {data.get('id', '<unknown>')} missing fields: {sorted(missing)}")
        return cls(
            id=str(data["id"]),
            enabled=bool(data["enabled"]),
            topic=str(data["topic"]),
            priority=int(data["priority"]),
            include_terms=[str(term) for term in data["include_terms"]],
            required_terms=[str(term) for term in data.get("required_terms", [])],
            exclude_terms=[str(term) for term in data.get("exclude_terms", [])],
            impact_channels=[str(channel) for channel in data.get("impact_channels", [])],
            affected_sectors=[str(sector) for sector in data.get("affected_sectors", [])],
            rationale=str(data.get("rationale", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "enabled": self.enabled,
            "topic": self.topic,
            "priority": self.priority,
            "include_terms": self.include_terms,
            "required_terms": self.required_terms,
            "exclude_terms": self.exclude_terms,
            "impact_channels": self.impact_channels,
            "affected_sectors": self.affected_sectors,
            "rationale": self.rationale,
        }


def load_rules(path: Path) -> list[NewsRule]:
    data = _load_rules_data(path)
    return [NewsRule.from_dict(rule) for rule in data["rules"]]


def validate_rules(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        rules = load_rules(path)
    except Exception as exc:
        return [str(exc)]

    seen: set[str] = set()
    for rule in rules:
        if rule.id in seen:
            errors.append(f"duplicate rule id: {rule.id}")
        seen.add(rule.id)
        if not rule.include_terms:
            errors.append(f"{rule.id}: include_terms must not be empty")
        if not 1 <= rule.priority <= 5:
            errors.append(f"{rule.id}: priority must be between 1 and 5")
    return errors


def list_rule_dicts(path: Path) -> list[dict[str, Any]]:
    return [rule.to_dict() for rule in load_rules(path)]


def get_rule(path: Path, rule_id: str) -> dict[str, Any]:
    for rule in load_rules(path):
        if rule.id == rule_id:
            return rule.to_dict()
    raise KeyError(f"rule not found: {rule_id}")


def add_rule(path: Path, rule: NewsRule) -> None:
    data = _load_rules_data(path)
    if any(existing["id"] == rule.id for existing in data["rules"]):
        raise ValueError(f"rule already exists: {rule.id}")
    data["rules"].append(rule.to_dict())
    _write_rules_data(path, data)


def update_rule(path: Path, rule_id: str, updates: dict[str, Any]) -> None:
    data = _load_rules_data(path)
    for rule in data["rules"]:
        if rule["id"] == rule_id:
            rule.update({key: value for key, value in updates.items() if value is not None})
            NewsRule.from_dict(rule)
            _write_rules_data(path, data)
            return
    raise KeyError(f"rule not found: {rule_id}")


def delete_rule(path: Path, rule_id: str) -> None:
    data = _load_rules_data(path)
    remaining = [rule for rule in data["rules"] if rule["id"] != rule_id]
    if len(remaining) == len(data["rules"]):
        raise KeyError(f"rule not found: {rule_id}")
    data["rules"] = remaining
    _write_rules_data(path, data)


def set_rule_enabled(path: Path, rule_id: str, enabled: bool) -> None:
    update_rule(path, rule_id, {"enabled": enabled})


def _load_rules_data(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"rules": []}
    with path.open() as f:
        data = yaml.safe_load(f) or {}
    if "rules" not in data or not isinstance(data["rules"], list):
        raise ValueError(f"{path}: expected top-level 'rules' list")
    return data


def _write_rules_data(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)
