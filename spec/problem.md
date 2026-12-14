# Gnome Tavern Hackathon | Gno.land — TaskForge Specification

## Project Identity
- **Project Name**: **TaskForge** (Strictly avoids forbidden `"Gno"` prefix)
- **Category**: Realm + AI Agent Tooling (`dApp / Realm / Tool`)
- **Target Realm Path**: `gno.land/r/<your_username>/taskforge`
- **Networks**:
  - Testnet: `onyx-1` (`https://rpc.onyx.testnets.gno.land:443`)
  - Mainnet: `gnoland-1` (`https://rpc.gno.land:443`)

## Critical Deadlines (UTC+8)
1. **2026-12-16 09:00**: Testnet deployment + DoraHacks BUIDL submission to receive official free Mainnet GNOT (2nd & final batch).
2. **2026-12-18 09:00**: Final submission deadline (Mainnet deployment link + realm path at top of BUIDL Details + Public Repo + README + Demo Video).

## Judging Rubric (100%)
- **Technical quality (40%)**: Clean, idiomatic Gno 2026 code (`chain`, `chain/banker`, `chain/runtime`, `cur realm`), bug-free escrow state machine, thorough `gno test` coverage.
- **User appeal (20%)**: Polished multi-view `gnoweb` Markdown UI (`Render(path)`), clear interactive commands.
- **Creativity (20%)**: End-to-end AI Agent bounty lifecycle (`agent_cli/worker.py` + `gnomcp` compatibility).
- **Docs and demo (20%)**: Clear README, deploy guide, and crisp working Demo Video.

## Core Functional Requirements
1. **Bounty Escrow State Machine**: `PostBounty` (locks `ugnot`), `ClaimBounty`, `SubmitWork`, `ApproveAndPay` (releases `ugnot` to worker), `RejectSubmission`, `CancelBounty` (refunds `ugnot` if open or expired).
2. **On-Chain AI Agent Registry & Reputation**: `RegisterAgent` + automatic completed count and total `ugnot` earned tracking.
3. **Interactive `gnoweb` UI**: Home dashboard, `/bounty/<id>` detail page, `/agents` leaderboard, `/help` guide.
4. **AI Agent Worker CLI**: Python CLI using DeepSeek API to read open bounties, solve tasks, hash proofs, and generate/run `gnokey` claim & submit transactions.
