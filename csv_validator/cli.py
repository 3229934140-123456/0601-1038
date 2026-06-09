import os
import sys
import json
from typing import Optional

import click
import pandas as pd

from csv_validator import __version__
from csv_validator.models import Container
from csv_validator.reader import (
    read_containers, read_vessel_info, read_custom_rules, filter_containers
)
from csv_validator.validator import run_all_validations, get_teu
from csv_validator.exporter import (
    print_summary, print_table, generate_bay_summary, generate_size_distribution,
    generate_type_distribution, generate_issues_dataframe, generate_fix_list,
    compare_planned_vs_actual, generate_move_suggestions,
    export_to_excel, export_briefing,
)
from csv_validator.rules_manager import (
    list_rules, add_rule, remove_rule, enable_rule, disable_rule,
    get_enabled_rules, reset_rules,
)


@click.group()
@click.version_option(__version__, "-v", "--version", prog_name="csv-validator")
@click.help_option("-h", "--help")
def cli():
    """水路运输集装箱配载校验命令行工具

    供码头计划员在装船前批量检查配载文件，提供校验、汇总、比对、导出、整改、规则管理等功能。
    """
    pass


def _load_and_validate(stowage_file: str, vessel_file: Optional[str],
                       vessel_name: Optional[str], voyage_no: Optional[str],
                       date: Optional[str], rules_file: Optional[str]):
    containers = read_containers(stowage_file)
    vessel = read_vessel_info(
        vessel_file,
        vessel_name=vessel_name or "",
        voyage_no=voyage_no or "",
        departure_date=date or "",
    )

    containers, vessel = filter_containers(
        containers, vessel_name, voyage_no, date, vessel
    )

    custom_rules = get_enabled_rules()
    if rules_file:
        external_rules = read_custom_rules(rules_file)
        external_rules = [r for r in external_rules if r.get("enabled", True)]
        custom_rules.extend(external_rules)

    result = run_all_validations(vessel, containers, custom_rules)
    return result


@cli.command("check")
@click.argument("stowage_file", type=click.Path(exists=True))
@click.option("-vf", "--vessel-file", type=click.Path(exists=True), help="船舶信息文件 (JSON)")
@click.option("-vn", "--vessel-name", help="过滤: 船名")
@click.option("-vo", "--voyage-no", help="过滤: 航次")
@click.option("-d", "--date", help="过滤: 开航日期 (YYYY-MM-DD)")
@click.option("-r", "--rules-file", type=click.Path(exists=True), help="自定义规则文件 (JSON)")
@click.option("-l", "--level", type=click.Choice(["ALL", "ERROR", "WARNING"]), default="ALL", help="显示问题级别")
@click.option("-o", "--output", type=click.Path(), help="导出报告路径 (.xlsx)")
@click.help_option("-h", "--help")
def check_cmd(stowage_file, vessel_file, vessel_name, voyage_no, date, rules_file, level, output):
    """校验配载文件的完整性和合规性

    STORAGE_FILE: 配载文件路径，支持 .csv / .xlsx / .json
    """
    try:
        result = _load_and_validate(stowage_file, vessel_file, vessel_name, voyage_no, date, rules_file)

        print_summary(result)

        issues_df = generate_issues_dataframe(result, level)
        if not issues_df.empty:
            print_table(issues_df, f"问题清单 ({len(issues_df)} 项)")

        if output:
            out_path = export_to_excel(result, output)
            click.echo(f"\n✅ 详细报告已导出至: {out_path}")

        sys.exit(1 if result.has_errors else 0)

    except Exception as e:
        click.echo(f"❌ 错误: {e}", err=True)
        sys.exit(2)


