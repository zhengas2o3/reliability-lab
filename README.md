# reliability-lab

![Python](https://img.shields.io/badge/python-%3E%3D3.9-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

System reliability analysis in pure Python (standard library only, zero
third-party dependencies): component failure models, nested
series/parallel/k-out-of-n system structures, Birnbaum and criticality
importance measures, steady-state availability, and greedy redundancy
allocation under a budget.

## Features

- **Component models** — exponential (by failure rate `lambda` or `mtbf`),
  Weibull (`beta`/`eta`, with bathtub-curve regime naming), lognormal,
  normal, and constant-reliability components. Each gives R(t), F(t), the
  hazard rate h(t), MTTF, and B-life (B10, B50, …).
- **System structures** — arbitrary nesting of `series`, `parallel`, and
  `kofn` (k-out-of-n, heterogeneous units handled by an exact DP over the
  number of working children) blocks, described as a JSON tree.
- **System MTTF** — adaptive Simpson integration of R_sys(t); returns
  infinity when reliability plateaus above zero instead of a bogus number.
- **Importance measures** — exact Birnbaum importance
  R_sys(R_i = 1) − R_sys(R_i = 0) and criticality importance for every
  named component, ranked so you can see what to improve first.
- **Availability** — MTBF/(MTBF + MTTR) for one unit or a whole repairable
  system tree, plus expected downtime per year.
- **Redundancy allocation** — greedy marginal-gain-per-cost placement of
  parallel units across the stages of a series system under a budget.
- Text or `--json` output for every subcommand.

Components are assumed statistically independent; common-cause failures
are out of scope.

## Installation

```bash
git clone https://github.com/zhengas2o3/reliability-lab.git
cd reliability-lab
pip install .          # optional; or just run from the checkout
```

Requires Python ≥ 3.9. No third-party packages.

## Quickstart

```bash
python3 -m reliability_lab demo
```

```
reliability-lab demo (synthetic system)

System: power supply in series with two parallel pumps,
        a 2-out-of-3 sensor vote, and a controller.
Mission time            1000 h
System reliability      0.777345
System MTTF             3134.36 h

Importance ranking (Birnbaum / criticality):
  power_supply   R=0.818731  Birnbaum=0.949451  criticality=0.772973
  controller     R=0.951229  Birnbaum=0.8172  criticality=0.179
  pump_a         R=0.956768  Birnbaum=0.033669  criticality=0.00653735
  pump_b         R=0.956768  Birnbaum=0.033669  criticality=0.00653735
  sensor_1       R=0.999756  Birnbaum=0.000379512  criticality=4.1618e-07
  sensor_2       R=0.999756  Birnbaum=0.000379512  criticality=4.1618e-07
  sensor_3       R=0.999756  Birnbaum=0.000379512  criticality=4.1618e-07
```

The single power supply dominates the failure probability; the redundant
pumps and voted sensors barely matter at 1000 h.

### One component

```bash
python3 -m reliability_lab component --model weibull --beta 2.1 --eta 6000 --time 1000
```

```
model                   weibull
time                    1000
reliability R(t)        0.977046
failure probability     0.0229535
MTTF                    5314.16
hazard h(t)             4.87643e-05
B10 life                2054.75
B50 life (median)       5039.11
regime                  wear-out (increasing hazard)
```

### Quick structures

```bash
python3 -m reliability_lab system --series 0.9,0.8
python3 -m reliability_lab system --parallel 0.9,0.8
python3 -m reliability_lab system --kofn 0.9,0.9,0.9 --k 2
```

### A system from JSON

```json
{
  "type": "series",
  "children": [
    {"name": "psu", "model": "exponential", "lambda": 0.0002},
    {"type": "parallel", "children": [
      {"name": "pump_a", "model": "weibull", "beta": 1.5, "eta": 8000},
      {"name": "pump_b", "model": "weibull", "beta": 1.5, "eta": 8000}
    ]}
  ]
}
```

```bash
python3 -m reliability_lab system --file system.json --time 1000 --mttf --importance
```

### Availability and redundancy

```bash
python3 -m reliability_lab availability --mtbf 4000 --mttr 8
python3 -m reliability_lab redundancy --reliabilities 0.9,0.85,0.95 --costs 10,6,20 --budget 40
```

```
stage  units  stage reliability
1      3      0.999
2      4      0.999494
3      1      0.95
system reliability      0.94857
spent                   38 of 40
```

### Library use

```python
from reliability_lab import system_reliability, importance_measures

system = {
    "type": "series",
    "children": [
        {"name": "a", "model": "exponential", "lambda": 0.001},
        {"name": "b", "model": "weibull", "beta": 2.0, "eta": 5000},
    ],
}
print(system_reliability(system, 1000))
print(importance_measures(system, 1000))
```

## Project structure

```
reliability_lab/
    __init__.py    public API re-exports
    __main__.py    python3 -m reliability_lab entry point
    core.py        component models, structures, importance,
                   availability, redundancy allocation
    cli.py         argparse CLI (demo/component/system/
                   availability/redundancy)
tests/
    test_reliability_lab.py
```

## Tests

```bash
python3 -m unittest discover -s tests
```

51 tests, including hand-checked reference values (series/parallel MTTF
of exponentials, 2-out-of-3 voting, Birnbaum/criticality importance,
B-life inversion).

## Roadmap

- Standby (cold/warm) redundancy with imperfect switching
- Markov availability models for repairable systems with shared repair crews
- Weibull parameter fitting from censored failure data
- Fault-tree input format as an alternative to the JSON tree

## License

MIT — see [LICENSE](LICENSE).
