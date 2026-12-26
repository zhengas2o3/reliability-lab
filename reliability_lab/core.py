"""Core reliability mathematics for reliability-lab.

Everything here is pure standard library.  A *component* is described by a
plain dict, e.g.::

    {"name": "pump", "model": "exponential", "lambda": 0.001}
    {"name": "bearing", "model": "weibull", "beta": 2.0, "eta": 5000}
    {"name": "sensor", "model": "lognormal", "mu": 8.0, "sigma": 0.5}
    {"name": "valve", "model": "constant", "p": 0.98}

A *system* is a nested dict tree whose internal nodes are ``series``,
``parallel`` or ``kofn`` (k-out-of-n) blocks and whose leaves are
components::

    {"type": "series", "children": [
        {"name": "psu", "model": "exponential", "lambda": 0.0002},
        {"type": "parallel", "children": [
            {"name": "pump_a", "model": "weibull", "beta": 1.5, "eta": 8000},
            {"name": "pump_b", "model": "weibull", "beta": 1.5, "eta": 8000},
        ]},
    ]}

Components are assumed statistically independent throughout.
"""

from __future__ import annotations

import math
from statistics import NormalDist

_NORM = NormalDist()
_MODELS = ("exponential", "weibull", "lognormal", "normal", "constant")


# --------------------------------------------------------------------------
# validation helpers
# --------------------------------------------------------------------------

def _require(spec, key):
    if key not in spec:
        raise ValueError(f"component {spec.get('name', '?')!r} is missing {key!r}")
    return spec[key]


def _positive(value, what):
    if not (isinstance(value, (int, float)) and math.isfinite(value) and value > 0):
        raise ValueError(f"{what} must be a positive finite number, got {value!r}")
    return float(value)


def _check_time(t):
    if not (isinstance(t, (int, float)) and math.isfinite(t) and t >= 0):
        raise ValueError(f"time must be a non-negative finite number, got {t!r}")
    return float(t)


def _check_probability(p, what="probability"):
    if not (isinstance(p, (int, float)) and 0.0 <= p <= 1.0):
        raise ValueError(f"{what} must lie in [0, 1], got {p!r}")
    return float(p)


def _lambda_of(spec):
    if "lambda" in spec:
        return _positive(spec["lambda"], "lambda")
    if "mtbf" in spec:
        return 1.0 / _positive(spec["mtbf"], "mtbf")
    raise ValueError(
        f"exponential component {spec.get('name', '?')!r} needs 'lambda' or 'mtbf'"
    )


# --------------------------------------------------------------------------
# single components
# --------------------------------------------------------------------------

def component_reliability(spec, t):
    """R(t) = P(component survives past time t)."""
    t = _check_time(t)
    model = spec.get("model")
    if model == "exponential":
        return math.exp(-_lambda_of(spec) * t)
    if model == "weibull":
        beta = _positive(_require(spec, "beta"), "beta")
        eta = _positive(_require(spec, "eta"), "eta")
        return math.exp(-((t / eta) ** beta))
    if model == "lognormal":
        mu = float(_require(spec, "mu"))
        sigma = _positive(_require(spec, "sigma"), "sigma")
        if t == 0:
            return 1.0
        return 1.0 - _NORM.cdf((math.log(t) - mu) / sigma)
    if model == "normal":
        mu = float(_require(spec, "mu"))
        sigma = _positive(_require(spec, "sigma"), "sigma")
        return 1.0 - _NORM.cdf((t - mu) / sigma)
    if model == "constant":
        p = spec.get("p", spec.get("reliability"))
        if p is None:
            raise ValueError(
                f"constant component {spec.get('name', '?')!r} needs 'p'"
            )
        return _check_probability(p, "p")
    raise ValueError(f"unknown model {model!r}; expected one of {_MODELS}")


def component_cdf(spec, t):
    """F(t) = 1 - R(t), the probability of having failed by time t."""
    return 1.0 - component_reliability(spec, t)


