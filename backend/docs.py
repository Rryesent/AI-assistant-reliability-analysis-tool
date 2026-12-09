from copy import deepcopy
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse


router = APIRouter(include_in_schema=False)

OPERATIONS = {
    "/health": ("get", "服务健康检查", "检查后端是否可以响应请求。"),
    "/api/v1/analyze": (
        "post",
        "可靠性计算",
        "输入已知参数，直接使用计算引擎。支持指数分布、Weibull 分布、串联系统和并联系统。"
        "点击「执行」后，在「服务器响应」中查看 status 和 result。",
    ),
    "/api/v1/agent/chat": (
        "post",
        "AI 对话分析",
        "用自然语言描述问题。点击「执行」后，在「服务器响应」中查看 explanation。"
        "如果 status 为 needs_info，请查看 question 里的追问。",
    ),
}
SCHEMA_TITLES = {
    "AnalyzeRequest": "计算请求",
    "ChatRequest": "对话请求",
    "AnalysisResponse": "分析响应",
    "ChartData": "曲线数据",
    "EmptyChart": "无曲线数据",
    "PublishedResult": "计算结果",
    "Check": "校验明细",
    "Status": "分析状态",
    "Task": "任务类型",
}
SCHEMA_FIELDS = {
    "AnalyzeRequest": {
        "task": "计算任务类型，例如 weibull_reliability。",
        "params": "计算参数。例如 Weibull 分布需要 beta、eta、t 和 unit。",
        "dataset_id": "数据集标识。直接提交参数时填 null 或省略。",
        "case_id": "可选的案例标识，用于审计。",
    },
    "ChatRequest": {
        "message": "要分析的自然语言问题。",
        "history": "此前的用户消息，按时间顺序传入。",
        "case_id": "可选的案例标识，用于审计。",
    },
    "AnalysisResponse": {
        "status": "分析状态。ok 为完成，needs_info 为缺少信息，invalid 为输入无效，unavailable 为暂不可用。",
        "result": "经过校验的数值结果。",
        "assumptions": "本次计算用到的假设。",
        "warnings": "本次请求的提示信息。",
        "checks": "参数与计算结果的校验明细。",
        "chart_data": "用于绘图的时间和可靠度序列。",
        "trace_id": "本次请求的审计追踪编号。",
        "task": "识别出的计算任务类型。",
        "question": "缺少必要信息时需要回答的问题。",
        "explanation": "分析成功时，后端根据已校验的结果生成的自然语言说明。",
        "failure_reason": "分析失败或无法继续的原因代码。",
    },
    "PublishedResult": {
        "reliability": "任务时间内保持正常工作的概率。",
        "failure_probability": "任务时间内发生失效的概率。",
        "t": "任务时间。",
        "unit": "任务时间的单位。",
        "simulated": "结果是否来自模拟数据。",
        "engine_version": "计算引擎版本。",
    },
    "ChartData": {"unit": "横轴时间单位。", "t": "时间点序列。", "reliability": "与时间点对应的可靠度序列。"},
    "Check": {"code": "校验规则代码。", "status": "校验结论。", "message": "校验说明。", "fields": "涉及的字段。"},
}

LANGUAGE_STYLE = """
<style>
  .docs-language {
    display: flex; justify-content: flex-end; gap: .25rem;
    max-width: 1460px; margin: .75rem auto 0; padding: 0 20px;
    box-sizing: border-box; font: 500 .875rem system-ui, sans-serif;
  }
  .docs-language a {
    color: #34425a; padding: .375rem .75rem;
    border-radius: .375rem; text-decoration: none;
  }
  .docs-language a:hover { background: #f0f4f9; }
  .docs-language a[aria-current="page"] { background: #e6efff; color: #143c83; }
</style>
"""


@router.get("/docs", response_class=HTMLResponse, name="swagger_ui_html")
def swagger_docs(request: Request, lang: str = "en") -> HTMLResponse:
    chinese = lang == "zh"
    root = quote(request.scope.get("root_path", "").rstrip("/"), safe="/")
    schema_url = "/openapi-zh.json" if chinese else request.app.openapi_url
    page = get_swagger_ui_html(
        openapi_url=root + schema_url,
        title=f"{request.app.title} · 接口文档" if chinese else f"{request.app.title} · API Docs",
        swagger_ui_parameters=request.app.swagger_ui_parameters,
    )
    current = ' aria-current="page"'
    nav_label = "文档语言" if chinese else "Documentation language"
    language = "zh-CN" if chinese else "en"
    toolbar = (
        f'<nav class="docs-language" aria-label="{nav_label}">'
        f'<a href="?lang=en" lang="en"{"" if chinese else current}>English</a>'
        f'<a href="?lang=zh" lang="zh-CN"{current if chinese else ""}>简体中文</a>'
        '</nav>'
    )
    html = page.body.decode("utf-8").replace("<html>", f'<html lang="{language}">', 1)
    html = html.replace("</head>", LANGUAGE_STYLE + "</head>", 1)
    html = html.replace("<body>", "<body>" + toolbar, 1)
    if chinese:
        html = html.replace("</body>", f'<script src="{root}/docs/zh.js"></script></body>', 1)
    return HTMLResponse(html)


@router.get("/docs/zh.js", response_class=FileResponse)
def chinese_swagger_labels() -> FileResponse:
    return FileResponse(Path(__file__).with_name("swagger_zh.js"), media_type="text/javascript")


@router.get("/openapi-zh.json")
def chinese_openapi(request: Request) -> dict:
    schema = deepcopy(request.app.openapi())
    root = request.scope.get("root_path", "").rstrip("/")
    if root and request.app.root_path_in_servers:
        servers = schema.setdefault("servers", [])
        if not any(server["url"] == root for server in servers):
            servers.insert(0, {"url": root})

    for path, (method, summary, description) in OPERATIONS.items():
        operation = schema["paths"][path][method]
        operation.update(summary=summary, description=description, tags=["接口"])
        operation["responses"]["200"]["description"] = (
            "请求已处理。请检查响应内容中的 status。" if method == "post" else "请求已处理"
        )
        if "422" in operation["responses"]:
            operation["responses"]["422"]["description"] = "请求格式不符合接口约定"
        if "requestBody" in operation:
            body = operation["requestBody"]
            body["description"] = "可直接执行下方示例，也可以修改后再执行。"
            example = body["content"]["application/json"]["examples"]["weibull"]
            if path == "/api/v1/agent/chat":
                example["summary"] = "用中文提问"
                example["value"]["message"] = "计算 Weibull 分布下运行 500 小时的可靠度，beta=2，eta=1000 小时。"
            else:
                example["summary"] = "计算 500 小时时的 Weibull 可靠度"

    models = schema["components"]["schemas"]
    for model, title in SCHEMA_TITLES.items():
        models[model]["title"] = title
    for model, fields in SCHEMA_FIELDS.items():
        for name, description in fields.items():
            models[model]["properties"][name]["description"] = description
    return schema
