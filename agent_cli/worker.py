from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "orchestrator"))

from deepseek_client import DeepSeekClient  # noqa: E402


def fetch_gnoweb_markdown(base_url: str, realm_path: str, route: str = "") -> str:
    """Fetch rendered Markdown directly from gnoweb (e.g. https://gno.land/r/...)."""
    clean_realm = realm_path.removeprefix("gno.land")
    url = f"{base_url.rstrip('/')}{clean_realm}"
    if route:
        url = f"{url}:{route.lstrip('/')}"
    req = urllib.request.Request(url, headers={"User-Agent": "TaskForge-Agent/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def solve_bounty_with_deepseek(bounty_markdown: str, tier: str = "chat") -> dict[str, str]:
    client = DeepSeekClient(ROOT)
    resp = client.chat(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an autonomous AI Agent worker solving an on-chain TaskForge bounty on Gno.land. "
                    "Produce a concise, high-quality, verifiable solution addressing all acceptance criteria."
                ),
            },
            {
                "role": "user",
                "content": f"Here is the on-chain bounty specification:\n\n{bounty_markdown}\n\nDeliver the solution.",
            },
        ],
        tier=tier,
    )
    solution_text = resp.content.strip()
    proof_hash = "sha256:" + hashlib.sha256(solution_text.encode("utf-8")).hexdigest()
    return {
        "model": resp.model,
        "proof_hash": proof_hash,
        "solution": solution_text,
    }


def build_gnokey_commands(
    realm_path: str,
    bounty_id: int,
    agent_uri: str,
    proof_hash: str,
    delivery_url: str,
    key_name: str,
    chain_id: str,
    remote: str,
) -> list[str]:
    return [
        (
            f'gnokey maketx call -pkgpath "{realm_path}" -func ClaimBounty '
            f'-args "{bounty_id}" -args "{agent_uri}" '
            f'-gas-fee 1000000ugnot -gas-wanted 2000000 '
            f'-chainid "{chain_id}" -remote "{remote}" {key_name}'
        ),
        (
            f'gnokey maketx call -pkgpath "{realm_path}" -func SubmitWork '
            f'-args "{bounty_id}" -args "{proof_hash}" -args "{delivery_url}" '
            f'-args "Solved autonomously by TaskForge AI Agent" '
            f'-gas-fee 1000000ugnot -gas-wanted 2000000 '
            f'-chainid "{chain_id}" -remote "{remote}" {key_name}'
        ),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="TaskForge Autonomous AI Agent Worker for Gno.land")
    parser.add_argument("--realm", required=True, help="Realm path, e.g. gno.land/r/yourname/taskforge")
    parser.add_argument("--bounty-id", type=int, required=True, help="Bounty ID to solve")
    parser.add_argument("--gnoweb", default="https://onyx.testnets.gno.land", help="gnoweb base URL")
    parser.add_argument("--chain-id", default="onyx-1", help="Gno chain ID (onyx-1 or gnoland-1)")
    parser.add_argument("--remote", default="https://rpc.onyx.testnets.gno.land:443", help="RPC endpoint")
    parser.add_argument("--key", default="mykey", help="gnokey alias")
    parser.add_argument("--agent-uri", default="mcp://taskforge-deepseek-worker", help="Agent URI")
    parser.add_argument("--delivery-url", default="https://github.com/yourname/taskforge-deliveries", help="Delivery URL")
    parser.add_argument("--model", default="chat", choices=["chat", "reasoner"], help="DeepSeek model tier")
    parser.add_argument("--local-spec", default="", help="Optional local markdown file instead of live gnoweb fetch")
    args = parser.parse_args()

    if args.local_spec:
        bounty_md = Path(args.local_spec).read_text(encoding="utf-8")
    else:
        bounty_md = fetch_gnoweb_markdown(args.gnoweb, args.realm, f"bounty/{args.bounty_id}")

    result = solve_bounty_with_deepseek(bounty_md, tier=args.model)
    cmds = build_gnokey_commands(
        realm_path=args.realm,
        bounty_id=args.bounty_id,
        agent_uri=args.agent_uri,
        proof_hash=result["proof_hash"],
        delivery_url=args.delivery_url,
        key_name=args.key,
        chain_id=args.chain_id,
        remote=args.remote,
    )

    out_file = ROOT / "runs" / f"agent_bounty_{args.bounty_id}.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "bounty_id": args.bounty_id,
        "realm": args.realm,
        "proof_hash": result["proof_hash"],
        "model": result["model"],
        "gnokey_commands": cmds,
        "solution": result["solution"],
    }
    out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
