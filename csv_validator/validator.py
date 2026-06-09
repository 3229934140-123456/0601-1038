from typing import List, Dict, Set, Tuple
from collections import defaultdict
from csv_validator.models import Container, Vessel, ValidationIssue, ValidationResult


VALID_SIZES = {"20GP", "40GP", "40HC", "45HC", "20RF", "40RF", "40RQ", "20OT", "40OT", "20FR", "40FR", "20TK", "40TK"}

VALID_CONTAINER_TYPES = {"GP", "RF", "RQ", "OT", "FR", "TK", "DG"}

IMDG_SEGREGATION_RULES = {
    "1": {"1": 0, "2": 3, "3": 3, "4.1": 3, "4.2": 3, "4.3": 3, "5.1": 3, "5.2": 3, "6.1": 3, "8": 3, "9": 2},
    "2": {"1": 3, "2": 0, "3": 2, "4.1": 2, "4.2": 2, "4.3": 2, "5.1": 2, "5.2": 2, "6.1": 2, "8": 2, "9": 1},
    "3": {"1": 3, "2": 2, "3": 2, "4.1": 2, "4.2": 2, "4.3": 2, "5.1": 2, "5.2": 2, "6.1": 2, "8": 2, "9": 1},
    "4.1": {"1": 3, "2": 2, "3": 2, "4.1": 1, "4.2": 2, "4.3": 2, "5.1": 2, "5.2": 2, "6.1": 2, "8": 2, "9": 1},
    "4.2": {"1": 3, "2": 2, "3": 2, "4.1": 2, "4.2": 1, "4.3": 2, "5.1": 2, "5.2": 2, "6.1": 2, "8": 2, "9": 1},
    "4.3": {"1": 3, "2": 2, "3": 2, "4.1": 2, "4.2": 2, "4.3": 1, "5.1": 2, "5.2": 2, "6.1": 2, "8": 2, "9": 1},
    "5.1": {"1": 3, "2": 2, "3": 2, "4.1": 2, "4.2": 2, "4.3": 2, "5.1": 1, "5.2": 2, "6.1": 2, "8": 2, "9": 1},
    "5.2": {"1": 3, "2": 2, "3": 2, "4.1": 2, "4.2": 2, "4.3": 2, "5.1": 2, "5.2": 1, "6.1": 2, "8": 2, "9": 1},
    "6.1": {"1": 3, "2": 2, "3": 2, "4.1": 2, "4.2": 2, "4.3": 2, "5.1": 2, "5.2": 2, "6.1": 1, "8": 2, "9": 1},
    "8": {"1": 3, "2": 2, "3": 2, "4.1": 2, "4.2": 2, "4.3": 2, "5.1": 2, "5.2": 2, "6.1": 2, "8": 1, "9": 1},
    "9": {"1": 2, "2": 1, "3": 1, "4.1": 1, "4.2": 1, "4.3": 1, "5.1": 1, "5.2": 1, "6.1": 1, "8": 1, "9": 0},
}

MAX_WEIGHT_PER_CONTAINER = {"20": 30.48, "40": 30.48, "45": 30.48}


def validate_container_no(container_no: str) -> bool:
    if not container_no or len(container_no) != 11:
        return False
    if not container_no[:4].isalpha():
        return False
    if not container_no[4:10].isdigit():
        return False
    if not container_no[10].isdigit():
        return False
    return True


def validate_size(size: str) -> bool:
    if not size:
        return False
    return size.upper() in VALID_SIZES


def get_teu(size: str) -> float:
    if not size:
        return 1.0
    prefix = size[:2].upper()
    if prefix.startswith("2"):
        return 1.0
    elif prefix.startswith("4"):
        return 2.0
    return 1.0


def calculate_distance(c1: Container, c2: Container) -> int:
    bay_diff = abs(c1.bay - c2.bay)
    row_diff = abs(c1.row - c2.row)
    tier_diff = abs(c1.tier - c2.tier)
    return max(bay_diff, row_diff, tier_diff)


