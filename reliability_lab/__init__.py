"""reliability-lab: system reliability analysis in pure Python."""

from .core import (
    availability,
    b_life,
    collect_components,
    component_cdf,
    component_hazard,
    component_mttf,
    component_reliability,
    importance_measures,
    kofn_reliability,
    parallel_reliability,
    redundancy_greedy,
    series_reliability,
    system_availability,
    system_mttf,
    system_reliability,
    weibull_regime,
)

__version__ = "0.1.0"

__all__ = [
    "availability",
    "b_life",
    "collect_components",
    "component_cdf",
    "component_hazard",
    "component_mttf",
    "component_reliability",
    "importance_measures",
    "kofn_reliability",
    "parallel_reliability",
    "redundancy_greedy",
    "series_reliability",
    "system_availability",
    "system_mttf",
    "system_reliability",
    "weibull_regime",
    "__version__",
]
