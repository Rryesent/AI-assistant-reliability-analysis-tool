# ReliLab AI 成员2交付：可靠性计算引擎

版本：`0.1.1`（Weibull 尺度参数统一为 `θ / theta_h`）
依据：成员1的 `formula_catalog.csv`、`life_data.csv`、`benchmark.csv` 和数据字典。

## 1. 本交付包含什么

- `engine/`：24 个公式对应的可执行 Python 函数和统一 `analyze()` 入口。
- `tests/`：38 项标准库单元测试，无需安装 `pytest`。
- `data/`：成员1提供的公式表、标准题、寿命数据和数据字典副本。
- `baseline_output.json`：成员3可直接对照的请求/响应样例。
- `chart_data.json`：成员4可直接使用的 Weibull 曲线和概率图数据。
- `engine_manifest.json`：公式 ID、实际函数名和模块位置映射。
- `benchmark_report.json/.csv/.md`：60 题完整回归记录。
- `docs/engine_api.md`：函数接口、状态码和交接说明。

当前验证结果：

- 60/60 道成员1标准题通过，其中包含 30 道盲测题。
- 38/38 项单元测试通过。
- 所有计算均保存全精度，概率统一以小数返回；百分比另有显式 `percent` 字段。

## 2. 环境与运行

要求 Python 3.10 以上，依赖 NumPy 与 SciPy：

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python run_benchmark.py
python scripts/generate_baseline.py
python scripts/generate_charts.py
python scripts/generate_docx.py
```

若课堂电脑已安装 NumPy/SciPy，可以不重新安装依赖。

## 3. 最小调用示例

```python
from engine import analyze

response = analyze(
    {
        "task": "weibull_reliability",
        "model": "weibull",
        "beta": 2,
        "theta_h": 1000,
        "t_h": 500,
    }
)

print(response["result"]["R"])
# 0.7788007830714049
```

含右删失数据拟合：

```python
response = analyze(
    {
        "task": "weibull_fit",
        "times_h": [80, 120, 160, 220, 300, 360, 450, 520],
        "events": [1, 0, 1, 1, 0, 1, 0, 0],
        "unit": "h",
    }
)
```

每次响应都遵循统一字段：

```json
{
  "status": "ok",
  "result": {},
  "assumptions": [],
  "warnings": [],
  "checks": {},
  "formula_ids": [],
  "trace_id": "engine-...",
  "engine_version": "0.1.1"
}
```

Weibull 对外字段统一使用 `theta_h`。旧接口中的 `eta_h` 仍可作为输入别名使用，
会被内部转换为 `theta_h`；引擎输出只发布 `theta_h`。

## 4. 给其他成员的接口

### 给成员3：AI 与后端

- 推荐只调用 `engine.analyze(request)` 或 `docs/engine_api.md` 中列出的固定函数。
- `task` 或 `model` 应由 AI 工具调用层显式提供。
- `event=0` 永远表示右删失，不能由后端默认改成 1。
- 引擎返回 `needs_info`、`invalid` 或 `unavailable` 时，AI 只能解释原因，不能补造数值。
- 后端负责认证、限流、日志持久化和最终 `trace_id`；引擎也支持传入追踪号。

### 给成员4：网页与图表

- 曲线数据位于 `chart_data.json` 或响应中的 `chart_data`。
- `series[*].y` 直接对应 ECharts 数据系列。
- `null` 失效率只可能出现在 `beta<1、t=0`，前端应显示“未定义”而不是 0。
- 概率图使用 Kaplan–Meier 生存率后再做 Weibull 线性化，不使用忽略删失的简单秩公式。

### 给成员5：实验与验收

- 运行 `python run_benchmark.py`，失败时进程返回非零退出码。
- `benchmark_report.csv` 可逐题抽查，包含实际状态、预期状态和失败原因。
- 所有拟合结果都记录样本量、失效数、右删失数、似然值和优化状态。

## 5. 已实现的计算范围

- 指数分布：`R、F、h、MTTF、中位寿命、B10、目标可靠度寿命`。
- Weibull：`R、F、h、MTTF、方差、标准差、众数、B10、反算寿命`。
- 拟合：含右删失两参数 Weibull MLE、指数 MLE、Kaplan–Meier、完整数据经验可靠度。
- 系统：串联、并联、混联树、k-out-of-n、低级/高级冗余、桥式 RBD、割集/路集界。
- 其他：独立失效模式合成、单位换算、概率图、曲线数据。

## 6. 明确限制

- 系统公式默认组件独立；存在共因失效时返回 `needs_info`。
- 删失似然默认非信息右删失；若删失机制与研究寿命相关，不能直接使用本结果。
- Weibull 拟合是候选模型，不由引擎自动宣称“唯一正确模型”。
- 桥式计算只适用于成员1公式 F021 指定的编号拓扑。
- 本工具用于课程分析和演示，不构成工业安全认证、法定寿命或强制检修结论。