def validate_duplicate_containers(containers: List[Container]) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    container_map: Dict[str, List[Container]] = defaultdict(list)
    position_map: Dict[str, List[Container]] = defaultdict(list)

    for c in containers:
        container_map[c.container_no].append(c)
        position_map[c.position_key].append(c)

    for cn, c_list in container_map.items():
        if len(c_list) > 1:
            positions = ", ".join([f"贝{c.bay}列{c.row}层{c.tier}" for c in c_list])
            issues.append(ValidationIssue(
                level="ERROR",
                code="DUP-001",
                container_no=cn,
                position=positions,
                message=f"箱号 {cn} 重复出现 {len(c_list)} 次",
                suggestion="请核对箱号，删除重复配载或修正箱号"
            ))

    for pos, c_list in position_map.items():
        if len(c_list) > 1:
            nos = ", ".join([c.container_no for c in c_list])
            pos_c = c_list[0]
            issues.append(ValidationIssue(
                level="ERROR",
                code="DUP-002",
                container_no=nos,
                position=f"贝{pos_c.bay}列{pos_c.row}层{pos_c.tier}",
                message=f"位置 贝{pos_c.bay}列{pos_c.row}层{pos_c.tier} 被多个箱子占用: {nos}",
                suggestion="请调整配载位置，确保每个箱位只配一个箱子"
            ))

    return issues


def validate_container_format(containers: List[Container]) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []

    for c in containers:
        if not validate_container_no(c.container_no):
            issues.append(ValidationIssue(
                level="ERROR",
                code="FMT-001",
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message=f"箱号格式不正确: {c.container_no}（应为4字母+7数字共11位）",
                suggestion="请核对箱号是否正确输入"
            ))

        if not validate_size(c.size):
            issues.append(ValidationIssue(
                level="WARNING",
                code="FMT-002",
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message=f"箱型尺寸未识别: {c.size}",
                suggestion="请核对箱型，支持: 20GP, 40GP, 40HC, 45HC, 20RF, 40RF 等"
            ))


    return issues


def validate_weight(containers: List[Container], vessel: Vessel) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    bay_weights: Dict[int, float] = defaultdict(float)

    for c in containers:
        if c.gross_weight <= 0:
            issues.append(ValidationIssue(
                level="WARNING",
                code="WGT-001",
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message=f"箱子毛重异常: {c.gross_weight} 吨",
                suggestion="请确认重量数据是否正确"
            ))

        prefix = c.size[:2].upper() if c.size else "20"
        max_w = MAX_WEIGHT_PER_CONTAINER.get(prefix, 30.48)
        if c.gross_weight > max_w:
            issues.append(ValidationIssue(
                level="ERROR",
                code="WGT-002",
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message=f"箱子毛重 {c.gross_weight} 吨超限（最大 {max_w} 吨）",
                suggestion=f"请确认重量或改用更大载重的箱型，最大允许 {max_w} 吨"
            ))

        bay_weights[c.bay] += c.gross_weight

    for bay, weight in bay_weights.items():
        if weight > vessel.max_weight_per_bay:
            issues.append(ValidationIssue(
                level="WARNING",
                code="WGT-003",
                container_no=None,
                position=f"贝{bay}",
                message=f"贝位 {bay} 总重量 {weight:.2f} 吨超限（限制 {vessel.max_weight_per_bay} 吨）",
                suggestion=f"请分散该贝位箱子到其他贝位，控制单贝重量不超过 {vessel.max_weight_per_bay} 吨"
            ))

    return issues