@cli.command("summary")
@click.argument("stowage_file", type=click.Path(exists=True))
@click.option("-vf", "--vessel-file", type=click.Path(exists=True), help="船舶信息文件 (JSON)")
@click.option("-vn", "--vessel-name", help="过滤: 船名")
@click.option("-vo", "--voyage-no", help="过滤: 航次")
@click.option("-d", "--date", help="过滤: 开航日期 (YYYY-MM-DD)")
@click.option("--bay/--no-bay", default=True, help="是否显示贝位汇总")
@click.option("--size/--no-size", default=True, help="是否显示箱型尺寸分布")
@click.help_option("-h", "--help")
def summary_cmd(stowage_file, vessel_file, vessel_name, voyage_no, date, bay, size):
    """查看配载统计汇总信息

    包括总箱量、TEU、重量分布、贝位汇总、箱型分布等。
    """
    try:
        result = _load_and_validate(stowage_file, vessel_file, vessel_name, voyage_no, date, None)
        print_summary(result)

        if bay:
            print_table(generate_bay_summary(result), "贝位汇总")

        if size:
            print_table(generate_size_distribution(result), "箱型尺寸分布")
            print_table(generate_type_distribution(result), "箱型类别分布")

    except Exception as e:
        click.echo(f"❌ 错误: {e}", err=True)
        sys.exit(2)


@cli.command("compare")
@click.argument("planned_file", type=click.Path(exists=True))
@click.argument("actual_file", type=click.Path(exists=True))
@click.option("-vf", "--vessel-file", type=click.Path(exists=True), help="船舶信息文件 (JSON)")
@click.option("-o", "--output", type=click.Path(), help="导出比对报告 (.xlsx)")
@click.help_option("-h", "--help")
def compare_cmd(planned_file, actual_file, vessel_file, output):
    """比对计划配载与实际配载的差异

    PLANNED_FILE: 计划配载文件
    ACTUAL_FILE:  实际配载文件
    """
    try:
        planned = read_containers(planned_file)
        actual = read_containers(actual_file)
        vessel = read_vessel_info(vessel_file)

        comparison = compare_planned_vs_actual(planned, actual)

        print(f"\n{'='*60}")
        print(f"  计划 vs 实际 配载比对")
        print(f"{'='*60}")
        print(f"  计划箱量:   {comparison['planned_count']}")
        print(f"  实际箱量:   {comparison['actual_count']}")
        print(f"  匹配箱量:   {comparison['match_count']}")
        print(f"  仅在计划:   {len(comparison['only_in_planned'])}")
        print(f"  仅在实际:   {len(comparison['only_in_actual'])}")
        print(f"  位置不一致: {len(comparison['position_mismatch'])}")
        print(f"{'='*60}\n")

        if comparison["only_in_planned"]:
            df = pd.DataFrame([c.to_dict() for c in comparison["only_in_planned"]])
            print_table(df[["箱号", "箱型尺寸", "毛重(吨)", "贝位", "列位", "层位"]], "仅在计划中的箱子")

        if comparison["only_in_actual"]:
            df = pd.DataFrame([c.to_dict() for c in comparison["only_in_actual"]])
            print_table(df[["箱号", "箱型尺寸", "毛重(吨)", "贝位", "列位", "层位"]], "仅在实际中的箱子")

        if comparison["position_mismatch"]:
            print_table(pd.DataFrame(comparison["position_mismatch"]), "位置不一致的箱子")

        if output:
            result = run_all_validations(vessel, actual, get_enabled_rules())
            out_path = export_to_excel(result, output)
            with pd.ExcelWriter(out_path, engine="openpyxl", mode="a") as writer:
                if comparison["only_in_planned"]:
                    pd.DataFrame([c.to_dict() for c in comparison["only_in_planned"]]).to_excel(
                        writer, sheet_name="仅计划有", index=False
                    )
                if comparison["only_in_actual"]:
                    pd.DataFrame([c.to_dict() for c in comparison["only_in_actual"]]).to_excel(
                        writer, sheet_name="仅实际有", index=False
                    )
                if comparison["position_mismatch"]:
                    pd.DataFrame(comparison["position_mismatch"]).to_excel(
                        writer, sheet_name="位置差异", index=False
                    )
            click.echo(f"\n✅ 比对报告已导出至: {out_path}")

    except Exception as e:
        click.echo(f"❌ 错误: {e}", err=True)
        sys.exit(2)


