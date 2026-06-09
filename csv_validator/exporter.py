import os
import json
from typing import List, Dict, Any, Tuple
from collections import defaultdict

import pandas as pd
from tabulate import tabulate

from csv_validator.models import Container, ValidationResult, ValidationIssue


def generate_bay_summary(result: ValidationResult) -> pd.DataFrame:
    rows = []
    for bay in sorted(result.bay_summary.keys()):
        info = result.bay_summary[bay]
        rows.append({
            "贝位": bay,
            "箱量": info["count"],
            "TEU": round(info["teu"], 1),
            "总重量(吨)": round(info["weight"], 2),
            "冷藏箱": info["reefers"],
            "危险品": info["dangerous"],
        })
    return pd.DataFrame(rows)


def generate_size_distribution(result: ValidationResult) -> pd.DataFrame:
    rows = []
    for size, count in sorted(result.size_distribution.items()):
        rows.append({"箱型尺寸": size, "数量": count})
    return pd.DataFrame(rows)


def generate_type_distribution(result: ValidationResult) -> pd.DataFrame:
    rows = []
    for ctype, count in sorted(result.type_distribution.items()):
        rows.append({"箱型类别": ctype, "数量": count})
    return pd.DataFrame(rows)


def generate_issues_dataframe(result: ValidationResult, level_filter: str = "ALL") -> pd.DataFrame:
    issues = result.issues
    if level_filter != "ALL":
        issues = [i for i in issues if i.level == level_filter]
    rows = [i.to_dict() for i in issues]
    if not rows:
        return pd.DataFrame(columns=["级别", "代码", "箱号", "位置", "问题描述", "整改建议"])
    return pd.DataFrame(rows)


def generate_fix_list(result: ValidationResult) -> pd.DataFrame:
    error_issues = [i for i in result.issues if i.level == "ERROR"]
    rows = []
    for idx, issue in enumerate(error_issues, 1):
        rows.append({
            "序号": idx,
            "问题代码": issue.code,
            "涉及箱号": issue.container_no or "-",
            "所在位置": issue.position or "-",
            "问题描述": issue.message,
            "整改建议": issue.suggestion or "-",
            "状态": "待整改",
        })
    if not rows:
        return pd.DataFrame(columns=["序号", "问题代码", "涉及箱号", "所在位置", "问题描述", "整改建议", "状态"])
    return pd.DataFrame(rows)


def compare_planned_vs_actual(planned: List[Container], actual: List[Container]) -> Dict[str, Any]:
    planned_map = {c.container_no: c for c in planned}
    actual_map = {c.container_no: c for c in actual}

    only_in_planned = [c for c in planned if c.container_no not in actual_map]
    only_in_actual = [c for c in actual if c.container_no not in planned_map]

    position_mismatch = []
    for cn, pc in planned_map.items():
        if cn in actual_map:
            ac = actual_map[cn]
            if pc.bay != ac.bay or pc.row != ac.row or pc.tier != ac.tier:
                position_mismatch.append({
                    "箱号": cn,
                    "计划位置": f"贝{pc.bay}列{pc.row}层{pc.tier}",
                    "实际位置": f"贝{ac.bay}列{ac.row}层{ac.tier}",
                })

    return {
        "planned_count": len(planned),
        "actual_count": len(actual),
        "match_count": len(planned) - len(only_in_planned),
        "only_in_planned": only_in_planned,
        "only_in_actual": only_in_actual,
        "position_mismatch": position_mismatch,
    }


def generate_move_suggestions(result: ValidationResult) -> List[Dict[str, Any]]:
    suggestions = []

    trim_issues = [i for i in result.issues if i.code == "TRM-001"]
    if trim_issues:
        heavier_side = "STARBOARD" if result.starboard_side_weight > result.port_side_weight else "PORT"
        heavier_containers = sorted(
            [c for c in result.containers if c.side == heavier_side],
            key=lambda c: c.gross_weight,
            reverse=True
        )
        target_diff = abs(result.trim_moment) / 2
        moved = 0.0
        for c in heavier_containers[:5]:
            if moved >= target_diff:
                break
            new_row = c.row + 40 if c.row <= 40 else c.row - 40
            suggestions.append({
                "类型": "调整偏载",
                "箱号": c.container_no,
                "原位置": f"贝{c.bay}列{c.row}层{c.tier}",
                "建议位置": f"贝{c.bay}列{new_row}层{c.tier}",
                "原因": f"将 {c.gross_weight:.2f} 吨箱子移至对侧以平衡左右舷",
            })
            moved += c.gross_weight

    rf_issues = [i for i in result.issues if i.code == "RF-001"]
    for issue in rf_issues:
        rf_c = next((c for c in result.containers if c.container_no == issue.container_no), None)
        if rf_c:
            suggestions.append({
                "类型": "冷藏箱移箱",
                "箱号": issue.container_no,
                "原位置": issue.position or f"贝{rf_c.bay}列{rf_c.row}层{rf_c.tier}",
                "建议位置": "配备冷藏电源的甲板层（通常为偶数贝位80层以上）",
                "原因": "当前位置无冷藏电源插座",
            })

    dg_issues = [i for i in result.issues if i.code == "DG-003"]
    for issue in dg_issues:
        suggestions.append({
            "类型": "危险品隔离",
            "箱号": issue.container_no or "-",
            "原位置": issue.position or "-",
            "建议位置": "至少间隔2个箱位以上的不同区域",
            "原因": issue.message,
        })

    dup_issues = [i for i in result.issues if i.code.startswith("DUP-")]
    for issue in dup_issues:
        suggestions.append({
            "类型": "去重/位置冲突",
            "箱号": issue.container_no or "-",
            "原位置": issue.position or "-",
            "建议位置": "核实后重新分配唯一箱位",
            "原因": issue.message,
        })

    return suggestions


