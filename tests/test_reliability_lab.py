import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from reliability_lab import core

EXP = {"name": "a", "model": "exponential", "lambda": 0.001}


def const(name, p):
    return {"name": name, "model": "constant", "p": p}


class TestComponents(unittest.TestCase):
    def test_exponential_reliability(self):
        self.assertAlmostEqual(core.component_reliability(EXP, 1000), math.exp(-1))
        self.assertAlmostEqual(core.component_reliability(EXP, 0), 1.0)

    def test_exponential_via_mtbf(self):
        spec = {"name": "a", "model": "exponential", "mtbf": 1000}
        self.assertAlmostEqual(core.component_reliability(spec, 1000), math.exp(-1))
        self.assertAlmostEqual(core.component_mttf(spec), 1000.0)

    def test_weibull_at_eta(self):
        spec = {"name": "w", "model": "weibull", "beta": 2.0, "eta": 1000}
        self.assertAlmostEqual(core.component_reliability(spec, 1000), math.exp(-1))

    def test_weibull_beta_one_is_exponential(self):
        spec = {"name": "w", "model": "weibull", "beta": 1.0, "eta": 1000}
        for t in (0, 100, 500, 2000):
            self.assertAlmostEqual(
                core.component_reliability(spec, t),
                core.component_reliability(EXP, t),
            )

    def test_lognormal_median(self):
        spec = {"name": "l", "model": "lognormal", "mu": math.log(1000), "sigma": 0.5}
        self.assertAlmostEqual(core.component_reliability(spec, 1000), 0.5)
        self.assertAlmostEqual(core.component_reliability(spec, 0), 1.0)

    def test_normal_median(self):
        spec = {"name": "n", "model": "normal", "mu": 1000, "sigma": 100}
        self.assertAlmostEqual(core.component_reliability(spec, 1000), 0.5)

    def test_constant(self):
        self.assertEqual(core.component_reliability(const("c", 0.98), 12345), 0.98)
        self.assertEqual(core.component_mttf(const("c", 0.98)), math.inf)

    def test_cdf_complements_reliability(self):
        self.assertAlmostEqual(
            core.component_cdf(EXP, 1000), 1.0 - math.exp(-1)
        )

    def test_hazard_exponential_constant(self):
        self.assertEqual(core.component_hazard(EXP, 0), 0.001)
        self.assertEqual(core.component_hazard(EXP, 5000), 0.001)

    def test_hazard_weibull(self):
        spec = {"name": "w", "model": "weibull", "beta": 2.0, "eta": 1000}
        # h(t) = (2/1000) * (t/1000); at t=500 that is 0.001.
        self.assertAlmostEqual(core.component_hazard(spec, 500), 0.001)
        self.assertEqual(core.component_hazard(spec, 0), 0.0)
        infant = {"name": "w", "model": "weibull", "beta": 0.5, "eta": 1000}
        self.assertEqual(core.component_hazard(infant, 0), math.inf)

    def test_mttf_weibull(self):
        spec = {"name": "w", "model": "weibull", "beta": 2.0, "eta": 1000}
        # 1000 * Gamma(1.5) = 1000 * sqrt(pi)/2
        self.assertAlmostEqual(
            core.component_mttf(spec), 1000 * math.sqrt(math.pi) / 2
        )

    def test_mttf_lognormal(self):
        spec = {"name": "l", "model": "lognormal", "mu": 0.0, "sigma": 0.5}
        self.assertAlmostEqual(core.component_mttf(spec), math.exp(0.125))

    def test_b_life_exponential(self):
        self.assertAlmostEqual(core.b_life(EXP, 0.10), -math.log(0.9) / 0.001)
        self.assertAlmostEqual(core.b_life(EXP, 0.50), math.log(2) / 0.001)

    def test_b_life_weibull_median(self):
        spec = {"name": "w", "model": "weibull", "beta": 2.0, "eta": 1000}
        self.assertAlmostEqual(core.b_life(spec, 0.5), 1000 * math.sqrt(math.log(2)))

    def test_b_life_inverts_cdf(self):
        spec = {"name": "l", "model": "lognormal", "mu": 8.0, "sigma": 0.4}
        for p in (0.1, 0.5, 0.9):
            self.assertAlmostEqual(core.component_cdf(spec, core.b_life(spec, p)), p)

    def test_weibull_regime(self):
        self.assertIn("infant", core.weibull_regime(0.5))
        self.assertIn("random", core.weibull_regime(1.0))
        self.assertIn("wear-out", core.weibull_regime(2.5))

    def test_invalid_specs_raise(self):
        with self.assertRaises(ValueError):
            core.component_reliability({"model": "nope"}, 10)
        with self.assertRaises(ValueError):
            core.component_reliability({"model": "weibull", "beta": -1, "eta": 5}, 10)
        with self.assertRaises(ValueError):
            core.component_reliability(EXP, -5)
        with self.assertRaises(ValueError):
            core.b_life(EXP, 1.5)
        with self.assertRaises(ValueError):
            core.component_hazard(const("c", 0.9), 10)