@cli.command("export")
@click.argument("stowage_file", type=click.Path(exists=True))
@click.option("-o", "--output", type=click.Path(), required=True, help="导出文件路径 (.xlsx 或 .txt)")
@click.option("-vf", "--vessel-file", type=click.Path(exists=True), help="船舶信息文件 (JSON)")
@click.option("-vn", "--vessel-name", help="过滤: 船名")
@click.option("-vo", "--voyage-no", help="过滤: 航次")
@click.option("-d", "--date", help="过滤: 开航日期 (YYYY-MM-DD)")
@click.option("-r", "--rules-file", type=click.Path(exists=True), help="自定义规则文件 (JSON)")
@click.option("--format", "fmt", type=click.Choice(["excel", "briefing"]), default="excel",
              help="导出格式: excel=详细Excel, briefing=简报文本")
@click.help_option("-h", "--help")
def export_cmd(stowage_file, output, vessel_file, vessel_name, voyage_no, date, rules_file, fmt):
    """导出校验报告

    支持导出详细 Excel 报告或纯文本简报。
    """
    try:
        result = _load_and_validate(stowage_file, vessel_file, vessel_name, voyage_no, date, rules_file)

        if fmt == "excel":
            out_path = export_to_excel(result, output)
        else:
            out_path = export_briefing(result, output)

        click.echo(f"✅ 报告已导出至: {out_path}")

    except Exception as e:
        click.echo(f"❌ 错误: {e}", err=True)
        sys.exit(2)


@cli.command("fix")
@click.argument("stowage_file", type=click.Path(exists=True))
@click.option("-vf", "--vessel-file", type=click.Path(exists=True), help="船舶信息文件 (JSON)")
@click.option("-vn", "--vessel-name", help="过滤: 船名")
@click.option("-vo", "--voyage-no", help="过滤: 航次")
@click.option("-d", "--date", help="过滤: 开航日期 (YYYY-MM-DD)")
@click.option("-r", "--rules-file", type=click.Path(exists=True), help="自定义规则文件 (JSON)")
@click.option("--list-only", is_flag=True, help="仅列出整改项，不移箱")
@click.option("-o", "--output", type=click.Path(), help="导出整改结果 (.xlsx)")
@click.help_option("-h", "--help")
def fix_cmd(stowage_file, vessel_file, vessel_name, voyage_no, date, rules_file, list_only, output):
    """生成整改清单和移箱建议

    列出所有需要整改的问题，并提供模拟移箱建议。
    """
    try:
        result = _load_and_validate(stowage_file, vessel_file, vessel_name, voyage_no, date, rules_file)

        fix_df = generate_fix_list(result)
        print_table(fix_df, f"整改清单 (共 {len(fix_df)} 项待整改)")

        if not list_only:
            suggestions = generate_move_suggestions(result)
            if suggestions:
                print_table(pd.DataFrame(suggestions), f"模拟移箱建议 (共 {len(suggestions)} 条)")
            else:
                click.echo("\n✅ 暂无移箱建议，配载方案无需调整")

        if output:
            out_path = export_to_excel(result, output)
            click.echo(f"\n✅ 整改报告已导出至: {out_path}")

        if fix_df.empty:
            click.echo("\n🎉 恭喜！没有需要整改的错误项。")

    except Exception as e:
        click.echo(f"❌ 错误: {e}", err=True)
        sys.exit(2)


@cli.group("rule")
@click.help_option("-h", "--help")
def rule_cmd():
    """自定义校验规则管理

    支持列出、添加、删除、启用、禁用自定义校验规则。
    """
    pass


