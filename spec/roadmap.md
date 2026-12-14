# TaskForge 4-Day Sprint Roadmap (Gnome Tavern Hackathon)

## Day 1 (Dec 14 — TODAY): Core Realm + Local `gno test` + Testnet Deploy
- [x] Architecture & SOTA-Loop configuration
- [ ] Install Go + `gno` / `gnokey` CLI locally
- [ ] Pass 100% of `gno test -v .` in `src/r/taskforge` (escrow, auth, expiry, render)
- [ ] Create `gnokey` wallet, claim Testnet GNOT from `https://faucet.gno.land`
- [ ] Deploy `taskforge` to Testnet (`onyx-1`) & record tx hash in `spec/deployment.json`
- [ ] Submit initial BUIDL on DoraHacks so wallet enters the Dec 16 free Mainnet GNOT batch

## Day 2 (Dec 15): AI Agent Worker + `gnoweb` Polish + SOTA-Loop Hardening
- [ ] Run DeepSeek-powered `agent_cli/worker.py` end-to-end against Testnet realm
- [ ] Execute real Testnet lifecycle transactions (Post -> RegisterAgent -> Claim -> Submit -> ApproveAndPay)
- [ ] Polish `Render(path)` Markdown UI & add edge-case tests via SOTA-Loop

## Day 3 (Dec 16–17): Mainnet Deploy + Demo Video
- [ ] Receive official Mainnet GNOT (Dec 16 21:00 UTC+8)
- [ ] Deploy final audited `taskforge` to Mainnet (`gnoland-1`) with the SAME key
- [ ] Run live Demo on Mainnet + record 2–3 min Demo Video
- [ ] Update DoraHacks BUIDL Details top lines with Mainnet deployment link & realm path

## Day 4 (Before Dec 18 09:00 UTC+8): Final Audit & Submission Check
- [ ] Verify public GitHub repo, README, Demo Video, and live Mainnet `gnoweb` URL