class TestStructures(unittest.TestCase):
    def test_series_parallel_helpers(self):
        self.assertAlmostEqual(core.series_reliability([0.9, 0.8]), 0.72)
        self.assertAlmostEqual(core.parallel_reliability([0.9, 0.8]), 0.98)

    def test_kofn_identical(self):
        # 2-out-of-3 at p=0.9: 3 * 0.9^2 * 0.1 + 0.9^3 = 0.972
        self.assertAlmostEqual(core.kofn_reliability([0.9, 0.9, 0.9], 2), 0.972)

    def test_kofn_heterogeneous(self):
        # Hand-enumerated: exactly-two mass 0.398 plus all-three 0.504.
        self.assertAlmostEqual(core.kofn_reliability([0.9, 0.8, 0.7], 2), 0.902)

    def test_kofn_extremes_match_series_parallel(self):
        probs = [0.9, 0.8, 0.7]
        self.assertAlmostEqual(
            core.kofn_reliability(probs, 3), core.series_reliability(probs)
        )
        self.assertAlmostEqual(
            core.kofn_reliability(probs, 1), core.parallel_reliability(probs)
        )

    def test_kofn_invalid_k(self):
        with self.assertRaises(ValueError):
            core.kofn_reliability([0.9, 0.8], 3)
        with self.assertRaises(ValueError):
            core.kofn_reliability([0.9, 0.8], 0)

    def test_nested_system(self):
        node = {
            "type": "series",
            "children": [
                const("a", 0.9),
                {"type": "parallel", "children": [const("b", 0.8), const("c", 0.8)]},
            ],
        }
        # 0.9 * (1 - 0.2^2) = 0.9 * 0.96 = 0.864
        self.assertAlmostEqual(core.system_reliability(node, 100), 0.864)

    def test_system_with_time_models(self):
        node = {
            "type": "parallel",
            "children": [
                {"name": "a", "model": "exponential", "lambda": 0.001},
                {"name": "b", "model": "exponential", "lambda": 0.001},
            ],
        }
        r = math.exp(-1)
        self.assertAlmostEqual(
            core.system_reliability(node, 1000), 1.0 - (1.0 - r) ** 2
        )

    def test_collect_components(self):
        node = {
            "type": "series",
            "children": [
                const("a", 0.9),
                {"type": "parallel", "children": [const("b", 0.8), const("c", 0.7)]},
            ],
        }
        self.assertEqual(
            [c["name"] for c in core.collect_components(node)], ["a", "b", "c"]
        )

    def test_invalid_node_raises(self):
        with self.assertRaises(ValueError):
            core.system_reliability({"type": "mesh", "children": [const("a", 0.9)]}, 1)
        with self.assertRaises(ValueError):
            core.system_reliability({"type": "series", "children": []}, 1)


