from __future__ import annotations

import importlib.util
import json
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

    # Example deterministic benchmark (replace with real competition CV / benchmark)
    test_cases = [10, 100, 1000, 5000]
    t0 = time.perf_counter()
    outputs = [module.solve(x) for x in test_cases]
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)

    expected = [x * (x + 1) // 2 for x in test_cases]
    correct = sum(1 for a, b in zip(outputs, expected) if a == b)
    accuracy = correct / len(test_cases)

    # Higher is better: accuracy * 100 minus small latency penalty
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
    """Hackathon engineering gate evaluator (e.g. Stellar Hacks 100-pt rubric)."""
    gates = cfg.get("hackathon_gates", {})
    checks: dict[str, Any] = {}
    auto_score = 0.0

    # Gate 1: Build check (15 pts)
    build_cmd = gates.get("build_cmd", "").strip()
    if build_cmd:
        res = subprocess.run(build_cmd, cwd=PROJECT_ROOT, shell=True, text=True, capture_output=True)
        checks["build_ok"] = res.returncode == 0
        if res.returncode == 0:
            auto_score += 15.0
    else:
        checks["build_ok"] = True
        auto_score += 15.0

    # Gate 2: Test suite check (25 pts)
    test_cmd = gates.get("test_cmd", "").strip()
    if test_cmd:
        res = subprocess.run(test_cmd, cwd=PROJECT_ROOT, shell=True, text=True, capture_output=True)
        checks["tests_ok"] = res.returncode == 0
        if res.returncode == 0:
            auto_score += 25.0
    else:
        checks["tests_ok"] = True
        auto_score += 25.0

    # Gate 3: Required docs/files (20 pts)
    req_files = gates.get("required_files", ["README.md"])
    missing = [f for f in req_files if not (PROJECT_ROOT / f).exists()]
    checks["missing_files"] = missing
    if not missing:
        auto_score += 20.0

    # Gate 4: Deployment proof e.g. Stellar Testnet contract_id / tx_hash (40 pts)
    proof_rel = gates.get("testnet_proof_file", "")
    proof_ok = False
    if proof_rel and (PROJECT_ROOT / proof_rel).exists():
        proof = json.loads((PROJECT_ROOT / proof_rel).read_text(encoding="utf-8"))
        proof_ok = bool(proof.get("contract_id") or proof.get("tx_hash"))
    checks["deployment_proof_ok"] = proof_ok
    if proof_ok:
        auto_score += 40.0

    return {
        "metric_name": "hackathon_gate_score",
        "direction": "higher",
        "primary_metric": auto_score,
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
