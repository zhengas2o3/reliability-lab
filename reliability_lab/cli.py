"""Command-line interface for reliability-lab."""

from __future__ import annotations

import argparse
import json
import math
import sys

from . import core

DEMO_SYSTEM = {
    "type": "series",
    "children": [
        {"name": "power_supply", "model": "exponential", "lambda": 0.0002},
        {
            "type": "parallel",
            "children": [
                {"name": "pump_a", "model": "weibull", "beta": 1.5, "eta": 8000},
                {"name": "pump_b", "model": "weibull", "beta": 1.5, "eta": 8000},
            ],
        },
        {
            "type": "kofn",
            "k": 2,
            "children": [
                {"name": "sensor_1", "model": "lognormal", "mu": 9.0, "sigma": 0.6},
                {"name": "sensor_2", "model": "lognormal", "mu": 9.0, "sigma": 0.6},
                {"name": "sensor_3", "model": "lognormal", "mu": 9.0, "sigma": 0.6},
            ],
        },
        {"name": "controller", "model": "exponential", "mtbf": 20000},
    ],
}


def _fmt(x, digits=6):
    if isinstance(x, float) and math.isinf(x):
        return "inf"
    return f"{x:.{digits}g}"


def _emit(payload, as_json, text_lines):
    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        print("\n".join(text_lines))


def _parse_floats(text, what):
    try:
        values = [float(part) for part in text.split(",") if part.strip() != ""]
    except ValueError:
        raise ValueError(f"{what} must be comma-separated numbers, got {text!r}")
    if not values:
        raise ValueError(f"{what} must not be empty")
    return values


def cmd_demo(args):
    t = args.time
    r_sys = core.system_reliability(DEMO_SYSTEM, t)
    mttf = core.system_mttf(DEMO_SYSTEM)
    importance = core.importance_measures(DEMO_SYSTEM, t)
    payload = {
        "time": t,
        "system_reliability": r_sys,
        "system_mttf": mttf,
        "importance": importance,
    }
    lines = [
        "reliability-lab demo (synthetic system)",
        "",
        "System: power supply in series with two parallel pumps,",
        "        a 2-out-of-3 sensor vote, and a controller.",
        f"Mission time            {_fmt(t)} h",
        f"System reliability      {_fmt(r_sys)}",
        f"System MTTF             {_fmt(mttf)} h",
        "",
        "Importance ranking (Birnbaum / criticality):",
    ]
    for row in importance:
        lines.append(
            f"  {row['name']:<14} R={_fmt(row['reliability'])}"
            f"  Birnbaum={_fmt(row['birnbaum'])}"
            f"  criticality={_fmt(row['criticality'])}"
        )
    _emit(payload, args.json, lines)
    return 0


def cmd_component(args):
    spec = {"name": "component", "model": args.model}
    for key in ("lambda", "mtbf", "beta", "eta", "mu", "sigma", "p"):
        value = getattr(args, key.replace("lambda", "lambda_"))
        if value is not None:
            spec[key] = value
    t = args.time
    payload = {
        "model": args.model,
        "time": t,
        "reliability": core.component_reliability(spec, t),
        "failure_probability": core.component_cdf(spec, t),
        "mttf": core.component_mttf(spec),
    }
    lines = [
        f"model                   {args.model}",
        f"time                    {_fmt(t)}",
        f"reliability R(t)        {_fmt(payload['reliability'])}",
        f"failure probability     {_fmt(payload['failure_probability'])}",
        f"MTTF                    {_fmt(payload['mttf'])}",
    ]
    if args.model != "constant":
        payload["hazard"] = core.component_hazard(spec, t)
        payload["b10_life"] = core.b_life(spec, 0.10)
        payload["b50_life"] = core.b_life(spec, 0.50)
        lines.append(f"hazard h(t)             {_fmt(payload['hazard'])}")
        lines.append(f"B10 life                {_fmt(payload['b10_life'])}")
        lines.append(f"B50 life (median)       {_fmt(payload['b50_life'])}")
    if args.model == "weibull":
        payload["regime"] = core.weibull_regime(spec["beta"])
        lines.append(f"regime                  {payload['regime']}")
    _emit(payload, args.json, lines)
    return 0


