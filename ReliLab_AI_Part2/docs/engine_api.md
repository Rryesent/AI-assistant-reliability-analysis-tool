# ReliLab AI 计算引擎接口说明

版本：`0.1.1`  
入口模块：`engine`

## 1. 统一响应

所有结构化函数返回：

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

`status` 只允许：

| 状态 | 含义 |
|---|---|
| `ok` | 校验通过且计算成功 |
| `needs_info` | 缺少模型、参数、事件字段或独立性说明 |
| `invalid` | 类型、单位、范围或事件编码违反约定 |
| `unavailable` | 全删失、无可观测事件、优化失败等无法识别 |

错误结果至少包含 `reason`，适用时包含 `field`、`invalid_value` 或 `required`。

## 2. 推荐入口

```python
from engine import analyze

response = analyze({
    "task": "weibull_reliability",
    "model": "weibull",
    "beta": 2,
    "theta_h": 1000,
    "t_h": 500
})
```

`analyze()` 适合成员3的工具编排和标准题回归。生产环境推荐显式传入 `task` 或 `model`，不要依赖字段猜测。`case_id` 仅用于回归中消除“题目文字选模型、JSON 未带模型”的歧义。

Weibull 对外尺度参数字段统一为 `theta_h`。为兼容成员3、4在符号订正前提交的代码，
`analyze()` 仍接受旧字段 `eta_h` 或 `eta`，并递归转换部件列表中的旧字段；
新代码和输出不得继续使用旧字段。

## 3. 24 个公式函数

所有函数都接受一个 `params` 字典。除特别注明外，时间单位均为小时。

| 公式 | 函数 | 主要输入 | 主要结果 |
|---|---|---|---|
| F001 | `basic_reliability(params)` | `R` 或 `F` | `R、F、R_percent` |
| F002 | `failure_density(params)` | `model、参数、t_h` | `density_per_h` |
| F003 | `hazard_rate(params)` | `model、参数、t_h` | `h_per_h` |
| F004 | `reliability_from_hazard(h(t), t)` | 已验证危险函数、时间 | `R` |
| F005 | `mttf_from_reliability(R(t))` | 已验证可靠度函数 | `MTTF` |
| F006 | `b_life(distribution, params, target_failure_prob)` | 分布参数、目标失效概率 | `B_life、t_h` |
| F007 | `exponential_model(params)` | `lambda_per_h、t_h` | 指数模型指标 |
| F008 | `exponential_life_measures(params)` | `lambda_per_h` | `MTTF、中位寿命、B10` |
| F009 | `weibull_model(params)` | `beta、theta_h、t_h` | Weibull 模型指标 |
| F010 | `weibull_moments(params)` | `beta、theta_h` | `MTTF、方差、标准差、众数` |
| F011 | `weibull_life_at_reliability(params)` | `beta、theta_h、target_R` | 目标寿命 `t_h` |
| F012 | `weibull_shape_diagnostic(params)` | `beta` | `DFR/CFR/IFR` |
| F013 | `weibull_censored_mle(params)` | `times_h、events` | `beta、theta_h、对数似然` |
| F014 | `empirical_reliability_complete(params)` | 完整 `times_h、events` | `R_hat` |
| F015 | `kaplan_meier(params)` | 含删失 `times_h、events` | `R_hat` 阶梯曲线 |
| F016 | `system_series(params)` | `R` 列表或组件参数 | `R_system` |
| F017 | `system_parallel(params)` | `R` 列表或组件参数 | `R_system` |
| F018 | `system_k_out_of_n(params)` | `R、k、n` | `R_system` |
| F019 | `redundancy_low_level(params)` | `components、m` | `R_low` |
| F020 | `redundancy_high_level(params)` | `components、m` | `R_high` |
| F021 | `system_bridge(params)` | `R1...R5` | `R_system` |
| F022 | `system_cut_path_bounds(params)` | `R、cuts、paths` | 上下界 |
| F023 | `failure_modes(params)` | `R` 列表 | 合成可靠度 |
| F024 | `convert_time_unit(params)` | `value、from_unit、to_unit` | 换算值 |

## 4. 常用 JSON 请求

### 4.1 Weibull 给定参数

```json
{
  "task": "weibull_reliability",
  "model": "weibull",
  "params": {
    "beta": 2,
    "theta_h": 1000,
    "t_h": 500
  },
  "unit": "h"
}
```

后端应把 `params` 展开后传给 `analyze()`，或直接传入平铺字典。

### 4.2 含右删失 Weibull MLE

```json
{
  "task": "weibull_fit",
  "times_h": [80, 120, 160, 220, 300, 360, 450, 520],
  "events": [1, 0, 1, 1, 0, 1, 0, 0],
  "unit": "h"
}
```

`1` 表示目标失效，`0` 表示到观测结束仍未发生目标失效。`event=0` 的时间必须保留。

### 4.3 串联系统

```json
{
  "task": "series_reliability",
  "structure": "series",
  "R": [0.99, 0.98, 0.97]
}
```

### 4.4 混联系统树

```json
{
  "structure": {
    "type": "series",
    "children": [
      "A",
      {"type": "parallel", "children": ["B", "C"]},
      "D"
    ]
  },
  "R": {"A": 0.99, "B": 0.9, "C": 0.9, "D": 0.98}
}
```

## 5. 图表数据

`generate_curve_data(params)` 返回：

```json
{
  "chart_data": {
    "x": [0, 20, 40],
    "x_label": "Time (h)",
    "series": [
      {"name": "Reliability R(t)", "y": [1, 0.99, 0.98], "y_label": "Probability"},
      {"name": "Failure probability F(t)", "y": [0, 0.01, 0.02], "y_label": "Probability"},
      {"name": "Hazard h(t)", "y": [0.001, 0.001, 0.001], "y_label": "1/h"}
    ]
  }
}
```

`weibull_probability_plot(params)` 先计算 Kaplan–Meier，再使用：

\[
x=\ln t,\quad y=\ln[-\ln R(t)]
\]

前端不得用忽略删失的 `(n+1-i)/(n+1)` 直接制作含删失概率图。

## 6. 错误与边界

- 概率必须位于 `[0,1]`。
- 指数失效率、Weibull `beta`、`theta` 必须大于 0。
- 连续 Weibull 寿命观测必须大于 0。
- 全部样本为 `event=0` 时，两参数 Weibull 不可识别。
- `beta=1` 时 Weibull 退化为指数，`lambda=1/theta`。
- 桥式公式只能使用已编号的 F021 拓扑。
- k-out-of-n 的等可靠度二项公式不能直接用于不同可靠度组件；如输入逐组件可靠度，引擎使用精确枚举。
- 共因失效、相关失效或切换器未建模时，普通串并联结果不能发布为完整系统结论。

## 7. 版本与变更

当前版本 `0.1.1`。本版将 Weibull 尺度参数统一为 `θ / theta_h`，保留旧字段输入兼容。
字段名、状态码、公式 ID 或返回单位再次发生变化时，必须升级版本并通知成员3、4、5。