def validate_dangerous_goods(containers: List[Container]) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    dg_containers = [c for c in containers if c.is_dangerous]

    for c in dg_containers:
        if not c.imdg_class:
            issues.append(ValidationIssue(
                level="ERROR",
                code="DG-001",
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message="危险品缺少IMDG类别信息",
                suggestion="请补充IMDG类别信息（如 3, 8, 9 等）"
            ))
        if not c.un_no:
            issues.append(ValidationIssue(
                level="WARNING",
                code="DG-002",
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message="危险品缺少UN编号",
                suggestion="请补充UN编号"
            ))

    for i in range(len(dg_containers)):
        for j in range(i + 1, len(dg_containers)):
            c1, c2 = dg_containers[i], dg_containers[j]
            if not c1.imdg_class or not c2.imdg_class:
                continue

            rule = IMDG_SEGREGATION_RULES.get(c1.imdg_class, {})
            min_distance = rule.get(c2.imdg_class, 2)

            if min_distance > 0:
                actual_dist = calculate_distance(c1, c2)
                if actual_dist < min_distance:
                    issues.append(ValidationIssue(
                        level="ERROR",
                        code="DG-003",
                        container_no=f"{c1.container_no}/{c2.container_no}",
                        position=f"贝{c1.bay}-贝{c2.bay}",
                        message=f"危险品隔离距离不足: IMDG {c1.imdg_class} 与 IMDG {c2.imdg_class} 需要至少 {min_distance} 个箱位距离，实际 {actual_dist}",
                        suggestion=f"请将 {c1.container_no} 与 {c2.container_no} 至少间隔 {min_distance} 个箱位配载"
                    ))

    return issues


def validate_reefer(containers: List[Container], vessel: Vessel) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []

    for c in containers:
        if c.is_reefer and c.reefer_power_needed:
            if not vessel.has_reefer_plug(c.bay, c.row, c.tier):
                issues.append(ValidationIssue(
                    level="ERROR",
                    code="RF-001",
                    container_no=c.container_no,
                    position=f"贝{c.bay}列{c.row}层{c.tier}",
                    message="冷藏箱配载位置无电源插座",
                    suggestion="请将冷藏箱移至配备电源插座的位置（通常为特定贝位的甲板层）"
                ))
            if c.reefer_temperature is None:
                issues.append(ValidationIssue(
                    level="WARNING",
                    code="RF-002",
                    container_no=c.container_no,
                    position=f"贝{c.bay}列{c.row}层{c.tier}",
                    message="冷藏箱未设置运输温度",
                    suggestion="请补充设定温度（如 -18°C, 2°C 等）"
                ))

    return issues


def validate_trim(containers: List[Container], threshold_percent: float = 5.0) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    port_weight = 0.0
    starboard_weight = 0.0

    for c in containers:
        if c.side == "PORT":
            port_weight += c.gross_weight
        else:
            starboard_weight += c.gross_weight

    total = port_weight + starboard_weight
    if total > 0:
        diff = abs(starboard_weight - port_weight)
        pct = diff / total * 100
        if pct > threshold_percent:
            heavier = "右舷" if starboard_weight > port_weight else "左舷"
            issues.append(ValidationIssue(
                level="WARNING",
                code="TRM-001",
                container_no=None,
                position="-",
                message=f"左右舷偏载: {heavier}较重，差值 {diff:.2f} 吨，占比 {pct:.2f}%（左舷: {port_weight:.2f} 吨, 右舷: {starboard_weight:.2f} 吨）",
                suggestion=f"请将 {heavier} 的部分箱子移至对侧，使左右舷重量差控制在 {threshold_percent}% 以内"
            ))

    return issues