def component_hazard(spec, t):
    """Instantaneous failure rate h(t) = f(t) / R(t)."""
    t = _check_time(t)
    model = spec.get("model")
    if model == "exponential":
        return _lambda_of(spec)
    if model == "weibull":
        beta = _positive(_require(spec, "beta"), "beta")
        eta = _positive(_require(spec, "eta"), "eta")
        if t == 0:
            if beta < 1:
                return math.inf
            return 0.0 if beta > 1 else 1.0 / eta
        return (beta / eta) * (t / eta) ** (beta - 1.0)
    if model in ("lognormal", "normal"):
        r = component_reliability(spec, t)
        if r <= 0:
            return math.inf
        mu = float(_require(spec, "mu"))
        sigma = _positive(_require(spec, "sigma"), "sigma")
        if model == "lognormal":
            if t == 0:
                return 0.0
            z = (math.log(t) - mu) / sigma
            pdf = math.exp(-0.5 * z * z) / (t * sigma * math.sqrt(2.0 * math.pi))
        else:
            z = (t - mu) / sigma
            pdf = math.exp(-0.5 * z * z) / (sigma * math.sqrt(2.0 * math.pi))
        return pdf / r
    if model == "constant":
        raise ValueError("a constant-reliability component has no hazard rate")
    raise ValueError(f"unknown model {model!r}; expected one of {_MODELS}")


def component_mttf(spec):
    """Mean time to failure.  ``math.inf`` for a constant component."""
    model = spec.get("model")
    if model == "exponential":
        return 1.0 / _lambda_of(spec)
    if model == "weibull":
        beta = _positive(_require(spec, "beta"), "beta")
        eta = _positive(_require(spec, "eta"), "eta")
        return eta * math.gamma(1.0 + 1.0 / beta)
    if model == "lognormal":
        mu = float(_require(spec, "mu"))
        sigma = _positive(_require(spec, "sigma"), "sigma")
        return math.exp(mu + 0.5 * sigma * sigma)
    if model == "normal":
        # Ignores the (usually negligible) probability mass below t = 0.
        return float(_require(spec, "mu"))
    if model == "constant":
        return math.inf
    raise ValueError(f"unknown model {model!r}; expected one of {_MODELS}")


def b_life(spec, p=0.10):
    """B_p life: the time by which a fraction ``p`` of units have failed.

    B10 (the default) is the usual headline figure.
    """
    if not (0.0 < p < 1.0):
        raise ValueError(f"p must lie in (0, 1), got {p!r}")
    model = spec.get("model")
    if model == "exponential":
        return -math.log(1.0 - p) / _lambda_of(spec)
    if model == "weibull":
        beta = _positive(_require(spec, "beta"), "beta")
        eta = _positive(_require(spec, "eta"), "eta")
        return eta * (-math.log(1.0 - p)) ** (1.0 / beta)
    if model == "lognormal":
        mu = float(_require(spec, "mu"))
        sigma = _positive(_require(spec, "sigma"), "sigma")
        return math.exp(mu + sigma * _NORM.inv_cdf(p))
    if model == "normal":
        mu = float(_require(spec, "mu"))
        sigma = _positive(_require(spec, "sigma"), "sigma")
        return mu + sigma * _NORM.inv_cdf(p)
    if model == "constant":
        raise ValueError("a constant-reliability component has no B-life")
    raise ValueError(f"unknown model {model!r}; expected one of {_MODELS}")


def weibull_regime(beta):
    """Name the bathtub-curve regime implied by a Weibull shape parameter."""
    beta = _positive(beta, "beta")
    if beta < 1.0:
        return "infant mortality (decreasing hazard)"
    if beta == 1.0:
        return "random failures (constant hazard)"
    return "wear-out (increasing hazard)"


# --------------------------------------------------------------------------
# system structure
# --------------------------------------------------------------------------

def _is_component(node):
    return isinstance(node, dict) and "model" in node


def collect_components(node):
    """All leaf component specs in a system tree, in traversal order."""
    if _is_component(node):
        return [node]
    if not isinstance(node, dict) or "children" not in node:
        raise ValueError(f"invalid system node: {node!r}")
    out = []
    for child in node["children"]:
        out.extend(collect_components(child))
    return out


def _combine(kind, probs, node):
    if kind == "series":
        result = 1.0
        for p in probs:
            result *= p
        return result
    if kind == "parallel":
        result = 1.0
        for p in probs:
            result *= 1.0 - p
        return 1.0 - result
    if kind == "kofn":
        k = node.get("k")
        if not isinstance(k, int) or not (1 <= k <= len(probs)):
            raise ValueError(
                f"kofn node needs integer k in [1, {len(probs)}], got {k!r}"
            )
        # DP over children: dist[j] = P(exactly j children work).
        dist = [1.0]
        for p in probs:
            nxt = [0.0] * (len(dist) + 1)
            for j, mass in enumerate(dist):
                nxt[j] += mass * (1.0 - p)
                nxt[j + 1] += mass * p
            dist = nxt
        return sum(dist[k:])
    raise ValueError(f"unknown node type {kind!r}; expected series/parallel/kofn")


