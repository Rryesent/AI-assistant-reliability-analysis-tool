"""Generate static diagnostic charts in addition to chart-ready JSON."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine.diagnostics import generate_curve_data, weibull_probability_plot  # noqa: E402
from engine.fitting import kaplan_meier, weibull_censored_mle  # noqa: E402


def main() -> None:
    output_dir = ROOT / "charts"
    output_dir.mkdir(exist_ok=True)

    curve = generate_curve_data(
        {
            "model": "weibull",
            "beta": 2,
            "theta_h": 1000,
            "t_max_h": 2000,
            "points": 401,
        }
    )["chart_data"]
    x = np.asarray(curve["x"])
    reliability = np.asarray(curve["series"][0]["y"])
    failure = np.asarray(curve["series"][1]["y"])
    hazard = np.asarray(curve["series"][2]["y"], dtype=float)

    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.plot(x, reliability, label="R(t)", linewidth=2)
    ax.plot(x, failure, label="F(t)", linewidth=2)
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Probability")
    ax.set_title("Weibull reliability and failure probability: beta=2, theta=1000 h")
    ax.set_ylim(0, 1.02)
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "weibull_reliability_failure.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.plot(x[1:], hazard[1:], linewidth=2, color="#b44a2b")
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Hazard rate (1/h)")
    ax.set_title("Weibull hazard rate: beta=2, theta=1000 h")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(output_dir / "weibull_hazard.png", dpi=180)
    plt.close(fig)

    times = [80, 120, 160, 220, 300, 360, 450, 520]
    events = [1, 0, 1, 1, 0, 1, 0, 0]
    plot = weibull_probability_plot({"times_h": times, "events": events})["chart_data"]
    fig, ax = plt.subplots(figsize=(7, 5))
    points = plot["series"][0]
    line = plot["series"][1]
    ax.scatter(plot["x"], points["y"], label="Kaplan-Meier points", color="#1d6670")
    ax.plot(line["x"], line["y"], label="Linear reference", color="#b44a2b", linewidth=2)
    ax.set_xlabel("ln(time in h)")
    ax.set_ylabel("ln(-ln R(t))")
    ax.set_title("Right-censored Weibull probability plot")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "censored_weibull_probability_plot.png", dpi=180)
    plt.close(fig)

    fit_response = weibull_censored_mle({"times_h": times, "events": events})
    fit = fit_response["result"]
    km = kaplan_meier({"times_h": times, "events": events})["result"]
    beta = fit["beta"]
    theta = fit["theta_h"]
    fit_times = np.linspace(0, max(times) * 1.1, 400)
    fitted_r = np.exp(-((fit_times / theta) ** beta))

    fig, ax = plt.subplots(figsize=(8, 4.8))
    ax.step(
        km["times_h"],
        km["R_hat"],
        where="post",
        label="Kaplan-Meier estimate",
        linewidth=2,
    )
    ax.plot(fit_times, fitted_r, label=f"Weibull fit: beta={beta:.4f}, theta={theta:.2f} h", linewidth=2)
    ax.set_xlabel("Time (h)")
    ax.set_ylabel("Reliability")
    ax.set_ylim(0, 1.02)
    ax.set_title("Right-censored life data: empirical and fitted reliability")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "censored_weibull_fit.png", dpi=180)
    plt.close(fig)

    print(f"Generated charts in {output_dir}")


if __name__ == "__main__":
    main()