def validate_positions(containers: List[Container], vessel: Vessel) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    max_deck_tier = 80 + vessel.max_tier * 10

    for c in containers:
        if c.bay < 1 or c.bay > vessel.total_bays * 2:
            issues.append(ValidationIssue(
                level="ERROR",
                code="POS-001",
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message=f"贝位号 {c.bay} 超出范围（1-{vessel.total_bays * 2}）",
                suggestion=f"请确认贝位号，有效范围 1-{vessel.total_bays * 2}"
            ))

        if c.row < 1 or c.row > 80:
            issues.append(ValidationIssue(
                level="ERROR",
                code="POS-002",
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message=f"列位号 {c.row} 超出范围（1-80）",
                suggestion="请确认列位号，有效范围 1-80（<=40为左舷，>40为右舷）"
            ))

        is_valid_tier = (1 <= c.tier <= vessel.max_tier * 10) or (80 <= c.tier <= max_deck_tier)
        if not is_valid_tier:
            issues.append(ValidationIssue(
                level="ERROR",
                code="POS-003",
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message=f"层位号 {c.tier} 超出范围（舱内: 1-{vessel.max_tier * 10}, 甲板: 80-{max_deck_tier}）",
                suggestion=f"请确认层位号，舱内层 1-{vessel.max_tier * 10}，甲板层 80-{max_deck_tier}"
            ))

    return issues


def run_all_validations(vessel: Vessel, containers: List[Container], custom_rules: List[Dict] = None) -> ValidationResult:
    result = ValidationResult(vessel=vessel, containers=containers)

    result.issues.extend(validate_duplicate_containers(containers))
    result.issues.extend(validate_container_format(containers))
    result.issues.extend(validate_weight(containers, vessel))
    result.issues.extend(validate_dangerous_goods(containers))
    result.issues.extend(validate_reefer(containers, vessel))
    result.issues.extend(validate_trim(containers))
    result.issues.extend(validate_positions(containers, vessel))

    if custom_rules:
        for rule in custom_rules:
            if rule.get("enabled", True):
                result.issues.extend(apply_custom_rule(containers, vessel, rule))

    result.total_weight = sum(c.gross_weight for c in containers)
    result.port_side_weight = sum(c.gross_weight for c in containers if c.side == "PORT")
    result.starboard_side_weight = sum(c.gross_weight for c in containers if c.side == "STARBOARD")
    result.total_teu = sum(get_teu(c.size) for c in containers)

    bay_summary: Dict[int, Dict] = defaultdict(lambda: {"count": 0, "weight": 0.0, "teu": 0.0, "reefers": 0, "dangerous": 0})
    for c in containers:
        bs = bay_summary[c.bay]
        bs["count"] += 1
        bs["weight"] += c.gross_weight
        bs["teu"] += get_teu(c.size)
        if c.is_reefer:
            bs["reefers"] += 1
        if c.is_dangerous:
            bs["dangerous"] += 1
    result.bay_summary = dict(bay_summary)

    for c in containers:
        result.size_distribution[c.size] = result.size_distribution.get(c.size, 0) + 1
        ctype = c.container_type or "GP"
        result.type_distribution[ctype] = result.type_distribution.get(ctype, 0) + 1

    return result


def apply_custom_rule(containers: List[Container], vessel: Vessel, rule: Dict) -> List[ValidationIssue]:
    issues: List[ValidationIssue] = []
    rule_type = rule.get("type", "")
    condition = rule.get("condition", {})
    message = rule.get("message", "自定义规则触发")
    level = rule.get("level", "WARNING")
    code = rule.get("code", "CUS-001")
    suggestion = rule.get("suggestion", "")

    for c in containers:
        matched = True
        for key, expected in condition.items():
            actual = getattr(c, key, None)
            if isinstance(expected, dict):
                op = expected.get("op", "eq")
                val = expected.get("value")
                if op == "gt" and not (actual is not None and actual > val):
                    matched = False
                elif op == "lt" and not (actual is not None and actual < val):
                    matched = False
                elif op == "gte" and not (actual is not None and actual >= val):
                    matched = False
                elif op == "lte" and not (actual is not None and actual <= val):
                    matched = False
                elif op == "eq" and actual != val:
                    matched = False
                elif op == "ne" and actual == val:
                    matched = False
                elif op == "in" and actual not in val:
                    matched = False
            elif actual != expected:
                matched = False

        if matched:
            issues.append(ValidationIssue(
                level=level,
                code=code,
                container_no=c.container_no,
                position=f"贝{c.bay}列{c.row}层{c.tier}",
                message=message,
                suggestion=suggestion
            ))

    return issues
