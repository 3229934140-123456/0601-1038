from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from enum import Enum
from datetime import datetime


class ContainerSize(Enum):
    SIZE_20 = "20GP"
    SIZE_40 = "40GP"
    SIZE_40HC = "40HC"
    SIZE_45 = "45HC"


class ContainerType(Enum):
    GENERAL = "GP"
    REEFER = "RF"
    DANGEROUS = "DG"
    OPEN_TOP = "OT"
    FLAT_RACK = "FR"
    TANK = "TK"


class IMDGClass(Enum):
    CLASS_1 = "1"
    CLASS_2 = "2"
    CLASS_3 = "3"
    CLASS_4_1 = "4.1"
    CLASS_4_2 = "4.2"
    CLASS_4_3 = "4.3"
    CLASS_5_1 = "5.1"
    CLASS_5_2 = "5.2"
    CLASS_6_1 = "6.1"
    CLASS_6_2 = "6.2"
    CLASS_7 = "7"
    CLASS_8 = "8"
    CLASS_9 = "9"


@dataclass
class Container:
    container_no: str
    size: str
    container_type: str
    gross_weight: float
    bay: int
    row: int
    tier: int
    is_reefer: bool = False
    reefer_power_needed: bool = False
    reefer_temperature: Optional[float] = None
    is_dangerous: bool = False
    imdg_class: Optional[str] = None
    un_no: Optional[str] = None
    port_of_discharge: Optional[str] = None
    operator: Optional[str] = None
    remarks: Optional[str] = None
    vessel_name: Optional[str] = None
    voyage_no: Optional[str] = None
    departure_date: Optional[str] = None

    @property
    def position_key(self) -> str:
        return f"{self.bay:03d}{self.row:03d}{self.tier:03d}"

    @property
    def side(self) -> str:
        if self.row <= 40:
            return "PORT"
        else:
            return "STARBOARD"

    @property
    def length_ft(self) -> int:
        size_map = {"20": 20, "40": 40, "45": 45}
        prefix = self.size[:2]
        return size_map.get(prefix, 20)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "箱号": self.container_no,
            "箱型尺寸": self.size,
            "类型": self.container_type,
            "毛重(吨)": round(self.gross_weight, 2),
            "贝位": self.bay,
            "列位": self.row,
            "层位": self.tier,
            "是否冷藏箱": "是" if self.is_reefer else "否",
            "是否需电源": "是" if self.reefer_power_needed else "否",
            "设定温度": self.reefer_temperature,
            "是否危险品": "是" if self.is_dangerous else "否",
            "IMDG类别": self.imdg_class,
            "UN编号": self.un_no,
            "卸货港": self.port_of_discharge,
            "船公司": self.operator,
            "船名": self.vessel_name,
            "航次": self.voyage_no,
            "开航日期": self.departure_date,
            "备注": self.remarks,
        }


@dataclass
class Vessel:
    vessel_name: str
    voyage_no: str
    departure_date: str
    total_bays: int = 20
    max_tier: int = 8
    max_weight_per_bay: float = 200.0
    total_capacity_teu: int = 2000
    reefer_plugs: Dict[str, bool] = field(default_factory=dict)

    def has_reefer_plug(self, bay: int, row: int, tier: int) -> bool:
        key = f"{bay:03d}{row:03d}{tier:03d}"
        return self.reefer_plugs.get(key, False)


@dataclass
class ValidationIssue:
    level: str
    code: str
    container_no: Optional[str]
    position: Optional[str]
    message: str
    suggestion: Optional[str] = None
    detail: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "级别": self.level,
            "代码": self.code,
            "箱号": self.container_no or "-",
            "位置": self.position or "-",
            "问题描述": self.message,
            "整改建议": self.suggestion or "-",
        }


@dataclass
class ValidationResult:
    vessel: Vessel
    containers: List[Container]
    issues: List[ValidationIssue] = field(default_factory=list)
    total_weight: float = 0.0
    port_side_weight: float = 0.0
    starboard_side_weight: float = 0.0
    total_teu: float = 0.0
    bay_summary: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    size_distribution: Dict[str, int] = field(default_factory=dict)
    type_distribution: Dict[str, int] = field(default_factory=dict)

    @property
    def has_errors(self) -> bool:
        return any(i.level == "ERROR" for i in self.issues)

    @property
    def has_warnings(self) -> bool:
        return any(i.level == "WARNING" for i in self.issues)

    @property
    def error_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "ERROR")

    @property
    def warning_count(self) -> int:
        return sum(1 for i in self.issues if i.level == "WARNING")

    @property
    def trim_moment(self) -> float:
        return self.starboard_side_weight - self.port_side_weight

    @property
    def trim_percentage(self) -> float:
        if self.total_weight == 0:
            return 0.0
        return abs(self.trim_moment) / self.total_weight * 100