class TestSystemMttf(unittest.TestCase):
    def test_single_exponential(self):
        self.assertAlmostEqual(core.system_mttf(EXP), 1000.0, places=4)

    def test_series_exponentials(self):
        node = {
            "type": "series",
            "children": [
                {"name": "a", "model": "exponential", "lambda": 0.001},
                {"name": "b", "model": "exponential", "lambda": 0.001},
            ],
        }
        # Series of two Exp(lambda) is Exp(2 lambda): MTTF = 500.
        self.assertAlmostEqual(core.system_mttf(node), 500.0, places=4)

    def test_parallel_exponentials(self):
        node = {
            "type": "parallel",
            "children": [
                {"name": "a", "model": "exponential", "lambda": 0.001},
                {"name": "b", "model": "exponential", "lambda": 0.001},
            ],
        }
        # Integral of 2e^{-lt} - e^{-2lt} is 1.5 / l = 1500.
        self.assertAlmostEqual(core.system_mttf(node), 1500.0, places=4)

    def test_plateau_is_infinite(self):
        node = {
            "type": "parallel",
            "children": [EXP, const("backup", 0.5)],
        }
        self.assertEqual(core.system_mttf(node), math.inf)


class TestImportance(unittest.TestCase):
    def test_series_importance(self):
        node = {"type": "series", "children": [const("a", 0.9), const("b", 0.8)]}
        rows = {row["name"]: row for row in core.importance_measures(node, 10)}
        # Birnbaum in series is the product of the *other* reliabilities.
        self.assertAlmostEqual(rows["a"]["birnbaum"], 0.8)
        self.assertAlmostEqual(rows["b"]["birnbaum"], 0.9)
        # Criticality: Birnbaum * q_i / q_sys, q_sys = 0.28.
        self.assertAlmostEqual(rows["a"]["criticality"], 0.8 * 0.1 / 0.28)
        self.assertAlmostEqual(rows["b"]["criticality"], 0.9 * 0.2 / 0.28)

    def test_parallel_importance(self):
        node = {"type": "parallel", "children": [const("a", 0.9), const("b", 0.8)]}
        rows = {row["name"]: row for row in core.importance_measures(node, 10)}
        # Birnbaum in parallel is the product of the other failure probs.
        self.assertAlmostEqual(rows["a"]["birnbaum"], 0.2)
        self.assertAlmostEqual(rows["b"]["birnbaum"], 0.1)

    def test_ranking_sorted_by_birnbaum(self):
        node = {"type": "series", "children": [const("a", 0.9), const("b", 0.8)]}
        rows = core.importance_measures(node, 10)
        self.assertEqual(rows[0]["name"], "b")

    def test_duplicate_names_raise(self):
        node = {"type": "series", "children": [const("a", 0.9), const("a", 0.8)]}
        with self.assertRaises(ValueError):
            core.importance_measures(node, 10)


class TestAvailability(unittest.TestCase):
    def test_basic(self):
        self.assertAlmostEqual(core.availability(990, 10), 0.99)
        self.assertAlmostEqual(core.availability(1000, 0), 1.0)

    def test_system_availability(self):
        node = {
            "type": "parallel",
            "children": [
                {"name": "a", "model": "exponential", "mtbf": 990, "mttr": 10},
                {"name": "b", "model": "exponential", "mtbf": 990, "mttr": 10},
            ],
        }
        # Each unit 0.99 available; parallel: 1 - 0.01^2.
        self.assertAlmostEqual(core.system_availability(node), 0.9999)

    def test_availability_direct_leaf(self):
        node = {
            "type": "series",
            "children": [
                {"name": "a", "model": "constant", "availability": 0.99},
                {"name": "b", "model": "constant", "availability": 0.98},
            ],
        }
        self.assertAlmostEqual(core.system_availability(node), 0.99 * 0.98)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            core.availability(0, 10)
        with self.assertRaises(ValueError):
            core.availability(100, -1)


