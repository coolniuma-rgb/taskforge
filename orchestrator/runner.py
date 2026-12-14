from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from deepseek_client import DeepSeekClient, extract_json_block
from sota_manager import (
    PROJECT_ROOT,
    create_exp_branch,
    is_better,
    load_state,
    promote_sota,
    run_git,
)

DEFAULT_FORBIDDEN_PREFIXES = (
    "eval/",
    "orchestrator/",
    ".git/",
    ".env",
    "state.json",
)

SYSTEM_PROMPT = """You are the Execution Engineer inside the SOTA-Loop competition framework.
An Architect (Antigravity) has already analyzed the problem and prepared a precise step-by-step task packet.

Your job:
1. Follow the steps in the task packet faithfully and cleanly.
2. NEVER modify forbidden paths (such as eval/ or orchestrator/).
3. Return ONLY a single valid JSON object matching this schema:
{
  "summary": "Brief description of the changes made",
  "edits": [
    {
      "path": "relative/path/to/file.py",
      "action": "write",
      "content": "full updated file content"
    }
  ]
}
Supported actions:
- "write": replace the entire file with `content` (creating parent dirs if needed).
- "replace": replace exact `target` substring with `replacement` in the existing file.

Output pure JSON only, with no markdown prose outside the JSON object.
"""


def is_path_allowed(rel_path: str, forbidden_prefixes: tuple[str, ...]) -> bool:
    norm = Path(rel_path).as_posix().lstrip("./")
    if norm.startswith("..") or Path(rel_path).is_absolute():
        return False
    for prefix in forbidden_prefixes:
        if norm == prefix.rstrip("/") or norm.startswith(prefix):
            return False
    return True


def apply_edits(edits: list[dict[str, Any]], forbidden_prefixes: tuple[str, ...]) -> list[str]:
    changed_files: list[str] = []
    for item in edits:
        rel_path = item["path"]
        if not is_path_allowed(rel_path, forbidden_prefixes):
            raise PermissionError(f"Guardrail blocked edit to forbidden path: {rel_path}")
        abs_path = PROJECT_ROOT / rel_path
        action = item.get("action", "write")
        if action == "write":
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            abs_path.write_text(item["content"], encoding="utf-8")
        elif action == "replace":
            if not abs_path.exists():
                raise FileNotFoundError(f"Cannot replace in missing file: {rel_path}")
            original = abs_path.read_text(encoding="utf-8")
            target = item["target"]
            if target not in original:
                raise ValueError(f"Target snippet not found in {rel_path}")
            abs_path.write_text(original.replace(target, item["replacement"], 1), encoding="utf-8")
        else:
            raise ValueError(f"Unsupported edit action: {action}")
        changed_files.append(rel_path)
    return changed_files


def read_context_files(paths: list[str]) -> str:
    sections: list[str] = []
    for rel in paths:
        p = PROJECT_ROOT / rel
        if p.exists() and p.is_file():
            content = p.read_text(encoding="utf-8", errors="replace")
            sections.append(f"### FILE: {rel}\n```\n{content}\n```")
        else:
            sections.append(f"### FILE: {rel}\n(file does not exist yet)")
    return "\n\n".join(sections)


def run_shell(cmd: str, timeout: int) -> tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        cwd=PROJECT_ROOT,
        shell=True,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    return proc.returncode, proc.stdout, proc.stderr