def cmd_system(args):
    if args.file:
        with open(args.file, "r", encoding="utf-8") as fh:
            node = json.load(fh)
    elif args.series:
        node = {
            "type": "series",
            "children": [
                {"name": f"c{i + 1}", "model": "constant", "p": p}
                for i, p in enumerate(_parse_floats(args.series, "--series"))
            ],
        }
    elif args.parallel:
        node = {
            "type": "parallel",
            "children": [
                {"name": f"c{i + 1}", "model": "constant", "p": p}
                for i, p in enumerate(_parse_floats(args.parallel, "--parallel"))
            ],
        }
    elif args.kofn:
        probs = _parse_floats(args.kofn, "--kofn")
        node = {
            "type": "kofn",
            "k": args.k,
            "children": [
                {"name": f"c{i + 1}", "model": "constant", "p": p}
                for i, p in enumerate(probs)
            ],
        }
    else:
        raise ValueError("give one of --file, --series, --parallel or --kofn")

    t = args.time
    payload = {"time": t, "system_reliability": core.system_reliability(node, t)}
    lines = [
        f"time                    {_fmt(t)}",
        f"system reliability      {_fmt(payload['system_reliability'])}",
    ]
    if args.mttf:
        payload["system_mttf"] = core.system_mttf(node)
        lines.append(f"system MTTF             {_fmt(payload['system_mttf'])}")
    if args.importance:
        rows = core.importance_measures(node, t)
        payload["importance"] = rows
        lines.append("")
        lines.append("Importance ranking (Birnbaum / criticality):")
        for row in rows:
            lines.append(
                f"  {row['name']:<14} R={_fmt(row['reliability'])}"
                f"  Birnbaum={_fmt(row['birnbaum'])}"
                f"  criticality={_fmt(row['criticality'])}"
            )
    _emit(payload, args.json, lines)
    return 0


def cmd_availability(args):
    if args.file:
        with open(args.file, "r", encoding="utf-8") as fh:
            node = json.load(fh)
        value = core.system_availability(node)
        payload = {"system_availability": value}
        lines = [f"system availability     {_fmt(value)}"]
    else:
        if args.mtbf is None or args.mttr is None:
            raise ValueError("give --mtbf and --mttr, or --file")
        value = core.availability(args.mtbf, args.mttr)
        payload = {"mtbf": args.mtbf, "mttr": args.mttr, "availability": value}
        lines = [
            f"MTBF                    {_fmt(args.mtbf)}",
            f"MTTR                    {_fmt(args.mttr)}",
            f"availability            {_fmt(value)}",
            f"expected downtime/yr    {_fmt((1.0 - value) * 8760.0)} h",
        ]
    _emit(payload, args.json, lines)
    return 0


def cmd_redundancy(args):
    rels = _parse_floats(args.reliabilities, "--reliabilities")
    costs = _parse_floats(args.costs, "--costs")
    result = core.redundancy_greedy(rels, costs, args.budget, args.max_units)
    lines = ["stage  units  stage reliability"]
    for i, (units, stage_r) in enumerate(
        zip(result["units"], result["stage_reliabilities"]), start=1
    ):
        lines.append(f"{i:<6} {units:<6} {_fmt(stage_r)}")
    lines.append(f"system reliability      {_fmt(result['system_reliability'])}")
    lines.append(
        f"spent                   {_fmt(result['spent'])} of {_fmt(result['budget'])}"
    )
    _emit(result, args.json, lines)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="reliability-lab",
        description="System reliability analysis: component models, "
        "series/parallel/k-out-of-n structures, importance measures, "
        "availability and redundancy allocation.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("demo", help="run a synthetic end-to-end example")
    p.add_argument("--time", type=float, default=1000.0, help="mission time (h)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("component", help="evaluate one component model")
    p.add_argument(
        "--model",
        required=True,
        choices=["exponential", "weibull", "lognormal", "normal", "constant"],
    )
    p.add_argument("--lambda", dest="lambda_", type=float)
    p.add_argument("--mtbf", type=float)
    p.add_argument("--beta", type=float)
    p.add_argument("--eta", type=float)
    p.add_argument("--mu", type=float)
    p.add_argument("--sigma", type=float)
    p.add_argument("--p", type=float)
    p.add_argument("--time", type=float, default=1000.0)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_component)

    p = sub.add_parser("system", help="evaluate a system structure")
    p.add_argument("--file", help="JSON file describing the system tree")
    p.add_argument("--series", help="comma-separated reliabilities, in series")
    p.add_argument("--parallel", help="comma-separated reliabilities, in parallel")
    p.add_argument("--kofn", help="comma-separated reliabilities for k-out-of-n")
    p.add_argument("--k", type=int, default=1, help="k for --kofn")
    p.add_argument("--time", type=float, default=1000.0)
    p.add_argument("--mttf", action="store_true", help="also integrate R(t) for MTTF")
    p.add_argument("--importance", action="store_true", help="rank components")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_system)

    p = sub.add_parser("availability", help="steady-state availability")
    p.add_argument("--mtbf", type=float)
    p.add_argument("--mttr", type=float)
    p.add_argument("--file", help="JSON system tree with mtbf/mttr leaves")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_availability)

    p = sub.add_parser("redundancy", help="greedy redundancy allocation")
    p.add_argument("--reliabilities", required=True, help="per-stage unit reliability")
    p.add_argument("--costs", required=True, help="per-stage extra-unit cost")
    p.add_argument("--budget", type=float, required=True)
    p.add_argument("--max-units", type=int)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_redundancy)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
