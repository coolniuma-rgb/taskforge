from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "spec" / "config.json"


def eval_metric_mode(cfg: dict[str, Any]) -> dict[str, Any]:
    """Algorithm / Kaggle / Optimization evaluator template."""
    sol_path = PROJECT_ROOT / "src" / "solution.py"
    spec = importlib.util.spec_from_file_location("solution", sol_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {sol_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    test_cases = [10, 100, 1000, 5000]
    t0 = time.perf_counter()
    outputs = [module.solve(x) for x in test_cases]
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)

    expected = [x * (x + 1) // 2 for x in test_cases]
    correct = sum(1 for a, b in zip(outputs, expected) if a == b)
    accuracy = correct / len(test_cases)
    score = round(accuracy * 100.0 - min(elapsed_ms * 0.01, 10.0), 4)
    return {
        "metric_name": cfg.get("metric_name", "score"),
        "direction": cfg.get("direction", "higher"),
        "primary_metric": score,
        "details": {
            "accuracy": accuracy,
            "correct": correct,
            "total": len(test_cases),
            "elapsed_ms": elapsed_ms,
        },
    }


def eval_hackathon_mode(cfg: dict[str, Any]) -> dict[str, Any]:
    """Granular 100-pt rubric evaluator for Gnome Tavern (Gno.land) SOTA-Loop."""
    gates = cfg.get("hackathon_gates", {})
    checks: dict[str, Any] = {}
    score = 0.0

    # 1. Gno build & unit tests (20 pts pass + up to 20 pts test breadth + up to 10 pts gas)
    build_cmd = gates.get("build_cmd", "").strip()
    passed_tests = 0
    avg_gas = 0
    build_ok = False
    if build_cmd:
        res = subprocess.run(build_cmd, cwd=PROJECT_ROOT, shell=True, text=True, capture_output=True)
        build_ok = res.returncode == 0
        out = res.stdout + "\n" + res.stderr
        passed_tests = len(re.findall(r"--- PASS:\s+Test\w+", out))
        gas_vals = [int(x) for x in re.findall(r"--- GAS:\s+(\d+)", out)]
        if gas_vals:
            avg_gas = sum(gas_vals) // len(gas_vals)
        if build_ok:
            score += 20.0
            score += min(passed_tests * 2.0, 20.0)
            if avg_gas > 0 and avg_gas <= 15_000_000:
                score += 10.0
            elif avg_gas > 0:
                score += max(0.0, 10.0 - (avg_gas - 15_000_000) / 5_000_000)
    checks["build_ok"] = build_ok
    checks["passed_gno_tests"] = passed_tests
    checks["avg_gas"] = avg_gas

    # 2. Agent CLI & Python test check (10 pts)
    test_cmd = gates.get("test_cmd", "").strip()
    tests_ok = True
    if test_cmd:
        res = subprocess.run(test_cmd, cwd=PROJECT_ROOT, shell=True, text=True, capture_output=True)
        tests_ok = res.returncode == 0
    if tests_ok:
        score += 10.0
    checks["tests_ok"] = tests_ok

    # 3. Required deliverables check (5 pts)
    req_files = gates.get("required_files", ["README.md"])
    missing = [f for f in req_files if not (PROJECT_ROOT / f).exists()]
    checks["missing_files"] = missing
    if not missing:
        score += 5.0

    # 4. Deployment proofs: Testnet (20 pts) + Mainnet (15 pts)
    proof_rel = gates.get("testnet_proof_file", "")
    testnet_ok = False
    mainnet_ok = False
    if proof_rel and (PROJECT_ROOT / proof_rel).exists():
        proof = json.loads((PROJECT_ROOT / proof_rel).read_text(encoding="utf-8"))
        testnet_ok = bool(proof.get("tx_hash") and proof.get("realm_path"))
        mainnet_ok = bool(proof.get("mainnet_tx_hash") and proof.get("mainnet_realm_path"))
    if testnet_ok:
        score += 20.0
    if mainnet_ok:
        score += 15.0
    checks["testnet_deployed"] = testnet_ok
    checks["mainnet_deployed"] = mainnet_ok

    return {
        "metric_name": "hackathon_sota_score",
        "direction": "higher",
        "primary_metric": round(score, 2),
        "details": checks,
    }


def main() -> None:
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    mode = cfg.get("mode", "metric")
    if mode == "hackathon":
        result = eval_hackathon_mode(cfg)
    else:
        result = eval_metric_mode(cfg)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