def _evaluate(node, leaf_value):
    """Evaluate a system tree given a function mapping leaf -> probability."""
    if _is_component(node):
        return leaf_value(node)
    if not isinstance(node, dict) or "children" not in node:
        raise ValueError(f"invalid system node: {node!r}")
    children = node["children"]
    if not children:
        raise ValueError("a system node needs at least one child")
    probs = [_evaluate(child, leaf_value) for child in children]
    return _combine(node.get("type"), probs, node)


def system_reliability(node, t, overrides=None):
    """R_sys(t) for a nested series/parallel/k-out-of-n system.

    ``overrides`` maps a component name to a forced reliability value,
    which is how importance measures are computed.
    """
    t = _check_time(t)
    overrides = overrides or {}

    def leaf(spec):
        name = spec.get("name")
        if name in overrides:
            return _check_probability(overrides[name], f"override for {name!r}")
        return component_reliability(spec, t)

    return _evaluate(node, leaf)


def series_reliability(probs):
    """Product of reliabilities (all must work)."""
    probs = [_check_probability(p) for p in probs]
    if not probs:
        raise ValueError("need at least one probability")
    return _combine("series", probs, {})


def parallel_reliability(probs):
    """1 - product of failure probabilities (at least one must work)."""
    probs = [_check_probability(p) for p in probs]
    if not probs:
        raise ValueError("need at least one probability")
    return _combine("parallel", probs, {})


def kofn_reliability(probs, k):
    """P(at least k of the given, possibly unequal, units work)."""
    probs = [_check_probability(p) for p in probs]
    if not probs:
        raise ValueError("need at least one probability")
    return _combine("kofn", probs, {"k": k})


def _adaptive_simpson(f, a, b, eps, max_depth=20):
    fa, fb = f(a), f(b)
    m = 0.5 * (a + b)
    fm = f(m)
    whole = (b - a) / 6.0 * (fa + 4.0 * fm + fb)

    def recurse(a, b, fa, fm, fb, whole, eps, depth):
        m = 0.5 * (a + b)
        lm, rm = 0.5 * (a + m), 0.5 * (m + b)
        flm, frm = f(lm), f(rm)
        left = (m - a) / 6.0 * (fa + 4.0 * flm + fm)
        right = (b - m) / 6.0 * (fm + 4.0 * frm + fb)
        if depth <= 0 or abs(left + right - whole) <= 15.0 * eps:
            return left + right + (left + right - whole) / 15.0
        return (
            recurse(a, m, fa, flm, fm, left, eps / 2.0, depth - 1)
            + recurse(m, b, fm, frm, fb, right, eps / 2.0, depth - 1)
        )

    return recurse(a, b, fa, fm, fb, whole, eps, max_depth)


def system_mttf(node, tol=1e-12):
    """Mean time to failure of a system: the integral of R_sys(t) over t >= 0.

    Returns ``math.inf`` when R_sys plateaus above zero (for example a
    parallel branch containing a constant-reliability component that can
    carry the system forever with positive probability).
    """
    # Find an upper limit where reliability has effectively vanished.
    hi = 1.0
    for _ in range(200):
        if system_reliability(node, hi) < 1e-12:
            break
        hi *= 2.0
    else:
        return math.inf
    if system_reliability(node, hi) >= 1e-12:
        return math.inf
    scale = max(hi, 1.0)
    return _adaptive_simpson(
        lambda t: system_reliability(node, t), 0.0, hi, tol * scale
    )


