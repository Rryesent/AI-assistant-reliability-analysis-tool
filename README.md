# ReliLab AI · Member 3 Backend

ReliLab AI 是可靠性工程课程的 AI 辅助分析系统。本目录包含 FastAPI、Agent、Reliability Gate、Member 2 v0.1.1 计算引擎和审计日志。

```
自然语言 → 白名单工具 → Reliability Gate → Member 2 引擎 → 结果校验 → 解释和审计
结构化请求 ───────────→ Reliability Gate → Member 2 引擎 → 结果校验和审计
```

## 在 PyCharm 中运行

1. 在 PyCharm 中打开本目录作为项目根目录。
2. 进入 **Settings → Project → Python Interpreter → Add Interpreter → Add Local Interpreter → Virtualenv**。选 Python 3.11 为 Base Interpreter，位置填写项目内的 `.venv`。已有虚拟环境时选择其中的 `.venv\Scripts\python.exe`。本次开发用 Python 3.13.7 的项目虚拟环境验证。
3. 在 PyCharm Terminal 确认 `python -c "import sys; print(sys.executable)"` 指向项目内的 `.venv`，再执行：

   ```powershell
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

   已有 `.env` 时直接编辑现有文件。手动安装可用 `python -m pip install fastapi "uvicorn[standard]" pydantic pydantic-settings python-dotenv openai pytest httpx numpy scipy`，协作时建议用锁定了直接依赖版本的 `requirements.txt`。

4. 用 Terminal 启动，或在 PyCharm Run Configuration 启动同一个入口。

   ```powershell
   python -m uvicorn backend.app:app --reload
   ```

   在 **Run → Edit Configurations → + → Python** 选择 **Module name**，填 `uvicorn`。Parameters 填 `backend.app:app --reload`，Working directory 设为项目根目录，Interpreter 选项目 `.venv`。用 Debug 单步时移除 `--reload`，使断点落在当前进程；可在 `app.py` 的路由、`agent.py` 的 `run_chat`、`tools.py` 的 `calculate`、`validator.py` 的校验函数和 `engine_adapter.py` 的引擎加载或 `compute` 处设断点。

5. 打开 [Swagger](http://127.0.0.1:8000/docs) 后，从页面右上角切换 English 或简体中文。也可以直接打开[中文版](http://127.0.0.1:8000/docs?lang=zh)。接口路径和 JSON 字段名在两种语言中通用。[健康检查](http://127.0.0.1:8000/health) 表示 HTTP 服务可用，模型和引擎是否可用由分析响应体现。

## 分析接口

| 路径 | 用途 |
| --- | --- |
| `GET /health` | 返回 `{"status":"ok"}` |
| `GET /docs` | Swagger |
| `POST /api/v1/analyze` | 结构化输入，直接进入 Reliability Gate |
| `POST /api/v1/agent/chat` | 从自然语言提取参数并请求同一个计算流程 |

标准响应含 `status`、`result`、`assumptions`、`warnings`、`checks`、`chart_data`、`trace_id`，并可包含 `task`、`question`、`explanation`、`failure_reason`。业务响应的 HTTP 状态为 200。JSON 解析或请求外层格式错误返回 HTTP 422，未处理的服务异常返回 HTTP 500，沿用相同响应结构。

| 状态 | 含义 |
| --- | --- |
| `ok` | 结果通过 Gate。检查 `result.simulated` 判断是否为模拟数据 |
| `needs_info` | `question` 提示需补充的参数或假设 |
| `invalid` | 请求或参数不满足条件，`checks` 给出原因 |
| `unavailable` | 模型、引擎、结果校验或审计不可用，详见 `failure_reason` |

| `task` | `params` |
| --- | --- |
| `weibull_reliability` | `t`、`unit`、`beta > 0`、`eta > 0`，可传 `eta_unit` |
| `exponential_reliability` | `t`、`unit`、`failure_rate >= 0`，可传 `rate_unit` 及 `constant_failure_rate`。选用该模型即采用恒定失效率 |
| `series_system_reliability` | `t`、`unit`、`components`、`independent: true` |
| `parallel_system_reliability` | `t`、`unit`、`components`、`independent: true` |

`t` 为非负的有限任务时间，支持秒、分钟、小时、天（`s`、`min`、`h`、`d`）。在结构化接口中，`unit` 在省略 `eta_unit` 时也约定为 `eta` 的单位，在省略 `rate_unit` 时也约定为失效率分母的时间单位。不同单位可显式提交，Gate 换算到 `unit`。在文本请求中请写明各参数的数值与时间单位。

`components` 接受可靠度数字数组，或含 `reliability`、`t`、`unit` 的组件对象数组。数字项需用 `same_mission_time: true` 确认它们对应顶层任务时间。对象项的任务时间在单位换算后逐项核对。独立性由用户明确确认。

`case_id` 可选，同一案例的多次请求可以复用。每次请求分配独立 `trace_id`。当前可直接传参数，`dataset_id` 可传 `null`。传入非空 ID 会在参数通过后返回 `dataset_lookup_unavailable`。

### 使用真实引擎的 Weibull 样例

复制 `.env.example` 后，真实引擎的默认配置如下。已有 `.env` 时更新对应两行并重启。结构化计算无需模型 Key。

```dotenv
RELILAB_MODE=production
RELILAB_ENGINE_FACTORY=backend.member2_adapter:create_engine
```

在 Swagger 调用 `POST /api/v1/analyze`：

```json
{
  "task": "weibull_reliability",
  "params": {"beta": 2, "eta": 1000, "t": 500, "unit": "h"},
  "dataset_id": null
}
```

响应中的可靠度约为 `0.778800783`，失效概率约为 `0.221199217`，并标明 `engine_version: "0.1.1"` 和 `simulated: false`。可把 `t` 改为 `1000`，可靠度会变为约 `0.367879441`。

若需复现固定的模拟夹具，将 `RELILAB_MODE` 改为 `demo`，清空 `RELILAB_ENGINE_FACTORY` 后重启。模拟夹具仅提供上述标准参数的固定输出，响应标记为 `simulated: true`。

### DeepSeek 与多轮追问

`.env` 的默认地址是 `https://api.deepseek.com`，模型为 `deepseek-flash`。在本地填 `RELILAB_LLM_API_KEY` 后重启。改用其他 OpenAI 兼容服务时，配置 `RELILAB_LLM_BASE_URL`、`RELILAB_LLM_MODEL` 和对应 Key。选用支持 Chat Completions Function Calling 的模型。

