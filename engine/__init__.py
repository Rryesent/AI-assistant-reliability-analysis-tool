"""Public API for the ReliLab AI deterministic calculation engine."""

from .api import analyze
from .distributions import (
    b_life,
    basic_reliability,
    exponential_life_measures,
    exponential_model,
    failure_density,
    hazard_rate,
    mttf_from_reliability,
    reliability_from_hazard,
    weibull_life_at_reliability,
    weibull_model,
    weibull_moments,
    weibull_shape_diagnostic,
)
from .diagnostics import generate_curve_data, weibull_probability_plot
from .fitting import (
    empirical_reliability_complete,
    exponential_fit,
    kaplan_meier,
    weibull_censored_mle,
)
from .response import ENGINE_VERSION
from .systems import (
    failure_modes,
    redundancy_high_level,
    redundancy_low_level,
    system_bridge,
    system_cut_path_bounds,
    system_k_out_of_n,
    system_parallel,
    system_series,
)
from .units import convert_time_unit

__all__ = [
    "ENGINE_VERSION",
    "analyze",
    "b_life",
    "basic_reliability",
    "convert_time_unit",
    "empirical_reliability_complete",
    "exponential_fit",
    "exponential_life_measures",
    "exponential_model",
    "failure_density",
    "failure_modes",
    "generate_curve_data",
    "hazard_rate",
    "kaplan_meier",
    "mttf_from_reliability",
    "redundancy_high_level",
    "redundancy_low_level",
    "reliability_from_hazard",
    "system_bridge",
    "system_cut_path_bounds",
    "system_k_out_of_n",
    "system_parallel",
    "system_series",
    "weibull_censored_mle",
    "weibull_life_at_reliability",
    "weibull_model",
    "weibull_moments",
    "weibull_probability_plot",
    "weibull_shape_diagnostic",
]