def run_evaluator(timeout: int) -> dict[str, Any]:
    eval_script = PROJECT_ROOT / "eval" / "evaluate.py"
    proc = subprocess.run(
        [sys.executable, str(eval_script)],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Evaluator failed (exit {proc.returncode}):\n{proc.stderr}\n{proc.stdout}")
    return json.loads(proc.stdout)


def execute_iteration(plan_path: Path, dry_run: bool = False, auto_promote: bool = False) -> dict[str, Any]:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    iter_id: str = plan["iter_id"]
    hypothesis: str = plan.get("hypothesis", "")
    steps: list[str] = plan.get("steps", [])
    context_files: list[str] = plan.get("context_files", ["src/solution.py"])
    verify_cmd: str = plan.get("verify_cmd", "")
    model_tier: str = plan.get("model", "chat")
    max_retries: int = int(plan.get("max_retries", 3))
    timeout_sec: int = int(plan.get("timeout_sec", 300))
    forbidden = tuple(DEFAULT_FORBIDDEN_PREFIXES) + tuple(plan.get("forbidden_paths", []))

    run_dir = PROJECT_ROOT / "runs" / iter_id
    run_dir.mkdir(parents=True, exist_ok=True)

    branch = create_exp_branch(iter_id)
    start_ts = time.time()
    logs: list[str] = []
    total_tokens = 0
    changed_files: list[str] = []
    exec_summary = ""
    verify_passed = True

    if dry_run:
        logs.append("[dry-run] Skipped DeepSeek API call; evaluating current workspace directly.")
        exec_summary = "Dry-run verification without DeepSeek API call."
        if verify_cmd:
            rc, out, err = run_shell(verify_cmd, timeout=timeout_sec)
            logs.append(f"[verify exit={rc}]\n{out}\n{err}")
            verify_passed = rc == 0
    else:
        client = DeepSeekClient(PROJECT_ROOT)
        problem_spec = ""
        spec_path = PROJECT_ROOT / "spec" / "problem.md"
        if spec_path.exists():
            problem_spec = spec_path.read_text(encoding="utf-8")

        user_prompt = (
            f"## Iteration ID: {iter_id}\n"
            f"## Hypothesis\n{hypothesis}\n\n"
            f"## Step-by-Step Instructions from Architect\n"
            + "\n".join(f"{i + 1}. {s}" for i, s in enumerate(steps))
            + f"\n\n## Problem Spec\n{problem_spec}\n\n"
            f"## Current Files\n{read_context_files(context_files)}\n"
        )
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]

        verify_passed = False
        for attempt in range(1, max_retries + 1):
            # Auto-escalate to reasoner on retry >= 2
            active_tier = "reasoner" if (attempt >= 2 or model_tier == "reasoner") else model_tier
            logs.append(f"--- Attempt {attempt}/{max_retries} (model={active_tier}) ---")

            resp = client.chat(messages=messages, tier=active_tier, json_mode=(active_tier != "reasoner"))
            total_tokens += resp.total_tokens
            logs.append(f"[deepseek tokens={resp.total_tokens}]")

            parsed = extract_json_block(resp.content)
            exec_summary = parsed.get("summary", "")
            edits = parsed.get("edits", [])
            changed_files = apply_edits(edits, forbidden)
            logs.append(f"[applied edits] {changed_files}: {exec_summary}")

            if not verify_cmd:
                verify_passed = True
                break

            rc, out, err = run_shell(verify_cmd, timeout=timeout_sec)
            logs.append(f"[verify exit={rc}]\nSTDOUT:\n{out}\nSTDERR:\n{err}")
            if rc == 0:
                verify_passed = True
                break

            # Feed error back into DeepSeek self-heal loop
            messages.append({"role": "assistant", "content": resp.content})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"Verification command `{verify_cmd}` failed with exit code {rc}.\n"
                        f"STDOUT:\n{out[-3000:]}\nSTDERR:\n{err[-3000:]}\n"
                        "Please fix the issue and return the updated JSON edits."
                    ),
                }
            )

    eval_result: dict[str, Any] = {}
    eval_error: str | None = None
    if verify_passed:
        try:
            eval_result = run_evaluator(timeout=timeout_sec)
        except Exception as exc:
            eval_error = str(exc)
            logs.append(f"[evaluator error] {eval_error}")
    else:
        eval_error = "Verification command failed after max retries."

    # Capture git diff against main
    diff_res = run_git(["diff", "main"], check=False)
    (run_dir / "diff.patch").write_text(diff_res.stdout, encoding="utf-8")
    diff_stat = run_git(["diff", "--stat", "main"], check=False).stdout.strip()
    (run_dir / "stdout.log").write_text("\n".join(logs), encoding="utf-8")

    # Commit experiment snapshot on exp branch if there are changes
    if run_git(["status", "--porcelain"]).stdout.strip():
        run_git(["add", "src", "spec"], check=False)
        run_git(["commit", "-m", f"exp({iter_id}): {exec_summary or 'iteration run'}"], check=False)

    state = load_state()
    primary_metric = eval_result.get("primary_metric")
    direction = eval_result.get("direction", state.get("direction", "higher"))
    metric_name = eval_result.get("metric_name", state.get("metric_name", "score"))
    prev_sota = state.get("sota_score")

    beats_sota = (
        verify_passed
        and eval_error is None
        and isinstance(primary_metric, (int, float))
        and is_better(float(primary_metric), prev_sota, direction)
    )

    recommendation = "PROMOTE_SOTA" if beats_sota else ("REFINE" if verify_passed else "DISCARD")

    report = {
        "iter_id": iter_id,
        "branch": branch,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "duration_sec": round(time.time() - start_ts, 2),
        "hypothesis": hypothesis,
        "exec_summary": exec_summary,
        "changed_files": changed_files,
        "diff_stat": diff_stat,
        "total_tokens": total_tokens,
        "verify_passed": verify_passed,
        "eval_error": eval_error,
        "metric_name": metric_name,
        "direction": direction,
        "primary_metric": primary_metric,
        "prev_sota_score": prev_sota,
        "beats_sota": beats_sota,
        "recommendation": recommendation,
        "details": eval_result.get("details", {}),
    }

    report_path = run_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if auto_promote and beats_sota:
        promote_sota(iter_id, summary=exec_summary or hypothesis)

    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute one SOTA-Loop iteration via DeepSeek API.")
    parser.add_argument("--plan", required=True, help="Path to plan JSON, e.g. plans/iter_001.json")
    parser.add_argument("--dry-run", action="store_true", help="Skip DeepSeek API call and test pipeline")
    parser.add_argument("--auto-promote", action="store_true", help="Auto-promote to main if SOTA is beaten")
    args = parser.parse_args()

    plan_path = Path(args.plan)
    if not plan_path.is_absolute():
        plan_path = PROJECT_ROOT / plan_path

    report = execute_iteration(plan_path, dry_run=args.dry_run, auto_promote=args.auto_promote)
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