@rule_cmd.command("list")
@click.help_option("-h", "--help")
def rule_list():
    """列出所有自定义规则"""
    rules = list_rules()
    if not rules:
        click.echo("暂无自定义规则。")
        return

    rows = []
    for idx, r in enumerate(rules, 1):
        rows.append({
            "序号": idx,
            "代码": r.get("code", "-"),
            "名称": r.get("name", "-"),
            "级别": r.get("level", "-"),
            "状态": "启用" if r.get("enabled", True) else "禁用",
            "说明": r.get("message", "-"),
        })
    print_table(pd.DataFrame(rows), f"自定义规则列表 (共 {len(rules)} 条)")


@rule_cmd.command("add")
@click.option("-n", "--name", required=True, help="规则名称")
@click.option("-c", "--code", required=True, help="规则代码，如 CUS-001")
@click.option("-l", "--level", type=click.Choice(["ERROR", "WARNING", "INFO"]), default="WARNING",
              help="问题级别")
@click.option("--condition-field", required=True, help="条件字段，如 gross_weight")
@click.option("--condition-op", type=click.Choice(["eq", "ne", "gt", "lt", "gte", "lte", "in"]),
              default="eq", help="条件操作符")
@click.option("--condition-value", required=True, help="条件值")
@click.option("-m", "--message", required=True, help="触发时显示的消息")
@click.option("-s", "--suggestion", help="整改建议")
@click.help_option("-h", "--help")
def rule_add(name, code, level, condition_field, condition_op, condition_value, message, suggestion):
    """添加一条自定义规则"""
    try:
        value = condition_value
        if condition_op in ("gt", "lt", "gte", "lte"):
            value = float(value)
        elif condition_op == "eq" and value.lower() in ("true", "false"):
            value = value.lower() == "true"

        rule = {
            "name": name,
            "code": code,
            "type": "condition",
            "level": level,
            "condition": {
                condition_field: {"op": condition_op, "value": value} if condition_op != "eq" else value
            },
            "message": message,
            "suggestion": suggestion or "",
            "enabled": True,
        }
        add_rule(rule)
        click.echo(f"✅ 规则已添加: {name} ({code})")
    except Exception as e:
        click.echo(f"❌ 添加失败: {e}", err=True)
        sys.exit(2)


@rule_cmd.command("remove")
@click.argument("code")
@click.help_option("-h", "--help")
def rule_remove(code):
    """删除指定代码的规则"""
    if remove_rule(code):
        click.echo(f"✅ 规则已删除: {code}")
    else:
        click.echo(f"❌ 未找到规则: {code}", err=True)
        sys.exit(1)


@rule_cmd.command("enable")
@click.argument("code")
@click.help_option("-h", "--help")
def rule_enable(code):
    """启用指定规则"""
    if enable_rule(code):
        click.echo(f"✅ 规则已启用: {code}")
    else:
        click.echo(f"❌ 未找到规则: {code}", err=True)
        sys.exit(1)


@rule_cmd.command("disable")
@click.argument("code")
@click.help_option("-h", "--help")
def rule_disable(code):
    """禁用指定规则"""
    if disable_rule(code):
        click.echo(f"✅ 规则已禁用: {code}")
    else:
        click.echo(f"❌ 未找到规则: {code}", err=True)
        sys.exit(1)


@rule_cmd.command("reset")
@click.confirmation_option(prompt="确定要重置为默认规则吗？现有自定义规则将被清除。")
@click.help_option("-h", "--help")
def rule_reset():
    """重置规则为默认值"""
    reset_rules()
    click.echo("✅ 规则已重置为默认值")


@rule_cmd.command("export")
@click.argument("output", type=click.Path())
@click.help_option("-h", "--help")
def rule_export(output):
    """导出当前所有规则为 JSON 文件"""
    rules = list_rules()
    with open(output, "w", encoding="utf-8") as f:
        json.dump(rules, f, ensure_ascii=False, indent=2)
    click.echo(f"✅ 规则已导出至: {output}")


