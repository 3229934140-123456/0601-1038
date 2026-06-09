import os
import json
import csv
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime

import pandas as pd

from csv_validator.models import Container, Vessel


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        return val.strip().lower() in {"是", "true", "yes", "y", "1", "t"}
    return False


def _parse_float(val: Any, default: float = 0.0) -> float:
    if val is None or (isinstance(val, str) and val.strip() == ""):
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _parse_int(val: Any, default: int = 0) -> int:
    if val is None or (isinstance(val, str) and val.strip() == ""):
        return default
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return default


def _parse_str(val: Any, default: str = "") -> str:
    if val is None:
        return default
    s = str(val).strip()
    return s if s else default


def read_containers_from_csv(file_path: str) -> List[Container]:
    containers: List[Container] = []

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")

    df = pd.read_csv(file_path, dtype=str).fillna("")

    column_mapping = {
        "container_no": ["箱号", "container_no", "container_no", "CONTAINER_NO", "箱号箱号"],
        "size": ["箱型尺寸", "size", "SIZE", "箱型", "尺寸", "箱型/尺寸"],
        "container_type": ["类型", "type", "TYPE", "箱类", "container_type"],
        "gross_weight": ["毛重", "毛重(吨)", "重量", "weight", "gross_weight", "WEIGHT"],
        "bay": ["贝位", "bay", "BAY", "贝", "舱位"],
        "row": ["列位", "row", "ROW", "列"],
        "tier": ["层位", "tier", "TIER", "层"],
        "is_reefer": ["是否冷藏箱", "is_reefer", "REEFER", "冷藏", "冷藏箱"],
        "reefer_power_needed": ["是否需电源", "reefer_power", "需电源", "电源", "reefer_power_needed"],
        "reefer_temperature": ["设定温度", "温度", "temperature", "reefer_temperature", "TEMP"],
        "is_dangerous": ["是否危险品", "is_dangerous", "危险品", "DG", "dangerous"],
        "imdg_class": ["IMDG类别", "imdg_class", "IMDG", "危品类别", "类别"],
        "un_no": ["UN编号", "un_no", "UN", "UN号"],
        "port_of_discharge": ["卸货港", "port_of_discharge", "POD", "目的港", "卸港"],
        "operator": ["船公司", "operator", "OPERATOR", "承运人", "船东"],
        "remarks": ["备注", "remarks", "REMARKS", "说明"],
    }

    def find_col(target_names):
        cols_lower = {c.lower().strip(): c for c in df.columns}
        for name in target_names:
            if name in df.columns:
                return name
            if name.lower() in cols_lower:
                return cols_lower[name.lower()]
        return None

    actual_cols = {}
    for field_name, candidates in column_mapping.items():
        actual_cols[field_name] = find_col(candidates)

    if actual_cols["container_no"] is None:
        raise ValueError(f"CSV文件缺少箱号列，支持的列名: {column_mapping['container_no']}")

    for idx, row in df.iterrows():
        try:
            container = Container(
                container_no=_parse_str(row.get(actual_cols["container_no"], "")),
                size=_parse_str(row.get(actual_cols["size"], ""), "20GP"),
                container_type=_parse_str(row.get(actual_cols["container_type"], ""), "GP"),
                gross_weight=_parse_float(row.get(actual_cols["gross_weight"], 0)),
                bay=_parse_int(row.get(actual_cols["bay"], 0)),
                row=_parse_int(row.get(actual_cols["row"], 0)),
                tier=_parse_int(row.get(actual_cols["tier"], 0)),
                is_reefer=_parse_bool(row.get(actual_cols["is_reefer"], False)),
                reefer_power_needed=_parse_bool(row.get(actual_cols["reefer_power_needed"], False)),
                reefer_temperature=_parse_float(row.get(actual_cols["reefer_temperature"], None), None) if row.get(actual_cols["reefer_temperature"]) is not None and str(row.get(actual_cols["reefer_temperature"])).strip() != "" else None,
                is_dangerous=_parse_bool(row.get(actual_cols["is_dangerous"], False)),
                imdg_class=_parse_str(row.get(actual_cols["imdg_class"], "")) or None,
                un_no=_parse_str(row.get(actual_cols["un_no"], "")) or None,
                port_of_discharge=_parse_str(row.get(actual_cols["port_of_discharge"], "")) or None,
                operator=_parse_str(row.get(actual_cols["operator"], "")) or None,
                remarks=_parse_str(row.get(actual_cols["remarks"], "")) or None,
            )

            size_upper = container.size.upper()
            if not container.container_type:
                if "RF" in size_upper or "RQ" in size_upper:
                    container.container_type = "RF"
                    container.is_reefer = True
                    container.reefer_power_needed = True
                elif "OT" in size_upper:
                    container.container_type = "OT"
                elif "FR" in size_upper:
                    container.container_type = "FR"
                elif "TK" in size_upper:
                    container.container_type = "TK"
                else:
                    container.container_type = "GP"

            if container.container_no:
                containers.append(container)
        except Exception as e:
            print(f"警告: 第{idx+2}行解析失败: {e}")
            continue

    return containers