class TestRedundancy(unittest.TestCase):
    def test_no_budget(self):
        result = core.redundancy_greedy([0.9, 0.9], [10, 10], 0)
        self.assertEqual(result["units"], [1, 1])
        self.assertAlmostEqual(result["system_reliability"], 0.81)
        self.assertEqual(result["spent"], 0.0)

    def test_one_extra_unit(self):
        result = core.redundancy_greedy([0.9, 0.9], [10, 10], 10)
        self.assertEqual(sorted(result["units"]), [1, 2])
        # 0.99 * 0.9
        self.assertAlmostEqual(result["system_reliability"], 0.891)
        self.assertEqual(result["spent"], 10.0)

    def test_greedy_prefers_gain_per_cost(self):
        # Cheap near-perfect stage beats expensive weak stage on gain/cost
        # for the first purchase, so with budget 1 only stage 2 grows.
        result = core.redundancy_greedy([0.5, 0.99], [100, 1], 1)
        self.assertEqual(result["units"], [1, 2])

    def test_budget_never_exceeded_and_reliability_improves(self):
        result = core.redundancy_greedy([0.8, 0.85, 0.9], [3, 5, 7], 40)
        self.assertLessEqual(result["spent"], 40)
        self.assertGreater(result["system_reliability"], 0.8 * 0.85 * 0.9)
        for stage_r, units, base in zip(
            result["stage_reliabilities"], result["units"], [0.8, 0.85, 0.9]
        ):
            self.assertAlmostEqual(stage_r, 1.0 - (1.0 - base) ** units)

    def test_max_units_cap(self):
        result = core.redundancy_greedy([0.5], [1], 1000, max_units=3)
        self.assertEqual(result["units"], [3])
        self.assertAlmostEqual(result["system_reliability"], 0.875)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            core.redundancy_greedy([0.9], [1, 2], 10)
        with self.assertRaises(ValueError):
            core.redundancy_greedy([], [], 10)
        with self.assertRaises(ValueError):
            core.redundancy_greedy([0.9], [0], 10)


class TestCli(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]

    def run_cli(self, *argv):
        return subprocess.run(
            [sys.executable, "-m", "reliability_lab", *argv],
            cwd=self.ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_demo_json(self):
        proc = self.run_cli("demo", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertTrue(0.0 < payload["system_reliability"] < 1.0)
        self.assertGreater(payload["system_mttf"], 0)
        self.assertEqual(len(payload["importance"]), 7)

    def test_component_cli(self):
        proc = self.run_cli(
            "component", "--model", "weibull", "--beta", "2", "--eta", "1000",
            "--time", "1000", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertAlmostEqual(payload["reliability"], math.exp(-1))
        self.assertIn("wear-out", payload["regime"])

    def test_system_series_cli(self):
        proc = self.run_cli("system", "--series", "0.9,0.8", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertAlmostEqual(json.loads(proc.stdout)["system_reliability"], 0.72)

    def test_system_kofn_cli(self):
        proc = self.run_cli(
            "system", "--kofn", "0.9,0.9,0.9", "--k", "2", "--json"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertAlmostEqual(json.loads(proc.stdout)["system_reliability"], 0.972)

    def test_availability_cli(self):
        proc = self.run_cli(
            "availability", "--mtbf", "990", "--mttr", "10", "--json"
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertAlmostEqual(json.loads(proc.stdout)["availability"], 0.99)

    def test_redundancy_cli(self):
        proc = self.run_cli(
            "redundancy", "--reliabilities", "0.9,0.9", "--costs", "10,10",
            "--budget", "10", "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertAlmostEqual(payload["system_reliability"], 0.891)

    def test_cli_error_exit_code(self):
        proc = self.run_cli("system", "--series", "0.9,1.5")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error", proc.stderr)


if __name__ == "__main__":
    unittest.main()
