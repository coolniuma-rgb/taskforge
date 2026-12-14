from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = PROJECT_ROOT / "state.json"
LOG_FILE = PROJECT_ROOT / "EXPERIMENT_LOG.md"


def run_git(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=PROJECT_ROOT,
        text=True,
        capture_output=True,
        check=check,
    )


def load_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {
            "sota_version": 0,
            "sota_tag": None,
            "sota_iter": None,
            "sota_score": None,
            "metric_name": "score",
            "direction": "higher",
            "history": [],
        }
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def save_state(state: dict[str, Any]) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def is_better(new_score: float, current_sota: float | None, direction: str) -> bool:
    if current_sota is None:
        return True
    if direction == "lower":
        return new_score < current_sota
    return new_score > current_sota


def append_experiment_log(
    iter_id: str,
    hypothesis: str,
    score: float | None,
    delta_str: str,
    decision: str,
    tag: str,
    notes: str,
) -> None:
    if not LOG_FILE.exists():
        header = (
            "# Experiment & SOTA Log\n\n"
            "| Time | Iter | Hypothesis | Score | Delta | Decision | SOTA Tag | Notes |\n"
            "| :--- | :--- | :--- | :---: | :---: | :---: | :--- | :--- |\n"
        )
        LOG_FILE.write_text(header, encoding="utf-8")

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    score_str = f"{score:.6g}" if isinstance(score, (int, float)) else "N/A"
    safe_hyp = hypothesis.replace("|", "\\|").replace("\n", " ")
    safe_notes = notes.replace("|", "\\|").replace("\n", " ")
    row = f"| {now} | `{iter_id}` | {safe_hyp} | {score_str} | {delta_str} | **{decision}** | {tag} | {safe_notes} |\n"
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(row)


def current_branch() -> str:
    res = run_git(["rev-parse", "--abbrev-ref", "HEAD"])
    return res.stdout.strip()


def ensure_clean_main() -> None:
    if current_branch() != "main":
        run_git(["checkout", "main"])


def create_exp_branch(iter_id: str) -> str:
    branch = f"exp/{iter_id}"
    ensure_clean_main()
    exists = run_git(["branch", "--list", branch]).stdout.strip()
    if exists:
        run_git(["checkout", branch])
    else:
        run_git(["checkout", "-b", branch])
    return branch


def promote_sota(iter_id: str, summary: str, force: bool = False) -> dict[str, Any]:
    report_path = PROJECT_ROOT / "runs" / iter_id / "report.json"
    if not report_path.exists():
        raise FileNotFoundError(f"Report not found: {report_path}")

    report = json.loads(report_path.read_text(encoding="utf-8"))
    score = report.get("primary_metric")
    if score is None:
        raise ValueError(f"Report {report_path} has no primary_metric.")

    state = load_state()
    direction = report.get("direction", state.get("direction", "higher"))
    metric_name = report.get("metric_name", state.get("metric_name", "score"))
    prev_score = state.get("sota_score")

    if not force and not is_better(score, prev_score, direction):
        raise RuntimeError(
            f"Score {score} does not beat current SOTA {prev_score} (direction={direction}). "
            "Use --force to override."
        )

    branch = f"exp/{iter_id}"
    # Commit any uncommitted changes on exp branch before merge
    if current_branch() == branch:
        status = run_git(["status", "--porcelain"]).stdout.strip()
        if status:
            run_git(["add", "src", "spec"])
            run_git(["commit", "-m", f"exp({iter_id}): snapshot before promote"], check=False)

    run_git(["checkout", "main"])
    run_git(["merge", "--no-ff", branch, "-m", f"sota: promote {iter_id} ({metric_name}={score})"])

    new_version = int(state.get("sota_version", 0)) + 1
    tag_name = f"sota-v{new_version}-{iter_id}"

    delta_str = "baseline" if prev_score is None else f"{score - prev_score:+.6g}"
    state["sota_version"] = new_version
    state["sota_tag"] = tag_name
    state["sota_iter"] = iter_id
    state["sota_score"] = score
    state["metric_name"] = metric_name
    state["direction"] = direction
    state["history"].append(
        {
            "iter": iter_id,
            "score": score,
            "decision": "PROMOTE_SOTA",
            "tag": tag_name,
            "summary": summary,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
    )
    save_state(state)

    hypothesis = report.get("hypothesis", "")
    append_experiment_log(
        iter_id=iter_id,
        hypothesis=hypothesis,
        score=score,
        delta_str=delta_str,
        decision="PROMOTE_SOTA",
        tag=f"`{tag_name}`",
        notes=summary,
    )

    run_git(["add", "state.json", "EXPERIMENT_LOG.md"])
    run_git(["commit", "-m", f"chore(sota): record {tag_name} ({metric_name}={score})"])
    run_git(["tag", "-a", tag_name, "-m", f"SOTA v{new_version} ({iter_id}): {metric_name}={score} | {summary}"])

    return state


def discard_exp(iter_id: str, reason: str, delete_branch: bool = False) -> dict[str, Any]:
    report_path = PROJECT_ROOT / "runs" / iter_id / "report.json"
    score = None
    hypothesis = ""
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        score = report.get("primary_metric")
        hypothesis = report.get("hypothesis", "")

    state = load_state()
    prev_score = state.get("sota_score")
    delta_str = "N/A"
    if isinstance(score, (int, float)) and isinstance(prev_score, (int, float)):
        delta_str = f"{score - prev_score:+.6g}"

    # Discard dirty tracked changes on exp branch before returning to main
    run_git(["checkout", "--", "."], check=False)
    run_git(["checkout", "main"])
    if delete_branch:
        run_git(["branch", "-D", f"exp/{iter_id}"], check=False)

    state["history"].append(
        {
            "iter": iter_id,
            "score": score,
            "decision": "DISCARD",
            "tag": None,
            "summary": reason,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
        }
    )
    save_state(state)
    append_experiment_log(
        iter_id=iter_id,
        hypothesis=hypothesis,
        score=score,
        delta_str=delta_str,
        decision="DISCARD",
        tag="-",
        notes=reason,
    )
    run_git(["add", "state.json", "EXPERIMENT_LOG.md"])
    run_git(["commit", "-m", f"chore(exp): discard {iter_id} - {reason}"])
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage SOTA versions and Git branches.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Show current SOTA state")

    p_promote = sub.add_parser("promote", help="Promote an experiment branch to main SOTA")
    p_promote.add_argument("--iter", required=True, help="Iteration ID, e.g. iter_001")
    p_promote.add_argument("--summary", required=True, help="Short summary of what improved")
    p_promote.add_argument("--force", action="store_true", help="Promote even if metric is not strictly better")

    p_discard = sub.add_parser("discard", help="Discard an experiment and return to main")
    p_discard.add_argument("--iter", required=True, help="Iteration ID, e.g. iter_001")
    p_discard.add_argument("--reason", required=True, help="Why this experiment was discarded")
    p_discard.add_argument("--delete-branch", action="store_true", help="Delete the exp branch")

    args = parser.parse_args()
    if args.cmd == "status":
        print(json.dumps(load_state(), indent=2, ensure_ascii=False))
    elif args.cmd == "promote":
        state = promote_sota(args.iter, args.summary, force=args.force)
        print(f"Promoted {args.iter} -> {state['sota_tag']} ({state['metric_name']}={state['sota_score']})")
    elif args.cmd == "discard":
        discard_exp(args.iter, args.reason, delete_branch=args.delete_branch)
        print(f"Discarded {args.iter} and returned to main.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[sota_manager error] {exc}", file=sys.stderr)
        sys.exit(1)