def read_containers_from_excel(file_path: str, sheet_name: Optional[str] = None) -> List[Container]:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")

    df = pd.read_excel(file_path, sheet_name=sheet_name if sheet_name else 0, dtype=str).fillna("")
    tmp_csv = os.path.join(os.path.dirname(file_path), f"._tmp_{os.path.basename(file_path)}.csv")
    df.to_csv(tmp_csv, index=False, quoting=csv.QUOTE_ALL)
    containers = read_containers_from_csv(tmp_csv)
    try:
        os.remove(tmp_csv)
    except:
        pass
    return containers


def read_containers_from_json(file_path: str) -> List[Container]:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    containers: List[Container] = []
    items = data if isinstance(data, list) else data.get("containers", [])

    for item in items:
        try:
            container = Container(
                container_no=_parse_str(item.get("container_no", item.get("箱号", ""))),
                size=_parse_str(item.get("size", item.get("箱型尺寸", "")), "20GP"),
                container_type=_parse_str(item.get("container_type", item.get("类型", "")), "GP"),
                gross_weight=_parse_float(item.get("gross_weight", item.get("毛重", 0))),
                bay=_parse_int(item.get("bay", item.get("贝位", 0))),
                row=_parse_int(item.get("row", item.get("列位", 0))),
                tier=_parse_int(item.get("tier", item.get("层位", 0))),
                is_reefer=_parse_bool(item.get("is_reefer", item.get("是否冷藏箱", False))),
                reefer_power_needed=_parse_bool(item.get("reefer_power_needed", item.get("是否需电源", False))),
                reefer_temperature=item.get("reefer_temperature", item.get("设定温度")),
                is_dangerous=_parse_bool(item.get("is_dangerous", item.get("是否危险品", False))),
                imdg_class=_parse_str(item.get("imdg_class", item.get("IMDG类别", ""))) or None,
                un_no=_parse_str(item.get("un_no", item.get("UN编号", ""))) or None,
                port_of_discharge=_parse_str(item.get("port_of_discharge", item.get("卸货港", ""))) or None,
                operator=_parse_str(item.get("operator", item.get("船公司", ""))) or None,
                remarks=_parse_str(item.get("remarks", item.get("备注", ""))) or None,
            )
            if container.container_no:
                containers.append(container)
        except Exception as e:
            print(f"警告: 解析条目失败: {e}")
            continue

    return containers


def read_containers(file_path: str) -> List[Container]:
    ext = os.path.splitext(file_path)[1].lower()
    if ext in (".csv",):
        return read_containers_from_csv(file_path)
    elif ext in (".xlsx", ".xls"):
        return read_containers_from_excel(file_path)
    elif ext in (".json",):
        return read_containers_from_json(file_path)
    else:
        raise ValueError(f"不支持的文件格式: {ext}，支持 .csv, .xlsx, .xls, .json")


def read_vessel_info(file_path: Optional[str] = None, **kwargs) -> Vessel:
    if file_path and os.path.exists(file_path):
        ext = os.path.splitext(file_path)[1].lower()
        if ext in (".json",):
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return Vessel(
                vessel_name=data.get("vessel_name", data.get("船名", "未知船舶")),
                voyage_no=data.get("voyage_no", data.get("航次", "N/A")),
                departure_date=data.get("departure_date", data.get("开航日期", datetime.now().strftime("%Y-%m-%d"))),
                total_bays=int(data.get("total_bays", data.get("总贝位数", 20))),
                max_tier=int(data.get("max_tier", data.get("最大层数", 8))),
                max_weight_per_bay=float(data.get("max_weight_per_bay", data.get("单贝限重", 200.0))),
                total_capacity_teu=int(data.get("total_capacity_teu", data.get("总容量TEU", 2000))),
                reefer_plugs=data.get("reefer_plugs", data.get("冷藏箱电源位", {})),
            )

    vessel_name = kwargs.get("vessel_name", "未知船舶")
    voyage_no = kwargs.get("voyage_no", "N/A")
    departure_date = kwargs.get("departure_date", datetime.now().strftime("%Y-%m-%d"))
    total_bays = int(kwargs.get("total_bays", 20))
    max_tier = int(kwargs.get("max_tier", 8))
    max_weight_per_bay = float(kwargs.get("max_weight_per_bay", 200.0))

    reefer_plugs: Dict[str, bool] = {}
    for bay in range(2, total_bays * 2, 2):
        for tier in [80, 82, 84, 86]:
            for row in [10, 12, 14, 50, 52, 54, 56]:
                key = f"{bay:03d}{row:02d}{tier:02d}"
                reefer_plugs[key] = True

    return Vessel(
        vessel_name=vessel_name,
        voyage_no=voyage_no,
        departure_date=departure_date,
        total_bays=total_bays,
        max_tier=max_tier,
        max_weight_per_bay=max_weight_per_bay,
        reefer_plugs=reefer_plugs,
    )


def read_custom_rules(file_path: str) -> List[Dict]:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"自定义规则文件不存在: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        return data
    elif isinstance(data, dict):
        return data.get("rules", [])
    return []


def filter_containers(containers: List[Container], vessel_name: Optional[str] = None,
                      voyage_no: Optional[str] = None, date: Optional[str] = None,
                      vessel: Optional[Vessel] = None) -> Tuple[List[Container], Optional[Vessel]]:
    if vessel:
        if vessel_name and vessel.vessel_name != vessel_name:
            return [], vessel
        if voyage_no and vessel.voyage_no != voyage_no:
            return [], vessel
        if date and vessel.departure_date != date:
            return [], vessel
    return containers, vessel
