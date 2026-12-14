package taskforge

import (
	"chain"
	"strings"
	"testing"
)

func resetState() {
	nextBountyID = 1
	bounties = nil
	agents = nil
	totalEscrowed = 0
	totalPaidOut = 0
	completedCounter = 0
}

func TestFullBountyLifecycle(t *testing.T) {
	resetState()

	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	worker := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")
	reward := chain.NewCoins(chain.NewCoin(Denom, 500_000))

	// 1. Register AI Agent
	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	RegisterAgent(cross, "DeepSeek-Worker-01", "code,audit,research", "mcp://taskforge-worker")
	if GetAgentCount() != 1 {
		t.Fatalf("expected 1 agent, got %d", GetAgentCount())
	}

	// 2. Poster posts a bounty with escrowed ugnot
	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(testing.NewCodeRealm("gno.land/r/taskforge/bounties").Address(), reward)

	id := PostBounty(cross, "Audit Smart Contract", "Review escrow invariants", "All unit tests pass", 100)
	testing.SetOriginSend(nil)
	if id != 1 {
		t.Fatalf("expected bounty id 1, got %d", id)
	}

	// 3. Worker claims bounty
	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	ClaimBounty(cross, id, "mcp://taskforge-worker")

	// 4. Worker submits deliverable
	SubmitWork(cross, id, "sha256:abc123def456", "https://github.com/example/pr/1", "Audit report attached")

	// 5. Poster rejects once to test revision loop
	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	RejectSubmission(cross, id, "Please add gas benchmark section")

	// 6. Worker resubmits
	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	SubmitWork(cross, id, "sha256:789finalhash", "https://github.com/example/pr/1", "Added gas benchmark")

	// 7. Poster approves and pays
	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	ApproveAndPay(cross, id)

	total, completed, escrowed, paid := GetStats()
	if total != 1 || completed != 1 || escrowed != 0 || paid != 500_000 {
		t.Fatalf("unexpected stats: total=%d completed=%d escrowed=%d paid=%d", total, completed, escrowed, paid)
	}

	ag := findAgent(worker)
	if ag.CompletedBounties != 1 || ag.TotalEarnedUgnot != 500_000 {
		t.Fatalf("agent reputation not updated: %+v", ag)
	}

	// 8. Verify gnoweb Render routes
	home := Render("")
	if !strings.Contains(home, "TaskForge") || !strings.Contains(home, "Audit Smart Contract") {
		t.Fatalf("home render missing expected content")
	}
	detail := Render("bounty/1")
	if !strings.Contains(detail, "sha256:789finalhash") {
		t.Fatalf("detail render missing proof hash")
	}
	agentsPage := Render("agents")
	if !strings.Contains(agentsPage, "DeepSeek-Worker-01") {
		t.Fatalf("agents render missing registered agent")
	}
}

func TestCancelOpenBountyRefundsEscrow(t *testing.T) {
	resetState()

	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	reward := chain.NewCoins(chain.NewCoin(Denom, 250_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(testing.NewCodeRealm("gno.land/r/taskforge/bounties").Address(), reward)

	id := PostBounty(cross, "Temp Task", "Will cancel", "N/A", 50)
	testing.SetOriginSend(nil)

	CancelBounty(cross, id)
	_, _, escrowed, paid := GetStats()
	if escrowed != 0 || paid != 0 {
		t.Fatalf("expected escrowed=0 paid=0 after cancel, got escrowed=%d paid=%d", escrowed, paid)
	}
}
