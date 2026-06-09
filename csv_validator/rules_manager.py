import os
import json
from typing import List, Dict, Any


DEFAULT_RULES = [
    {
        "name": "超重箱限制",
        "code": "CUS-WGT",
        "type": "condition",
        "level": "WARNING",
        "condition": {"gross_weight": {"op": "gt", "value": 28.0}},
        "message": "箱子毛重超过28吨，属于超重箱，需特别标注",
        "suggestion": "请确认该超重箱配载在底层位置，并通知现场作业注意",
        "enabled": True,
    },
    {
        "name": "危险品甲板要求",
        "code": "CUS-DG",
        "type": "condition",
        "level": "WARNING",
        "condition": {"is_dangerous": True, "tier": {"op": "lt", "value": 80}},
        "message": "危险品配载在舱内，建议确认是否符合隔离要求",
        "suggestion": "如无特殊要求，建议将危险品配载在甲板层便于应急处理",
        "enabled": True,
    },
    {
        "name": "冷藏箱顶层限制",
        "code": "CUS-RF",
        "type": "condition",
        "level": "WARNING",
        "condition": {"is_reefer": True, "tier": {"op": "lt", "value": 80}},
        "message": "冷藏箱配载在舱内，请确认是否有电源供应",
        "suggestion": "冷藏箱通常应配载在甲板层有电源插座的位置",
        "enabled": True,
    },
]


def get_rules_path() -> str:
    home = os.path.expanduser("~")
    config_dir = os.path.join(home, ".csv_validator")
    os.makedirs(config_dir, exist_ok=True)
    return os.path.join(config_dir, "custom_rules.json")


def load_rules() -> List[Dict[str, Any]]:
    path = get_rules_path()
    if not os.path.exists(path):
        save_rules(DEFAULT_RULES)
        return list(DEFAULT_RULES)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return data
        return data.get("rules", [])
    except Exception:
        return list(DEFAULT_RULES)


def save_rules(rules: List[Dict[str, Any]]) -> None:
    path = get_rules_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rules, f, ensure_ascii=False, indent=2)


def list_rules() -> List[Dict[str, Any]]:
    return load_rules()


def add_rule(rule: Dict[str, Any]) -> None:
    rules = load_rules()
    if "enabled" not in rule:
        rule["enabled"] = True
    rules.append(rule)
    save_rules(rules)


def remove_rule(code: str) -> bool:
    rules = load_rules()
    new_rules = [r for r in rules if r.get("code") != code]
    if len(new_rules) != len(rules):
        save_rules(new_rules)
        return True
    return False


def enable_rule(code: str) -> bool:
    rules = load_rules()
    found = False
    for r in rules:
        if r.get("code") == code:
            r["enabled"] = True
            found = True
    if found:
        save_rules(rules)
    return found


def disable_rule(code: str) -> bool:
    rules = load_rules()
    found = False
    for r in rules:
        if r.get("code") == code:
            r["enabled"] = False
            found = True
    if found:
        save_rules(rules)
    return found


def get_enabled_rules() -> List[Dict[str, Any]]:
    return [r for r in load_rules() if r.get("enabled", True)]


def reset_rules() -> None:
    save_rules(DEFAULT_RULES)