def print_table(df: pd.DataFrame, title: str = "") -> None:
    if title:
        print(f"\n{'='*60}")
        print(f"  {title}")
        print(f"{'='*60}")
    if df.empty:
        print("  (无数据)")
        return
    print(tabulate(df, headers="keys", tablefmt="simple", showindex=False))


def print_summary(result: ValidationResult) -> None:
    print(f"\n{'='*60}")
    print(f"  配载校验汇总报告 - {result.vessel.vessel_name}")
    print(f"{'='*60}")
    print(f"  船名:        {result.vessel.vessel_name}")
    print(f"  航次:        {result.vessel.voyage_no}")
    print(f"  开航日期:    {result.vessel.departure_date}")
    print(f"-" * 60)
    print(f"  总箱量:      {len(result.containers)} 箱")
    print(f"  总 TEU:      {result.total_teu:.1f} TEU")
    print(f"  总重量:      {result.total_weight:.2f} 吨")
    print(f"  左舷重量:    {result.port_side_weight:.2f} 吨")
    print(f"  右舷重量:    {result.starboard_side_weight:.2f} 吨")
    print(f"  偏载差值:    {result.trim_moment:.2f} 吨 ({result.trim_percentage:.2f}%)")
    print(f"-" * 60)
    print(f"  错误数:      {result.error_count}")
    print(f"  警告数:      {result.warning_count}")
    print(f"  校验结果:    {'⚠️  存在错误，请整改' if result.has_errors else ('✅ 通过（有警告）' if result.has_warnings else '✅ 全部通过')}")
    print(f"{'='*60}\n")


def export_to_excel(result: ValidationResult, output_path: str, include_details: bool = True) -> str:
    if not output_path.lower().endswith(".xlsx"):
        output_path += ".xlsx"

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        summary_df = pd.DataFrame([{
            "船名": result.vessel.vessel_name,
            "航次": result.vessel.voyage_no,
            "开航日期": result.vessel.departure_date,
            "总箱量": len(result.containers),
            "总TEU": round(result.total_teu, 1),
            "总重量(吨)": round(result.total_weight, 2),
            "左舷重量(吨)": round(result.port_side_weight, 2),
            "右舷重量(吨)": round(result.starboard_side_weight, 2),
            "偏载差值(吨)": round(result.trim_moment, 2),
            "偏载比例(%)": round(result.trim_percentage, 2),
            "错误数": result.error_count,
            "警告数": result.warning_count,
            "校验结论": "不通过" if result.has_errors else ("有警告" if result.has_warnings else "通过"),
        }])
        summary_df.to_excel(writer, sheet_name="汇总", index=False)

        generate_bay_summary(result).to_excel(writer, sheet_name="贝位汇总", index=False)

        if include_details:
            containers_df = pd.DataFrame([c.to_dict() for c in result.containers])
            containers_df.to_excel(writer, sheet_name="箱号清单", index=False)

        generate_issues_dataframe(result).to_excel(writer, sheet_name="问题清单", index=False)
        generate_fix_list(result).to_excel(writer, sheet_name="整改清单", index=False)

        suggestions = generate_move_suggestions(result)
        if suggestions:
            pd.DataFrame(suggestions).to_excel(writer, sheet_name="移箱建议", index=False)

        generate_size_distribution(result).to_excel(writer, sheet_name="箱型分布", index=False)

    return output_path


def export_briefing(result: ValidationResult, output_path: str) -> str:
    if not output_path.lower().endswith(".txt"):
        output_path += ".txt"

    lines = []
    lines.append("=" * 60)
    lines.append("  水路运输集装箱配载校验简报")
    lines.append("=" * 60)
    lines.append(f"船名:        {result.vessel.vessel_name}")
    lines.append(f"航次:        {result.vessel.voyage_no}")
    lines.append(f"开航日期:    {result.vessel.departure_date}")
    lines.append(f"生成时间:    {pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("-" * 60)
    lines.append("【基本信息】")
    lines.append(f"  总箱量:      {len(result.containers)} 箱")
    lines.append(f"  总 TEU:      {result.total_teu:.1f} TEU")
    lines.append(f"  总重量:      {result.total_weight:.2f} 吨")
    lines.append(f"  左舷重量:    {result.port_side_weight:.2f} 吨")
    lines.append(f"  右舷重量:    {result.starboard_side_weight:.2f} 吨")
    lines.append(f"  偏载比例:    {result.trim_percentage:.2f}%")
    lines.append("-" * 60)
    lines.append("【校验结果】")
    lines.append(f"  错误:  {result.error_count} 项")
    lines.append(f"  警告:  {result.warning_count} 项")
    lines.append(f"  结论:  {'不通过，请整改' if result.has_errors else ('有条件通过（存在警告）' if result.has_warnings else '通过')}")
    lines.append("-" * 60)

    errors = [i for i in result.issues if i.level == "ERROR"]
    if errors:
        lines.append("【主要问题】")
        for i, issue in enumerate(errors[:10], 1):
            lines.append(f"  {i}. [{issue.code}] {issue.message}")
            if issue.suggestion:
                lines.append(f"     建议: {issue.suggestion}")
        if len(errors) > 10:
            lines.append(f"  ... 还有 {len(errors) - 10} 项错误，请查看详细报告")

    lines.append("-" * 60)
    lines.append("【贝位汇总 (前10位)】")
    bay_df = generate_bay_summary(result).head(10)
    for _, row in bay_df.iterrows():
        lines.append(f"  贝{int(row['贝位']):02d}: {int(row['箱量'])}箱 / {row['TEU']}TEU / {row['总重量(吨)']}吨")

    lines.append("=" * 60)

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return output_path
