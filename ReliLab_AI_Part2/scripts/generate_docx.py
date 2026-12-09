"""Create the member-2 handoff document."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "ReliLab_AI_成员2交付说明.docx"


def set_run_font(run, name: str = "Microsoft YaHei", size: float = 10.5) -> None:
    run.font.name = name
    run.font.size = Pt(size)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)


def shade_cell(cell, fill: str) -> None:
    cell_properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    cell_properties.append(shading)


def add_code(document: Document, text: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.left_indent = Cm(0.6)
    paragraph.paragraph_format.space_after = Pt(6)
    run = paragraph.add_run(text)
    set_run_font(run, "Consolas", 8.5)
    run.font.color.rgb = RGBColor(31, 55, 72)
    paragraph_format = paragraph._p.get_or_add_pPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), "EEF3F5")
    paragraph_format.append(shading)


def add_table(document: Document, headers: list[str], rows: list[list[str]]) -> None:
    table = document.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        cell.text = header
        shade_cell(cell, "17324D")
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for run in cell.paragraphs[0].runs:
            set_run_font(run, size=9)
            run.font.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
    for row_index, row in enumerate(rows):
        cells = table.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = value
            cells[index].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if row_index % 2 == 1:
                shade_cell(cells[index], "F1F5F8")
            for run in cells[index].paragraphs[0].runs:
                set_run_font(run, size=9)


def main() -> None:
    document = Document()
    section = document.sections[0]
    section.top_margin = Cm(1.8)
    section.bottom_margin = Cm(1.7)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)

    styles = document.styles
    styles["Normal"].font.name = "Microsoft YaHei"
    styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    styles["Normal"].font.size = Pt(10.5)
    styles["Normal"].paragraph_format.space_after = Pt(5)
    for style_name in ("Title", "Heading 1", "Heading 2"):
        styles[style_name].font.name = "Microsoft YaHei"
        styles[style_name]._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    styles["Title"].font.color.rgb = RGBColor(23, 50, 77)
    for style_name in ("Heading 1", "Heading 2"):
        styles[style_name].font.color.rgb = RGBColor(22, 124, 121)
    styles["Heading 1"].font.size = Pt(18)
    styles["Heading 2"].font.size = Pt(13)

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("ReliLab AI 成员2交付说明")
    set_run_font(run, size=25)
    run.font.bold = True

    subtitle = document.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("可靠性计算引擎、标准题回归与集成接口")
    set_run_font(run, size=13)
    run.font.color.rgb = RGBColor(79, 98, 112)

    metadata = document.add_paragraph()
    metadata.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = metadata.add_run("版本 0.1.1  ｜  Weibull 尺度参数统一为 θ / theta_h  ｜  2026-12-09")
    set_run_font(run, size=9)
    run.font.color.rgb = RGBColor(110, 123, 132)

    document.add_paragraph()
    callout = document.add_table(rows=1, cols=1)
    callout.style = "Table Grid"
    callout.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = callout.cell(0, 0)
    shade_cell(cell, "E7F3F1")
    cell.text = (
        "核心成果：完成 24 个公式对应的独立计算函数；60/60 道成员1标准题通过，"
        "其中盲测题 30/30；38 项单元测试通过。AI 只负责选择工具与解释，数值由本引擎计算。"
    )
    for run in cell.paragraphs[0].runs:
        set_run_font(run, size=10)
        run.font.bold = True
        run.font.color.rgb = RGBColor(22, 88, 86)

    document.add_heading("1. 成员2工作目标", level=1)
    document.add_paragraph(
        "按照成员1的公式库和数据契约，把可靠性知识实现为可重复、可测试、可被后端调用的 Python 计算引擎。"
        "本模块不依赖大语言模型生成数值，也不允许模型覆盖校验规则。"
    )
    add_table(
        document,
        ["工作项", "本交付结果"],
        [
            ["寿命分布", "指数、Weibull 的 R/F/h、MTTF、B10、目标寿命与参数反算"],
            ["统计拟合", "两参数 Weibull 右删失 MLE、指数 MLE、Kaplan–Meier"],
            ["系统结构", "串联、并联、混联树、k-out-of-n、高低级冗余、桥式 RBD"],
            ["诊断输出", "可靠性/失效概率/失效率曲线、Weibull 概率图、图表 JSON"],
            ["异常处理", "needs_info / invalid / unavailable 三类受控状态"],
            ["接口交接", "统一 analyze()、24 个固定函数、响应字段与示例 JSON"],
        ],
    )

    document.add_heading("2. 核心计算与验证", level=1)
    document.add_heading("2.1 给定参数计算", level=2)
    document.add_paragraph(
        "指数模型采用恒定失效率；Weibull 模型使用形状参数 β 与尺度参数 θ。"
        "系统计算默认组件相互独立、可靠度对应同一任务时间。"
    )
    add_code(
        document,
        "Weibull: R(t)=exp[-(t/θ)^β]\n"
        "MTTF=θΓ(1+1/β)\n"
        "B10: R(t)=0.90, t=θ[-ln(0.90)]^(1/β)\n"
        "Series: Rs=product(Ri)    Parallel: Rp=1-product(1-Ri)",
    )
    document.add_paragraph(
        "符号修订：全组的 Weibull 尺度/特征寿命统一记为 θ，引擎对外字段使用 theta_h。"
        "旧代码中的 eta_h 仍可作为输入别名，内部自动转换为 theta_h；新输出只发布 theta_h。"
    )
    document.add_paragraph(
        "基准示例：β=2、θ=1000 h、t=500 h 时，R=0.778800783，F=0.221199217，h=0.001 /h。"
    )

    curve_path = ROOT / "charts" / "weibull_reliability_failure.png"
    if curve_path.exists():
        document.add_picture(str(curve_path), width=Cm(15.2))
        document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        caption = document.add_paragraph("图1  Weibull 可靠度与累积失效概率曲线")
        caption.alignment = WD_ALIGN_PARAGRAPH.CENTER

    document.add_heading("2.2 右删失拟合", level=2)
    document.add_paragraph(
        "拟合按 event=1 使用失效密度、event=0 使用生存函数构造似然，再以数值优化求 β 与 θ。"
        "全删失或无失效事件时参数不可识别，引擎返回 unavailable，不输出伪参数。"
    )
    fit_path = ROOT / "charts" / "censored_weibull_fit.png"
    if fit_path.exists():
        document.add_picture(str(fit_path), width=Cm(15.2))
        document.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        caption = document.add_paragraph("图2  含右删失数据的 Kaplan–Meier 估计与 Weibull 拟合")
        caption.alignment = WD_ALIGN_PARAGRAPH.CENTER

    document.add_heading("3. 标准题回归结果", level=1)
    add_table(
        document,
        ["类别", "通过/总数", "重点覆盖"],
        [
            ["基础计算", "10/10", "R、F、h、MTTF、B10、特征寿命"],
            ["寿命拟合", "10/10", "完整/右删失 MLE、经验可靠度"],
            ["系统结构", "10/10", "串并联、混联、表决、冗余、桥式"],
            ["缺参或错误前提", "10/10", "缺模型、缺参数、越界、共因失效"],
            ["单位与语义干扰", "10/10", "day/hour、循环、百分比、B10 语义"],
            ["异常与越界", "10/10", "负值、零参数、全删失、小样本"],
        ],
    )
    document.add_paragraph(
        "回归脚本会逐题比较状态与数值容差，并输出 benchmark_report.json、CSV 与 Markdown 记录。"
        "当前结果是 60 题全部通过。"
    )

    document.add_heading("4. 给组员的接口", level=1)
    document.add_heading("4.1 统一响应", level=2)
    add_code(
        document,
        "{\n"
        '  "status": "ok | needs_info | invalid | unavailable",\n'
        '  "result": {},\n'
        '  "assumptions": [],\n'
        '  "warnings": [],\n'
        '  "checks": {},\n'
        '  "formula_ids": [],\n'
        '  "trace_id": "engine-...",\n'
        '  "engine_version": "0.1.1"\n'
        "}",
    )
    document.add_heading("4.2 成员3", level=2)
    document.add_paragraph(
        "后端可调用 engine.analyze(request) 或直接调用固定函数。AI 返回工具名和结构化参数，"
        "引擎负责校验和数值。遇到 needs_info / invalid / unavailable 时，AI 只能解释，不能补造结果。"
    )
    document.add_heading("4.3 成员4", level=2)
    document.add_paragraph(
        "曲线数组、横纵坐标及单位位于 chart_data.json；可直接映射为 ECharts。"
        "β<1 且 t=0 的失效率为未定义，前端以 null 展示，不写成 0。"
    )
    document.add_heading("4.4 成员5", level=2)
    document.add_paragraph(
        "运行 python run_benchmark.py 即可独立复核。报告记录预期状态、实际状态、数值结果、容差和失败原因；"
        "成员5可在此基础上冻结版本或补充真实验证。"
    )

    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_heading("5. 交付文件", level=1)
    add_table(
        document,
        ["文件/目录", "用途"],
        [
            ["engine/", "计算函数、统一入口、状态与异常处理"],
            ["tests/", "38 项 unittest，无需 pytest"],
            ["data/", "成员1公式表、题库、寿命数据及字典"],
            ["docs/engine_api.md", "24 个函数、输入输出和边界说明"],
            ["baseline_output.json", "8 个典型请求与完整响应"],
            ["chart_data.json", "网页可直接使用的曲线与概率图数据"],
            ["engine_manifest.json", "公式 ID 到实际 Python 函数的映射"],
            ["benchmark_report.*", "60 题完整回归记录"],
            ["charts/", "4 张独立诊断图"],
        ],
    )

    document.add_heading("6. 复现命令", level=1)
    add_code(
        document,
        "python -m pip install -r requirements.txt\n"
        "python -m unittest discover -s tests -v\n"
        "python run_benchmark.py\n"
        "python scripts/generate_baseline.py\n"
        "python scripts/generate_charts.py",
    )

    document.add_heading("7. 已知边界", level=1)
    for text in [
        "系统可靠性公式默认组件独立；共因或相关失效需额外模型。",
        "右删失 MLE 采用非信息删失假设；删失机制与寿命相关时不能直接使用。",
        "Weibull 是候选模型，AIC 或拟合较好都不能单独证明真实失效机制。",
        "桥式公式仅适用于成员1公式 F021 指定的编号拓扑。",
        "本工具用于课程分析，不构成工业安全认证或法定寿命结论。",
    ]:
        paragraph = document.add_paragraph(style="List Bullet")
        run = paragraph.add_run(text)
        set_run_font(run)

    document.add_heading("8. 3 分钟 Pre 建议", level=1)
    add_table(
        document,
        ["时间", "内容"],
        [
            ["0:00–0:35", "问题：AI 能解释，但不能保证算术正确，所以必须有独立引擎。"],
            ["0:35–1:25", "展示 β=2、θ=1000、t=500 的 Weibull 计算；展示 R、F、MTTF、B10。"],
            ["1:25–2:10", "展示右删失数据不删除 event=0，讨论拟合和概率图。"],
            ["2:10–2:40", "展示串联、并联、桥式与非法输入拦截。"],
            ["2:40–3:00", "给出 60/60 回归、38 项测试与适用边界。"],
        ],
    )

    closing = document.add_paragraph()
    closing.alignment = WD_ALIGN_PARAGRAPH.CENTER
    closing.paragraph_format.space_before = Pt(18)
    run = closing.add_run("结论：本模块已经具备可接入成员3、4、5的可运行计算引擎与独立验证证据。")
    set_run_font(run, size=11)
    run.font.bold = True
    run.font.color.rgb = RGBColor(22, 124, 121)

    document.save(OUTPUT)
    print(f"Generated {OUTPUT}")


if __name__ == "__main__":
    main()