向 `POST /api/v1/agent/chat` 发送：

```json
{
  "message": "Calculate the reliability of a component after 500 hours, assuming a Weibull distribution with beta=2 and eta=1000 hours."
}
```

然后试一次缺参。请求 `{"message":"Calculate Weibull reliability after 500 hours with beta=2."}`。收到 `needs_info` 后，把上一条用户消息放在 `history`，在 `message` 填 `"eta=1000 hours"`。每次请求独立，按时间顺序提交此前用户消息即可。

模型通过原生工具选择任务并提取数值。后端检查提取的数字与单位是否出现在输入中，串并联确认需提供原文片段。数字请用阿拉伯数字、科学计数法或带百分号的数字表达。模型读取通过验证的结果并选择解释重点，后端从可信字段渲染数值。模型解释阶段失败时保留已验证结果，附带后端摘要和告警。

## Member 2 引擎接入

`engine/` 是成员二交付包内的原始 Python 模块。`backend/member2_adapter.py` 将现有后端请求转换成引擎的输入。Weibull 的 `eta` 对应引擎的 `theta_h`，任务时间与尺度参数换算为小时，指数失效率换算为每小时，图表时间再按请求单位返回。串并联计算使用引擎的结构化入口。

| 传给 `compute` 的归一化字段 | 说明 |
| --- | --- |
| 所有任务的 `t`、`unit` | 统一任务时间及单位 |
| Weibull 的 `beta`、`eta` | `eta` 已统一到 `unit` |
| 指数任务的 `failure_rate` | 已转换为每 `unit` 的失效率 |
| 系统任务的 `components` | 浮点可靠度序列，任务时间与独立性已检查 |

从 `backend.engine_adapter` 导入 `EngineResult`。返回 `EngineResult(reliability, failure_probability, curve)`，所有数值转为 Python `float`。指数和 Weibull 的 `curve` 用 `((t0, r0), (t1, r1), ...)` 表示，必须从 `(0, 1)` 起，按时间严格递增、可靠度非增，并包含任务时间对应的点。串并联时间点的结果可省略曲线。项目采用概率互补容差 `1e-8`、相对任务时间容差 `1e-9`。未知任务能力可抛出 `EngineUnavailable`。引擎缺失、加载失败或返回不合格结果时，API 用 `unavailable` 反馈。

## 验证和日志

```powershell
python -m pytest -q
```

也可以在 PyCharm 建立 **Python tests → pytest** 配置，Target 指向 `tests`，Working directory 为项目根目录。测试使用已知基准、测试引擎和 HTTPX 模型传输模拟。Weibull 基准容差为绝对误差 `1e-9`。

审计记录默认以 JSON Lines 格式写到 `logs/audit.log`，包括时间、案例、模型和引擎版本、输入参数、输出、状态、耗时、检查及失败原因。可以用 `trace_id` 查找对应条目。配置的 API Key 和敏感字段从日志移除。真实 Key 存在本机忽略的 `.env` 中。

| 模块 | 关键职责 |
| --- | --- |
| `app.py`、`schemas.py` | HTTP 端点、响应协议、JSON 异常 |
| `agent.py`、`llm_client.py` | 参数提取、追问和解释选择、模型超时与重试 |
| `tools.py`、`validator.py` | 白名单调度、单位归一化和结果 Gate |
| `engine_adapter.py`、`member2_adapter.py` | 引擎协议、生产加载、成员二对接及开发基准夹具 |
| `engine/` | 成员二原始计算实现 v0.1.1 |
| `config.py`、`audit.py` | 环境变量与审计凭证 |

自然语言分析需要本机 Key 和到模型服务的网络连接。结构化分析可以独立使用成员二引擎。