def importance_measures(node, t):
    """Birnbaum and criticality importance for every named component.

    Birnbaum importance is dR_sys/dR_i, computed exactly as
    R_sys(R_i = 1) - R_sys(R_i = 0).  Criticality importance weights that
    by the component's own failure probability relative to the system's.
    Component names must be unique.
    """
    t = _check_time(t)
    components = collect_components(node)
    names = [c.get("name") for c in components]
    if any(name is None for name in names):
        raise ValueError("every component needs a name for importance measures")
    if len(set(names)) != len(names):
        raise ValueError(f"component names must be unique, got {names}")
    r_sys = system_reliability(node, t)
    rows = []
    for spec in components:
        name = spec["name"]
        r_i = component_reliability(spec, t)
        birnbaum = system_reliability(node, t, {name: 1.0}) - system_reliability(
            node, t, {name: 0.0}
        )
        if r_sys < 1.0:
            criticality = birnbaum * (1.0 - r_i) / (1.0 - r_sys)
        else:
            criticality = 0.0
        rows.append(
            {
                "name": name,
                "reliability": r_i,
                "birnbaum": birnbaum,
                "criticality": criticality,
            }
        )
    rows.sort(key=lambda row: row["birnbaum"], reverse=True)
    return rows


# --------------------------------------------------------------------------
# availability
# --------------------------------------------------------------------------

def availability(mtbf, mttr):
    """Steady-state availability MTBF / (MTBF + MTTR)."""
    mtbf = _positive(mtbf, "mtbf")
    if not (isinstance(mttr, (int, float)) and math.isfinite(mttr) and mttr >= 0):
        raise ValueError(f"mttr must be a non-negative finite number, got {mttr!r}")
    return mtbf / (mtbf + float(mttr))


def system_availability(node):
    """Steady-state availability of a repairable system tree.

    Each leaf needs either ``availability`` directly or ``mtbf`` + ``mttr``.
    The same series/parallel/k-out-of-n combination rules apply, with
    availability in place of reliability.
    """

    def leaf(spec):
        if "availability" in spec:
            return _check_probability(spec["availability"], "availability")
        if "mtbf" in spec and "mttr" in spec:
            return availability(spec["mtbf"], spec["mttr"])
        raise ValueError(
            f"component {spec.get('name', '?')!r} needs 'availability' "
            "or 'mtbf' + 'mttr'"
        )

    return _evaluate(node, leaf)


# --------------------------------------------------------------------------
# redundancy allocation
# --------------------------------------------------------------------------

def redundancy_greedy(reliabilities, costs, budget, max_units=None):
    """Greedily add parallel redundancy to a series system under a budget.

    ``reliabilities[i]`` is the reliability of one unit at stage ``i`` and
    ``costs[i]`` the cost of each additional parallel unit there.  At each
    step the unit with the best marginal system-reliability gain per unit
    cost is bought, until nothing affordable improves the system.

    Returns a dict with the unit count per stage, the resulting stage and
    system reliabilities, and the amount spent.  Greedy is not guaranteed
    optimal, but it is the standard first pass for this NP-hard problem.
    """
    rels = [_check_probability(p, "stage reliability") for p in reliabilities]
    if not rels:
        raise ValueError("need at least one stage")
    if len(costs) != len(rels):
        raise ValueError("reliabilities and costs must have the same length")
    costs = [_positive(c, "unit cost") for c in costs]
    if not (isinstance(budget, (int, float)) and math.isfinite(budget) and budget >= 0):
        raise ValueError(f"budget must be a non-negative finite number, got {budget!r}")
    if max_units is not None and (not isinstance(max_units, int) or max_units < 1):
        raise ValueError(f"max_units must be a positive integer, got {max_units!r}")

    units = [1] * len(rels)
    spent = 0.0

    def stage_r(i, n):
        return 1.0 - (1.0 - rels[i]) ** n

    def system_r():
        result = 1.0
        for i in range(len(rels)):
            result *= stage_r(i, units[i])
        return result

    while True:
        current = system_r()
        best = None  # (gain per cost, stage)
        for i in range(len(rels)):
            if max_units is not None and units[i] >= max_units:
                continue
            if spent + costs[i] > budget:
                continue
            if rels[i] >= 1.0:
                continue
            # Marginal gain: only stage i changes.
            others = current / stage_r(i, units[i]) if stage_r(i, units[i]) > 0 else 0.0
            gain = others * (stage_r(i, units[i] + 1) - stage_r(i, units[i]))
            if gain <= 0:
                continue
            ratio = gain / costs[i]
            if best is None or ratio > best[0]:
                best = (ratio, i)
        if best is None:
            break
        i = best[1]
        units[i] += 1
        spent += costs[i]

    return {
        "units": units,
        "stage_reliabilities": [stage_r(i, units[i]) for i in range(len(rels))],
        "system_reliability": system_r(),
        "spent": spent,
        "budget": float(budget),
    }