@rule_cmd.command("import")
@click.argument("rules_file", type=click.Path(exists=True))
@click.help_option("-h", "--help")
def rule_import(rules_file):
    """从 JSON 文件导入规则"""
    try:
        imported = read_custom_rules(rules_file)
        current = list_rules()
        existing_codes = {r.get("code") for r in current}
        added = 0
        for r in imported:
            if r.get("code") not in existing_codes:
                add_rule(r)
                added += 1
        click.echo(f"✅ 已导入 {added} 条新规则（跳过 {len(imported) - added} 条已存在的规则）")
    except Exception as e:
        click.echo(f"❌ 导入失败: {e}", err=True)
        sys.exit(2)


@cli.command("help")
@click.argument("topic", required=False, type=click.Choice(
    ["check", "summary", "compare", "export", "fix", "rule", "format", "examples"]
))
@click.help_option("-h", "--help")
def help_cmd(topic):
    """查看详细帮助文档"""
    help_texts = {
        "check": """
check 命令 - 校验配载文件

用法:
  csv-validator check <配载文件> [选项]

说明:
  对配载文件执行全面校验，包括:
  - 箱号格式校验 (11位标准格式)
  - 箱型尺寸识别 (20GP, 40GP, 40HC, 45HC, 20RF, 40RF 等)
  - 重复箱号与重复位置检查
  - 重量校验（单箱限重、单贝限重）
  - 危险品隔离检查 (IMDG规则)
  - 冷藏箱电源位核对
  - 左右舷偏载检查
  - 位置范围校验

示例:
  csv-validator check stowage.csv
  csv-validator check stowage.xlsx -vn "远洋号" -vo "V2024001" -l ERROR
  csv-validator check stowage.csv -o report.xlsx
""",
        "summary": """
summary 命令 - 查看汇总统计

用法:
  csv-validator summary <配载文件> [选项]

说明:
  展示配载方案的统计信息:
  - 总箱量、总 TEU、总重量
  - 左右舷重量分布与偏载比例
  - 按贝位汇总箱量、TEU、重量、冷藏箱数、危险品数
  - 箱型尺寸分布统计
  - 箱型类别分布统计

示例:
  csv-validator summary stowage.csv
  csv-validator summary stowage.csv --no-bay
""",
        "compare": """
compare 命令 - 计划 vs 实际比对

用法:
  csv-validator compare <计划文件> <实际文件> [选项]

说明:
  比对两份配载文件的差异:
  - 箱量差异统计
  - 仅在计划中出现的箱子
  - 仅在实际中出现的箱子
  - 位置不一致的箱子（箱号相同但贝/列/层不同）

示例:
  csv-validator compare planned.csv actual.csv
  csv-validator compare planned.xlsx actual.xlsx -o diff_report.xlsx
""",
        "export": """
export 命令 - 导出报告

用法:
  csv-validator export <配载文件> -o <输出路径> [选项]

格式选项:
  --format excel     导出详细 Excel 报告（多工作表）
  --format briefing  导出纯文本简报

Excel 报告包含以下工作表:
  - 汇总: 基本信息与校验结论
  - 贝位汇总: 按贝位统计
  - 箱号清单: 所有箱子详情
  - 问题清单: 所有发现的问题
  - 整改清单: 需要整改的错误项
  - 移箱建议: 模拟移箱方案
  - 箱型分布: 尺寸/类别分布

示例:
  csv-validator export stowage.csv -o report.xlsx
  csv-validator export stowage.csv -o briefing.txt --format briefing
""",
        "fix": """
fix 命令 - 整改清单与移箱建议

用法:
  csv-validator fix <配载文件> [选项]

说明:
  1. 列出所有 ERROR 级别的问题作为整改清单
  2. 自动生成模拟移箱建议，包括:
     - 左右舷偏载调整建议
     - 冷藏箱移至有电源位置
     - 危险品隔离距离调整
     - 重复箱号/位置冲突处理

示例:
  csv-validator fix stowage.csv
  csv-validator fix stowage.csv --list-only
  csv-validator fix stowage.csv -o fix_report.xlsx
""",
        "rule": """
rule 命令组 - 自定义规则管理

子命令:
  rule list     列出所有规则
  rule add      添加新规则
  rule remove   删除规则
  rule enable   启用规则
  rule disable  禁用规则
  rule reset    重置为默认规则
  rule export   导出规则到 JSON
  rule import   从 JSON 导入规则

规则条件字段:
  container_no, size, container_type, gross_weight,
  bay, row, tier, is_reefer, reefer_power_needed,
  reefer_temperature, is_dangerous, imdg_class,
  un_no, port_of_discharge, operator

操作符: eq(等于), ne(不等于), gt(大于), lt(小于), gte(>=), lte(<=), in(在列表中)

示例:
  csv-validator rule list
  csv-validator rule add -n "禁止超25吨" -c CUS-001 -l ERROR \\
      --condition-field gross_weight --condition-op gt --condition-value 25 \\
      -m "禁止装载超过25吨的箱子" -s "请更换箱子或减少货物"
""",
        "format": """
配载文件格式说明

支持的文件格式:
  - CSV (.csv)
  - Excel (.xlsx, .xls)
  - JSON (.json)

必需列:
  - 箱号 (container_no): 11位标准箱号

推荐列:
  - 箱型尺寸 (size): 如 20GP, 40HC, 40RF 等
  - 类型 (type): GP/RF/OT/FR/TK/DG
  - 毛重 (weight): 单位吨
  - 贝位 (bay): 整数
  - 列位 (row): 整数 (<=40左舷, >40右舷)
  - 层位 (tier): 整数
  - 是否冷藏箱 (is_reefer): 是/否
  - 是否需电源 (reefer_power): 是/否
  - 设定温度 (temperature): 摄氏度
  - 是否危险品 (dangerous): 是/否
  - IMDG类别 (imdg_class): 如 3, 8, 9 等
  - UN编号 (un_no): 如 UN1203
  - 卸货港 (pod): 三字码
  - 船公司 (operator): 如 MAERSK, COSCO
  - 备注 (remarks)

列名支持中英文别名，程序会自动识别。
""",
        "examples": """
完整使用示例

1. 基本校验
   csv-validator check examples/stowage_sample.csv

2. 带过滤条件校验
   csv-validator check stowage.xlsx -vn "远洋号" -vo "V2024-001" -d "2024-06-15"

3. 只看错误并导出报告
   csv-validator check stowage.csv -l ERROR -o validation_report.xlsx

4. 查看汇总统计
   csv-validator summary stowage.csv

5. 比对计划与实际
   csv-validator compare planned.csv actual.csv -o diff_report.xlsx

6. 生成整改清单和移箱建议
   csv-validator fix stowage.csv -o fix_report.xlsx

7. 导出简报
   csv-validator export stowage.csv -o daily_briefing.txt --format briefing

8. 添加自定义规则
   csv-validator rule add -n "限重25吨" -c CUS-LIMIT -l ERROR \\
       --condition-field gross_weight --condition-op gt --condition-value 25 \\
       -m "超过25吨限重" -s "请分票装载"

9. 列出规则
   csv-validator rule list

10. 使用外部规则文件校验
    csv-validator check stowage.csv -r my_rules.json
""",
    }

    if topic:
        click.echo(help_texts.get(topic, f"未知主题: {topic}"))
    else:
        click.echo("""
可用帮助主题:
  check      校验命令详情
  summary    汇总统计命令详情
  compare    比对命令详情
  export     导出命令详情
  fix        整改命令详情
  rule       规则管理详情
  format     配载文件格式说明
  examples   完整使用示例

用法: csv-validator help <主题>
""")


if __name__ == "__main__":
    cli()
