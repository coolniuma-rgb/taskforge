package taskforge

import (
	"chain"
	"chain/banker"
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

func TestFullBountyLifecycle(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	worker := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")
	reward := chain.NewCoins(chain.NewCoin(Denom, 500_000))

	// 1. Register AI Agent
	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	RegisterAgent(cross(cur), "DeepSeek-Worker-01", "code,audit,research", "mcp://taskforge-worker")
	if GetAgentCount() != 1 {
		t.Fatalf("expected 1 agent, got %d", GetAgentCount())
	}

	// 2. Poster posts a bounty with escrowed ugnot
	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)

	id := PostBounty(cross(cur), "Audit Smart Contract", "Review escrow invariants", "All unit tests pass", 100)
	testing.SetOriginSend(nil)
	if id != 1 {
		t.Fatalf("expected bounty id 1, got %d", id)
	}

	// 3. Worker claims bounty
	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	ClaimBounty(cross(cur), id, "mcp://taskforge-worker")

	// 4. Worker submits deliverable
	SubmitWork(cross(cur), id, "sha256:abc123def456", "https://github.com/example/pr/1", "Audit report attached")

	// 5. Poster rejects once to test revision loop
	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	RejectSubmission(cross(cur), id, "Please add gas benchmark section")

	// 6. Worker resubmits
	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	SubmitWork(cross(cur), id, "sha256:789finalhash", "https://github.com/example/pr/1", "Added gas benchmark")

	// 7. Poster approves and pays
	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	ApproveAndPay(cross(cur), id)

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
	helpPage := Render("help")
	if !strings.Contains(helpPage, "TaskForge Quick-Start Guide") {
		t.Fatalf("help render missing expected content")
	}
}

func TestCancelOpenBountyRefundsEscrow(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	reward := chain.NewCoins(chain.NewCoin(Denom, 250_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)

	id := PostBounty(cross(cur), "Temp Task", "Will cancel", "N/A", 50)
	testing.SetOriginSend(nil)

	CancelBounty(cross(cur), id)
	_, _, escrowed, paid := GetStats()
	if escrowed != 0 || paid != 0 {
		t.Fatalf("expected escrowed=0 paid=0 after cancel, got escrowed=%d paid=%d", escrowed, paid)
	}
}

func TestSecurityGuardrails(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	attacker := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")
	reward := chain.NewCoins(chain.NewCoin(Denom, 100_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)

	id := PostBounty(cross(cur), "Protected Task", "Security test", "Only poster cancels", 50)
	testing.SetOriginSend(nil)

	// Poster cannot claim own bounty (use Gno's revive for cross-realm panics)
	if r := revive(func() {
		ClaimBounty(cross(cur), id, "mcp://self")
	}); r == nil {
		t.Fatalf("expected panic when poster claims own bounty")
	}

	// Attacker cannot cancel poster's bounty
	testing.SetOriginCaller(attacker)
	testing.SetRealm(testing.NewUserRealm(attacker))
	if r := revive(func() {
		CancelBounty(cross(cur), id)
	}); r == nil {
		t.Fatalf("expected panic when non-poster tries to cancel bounty")
	}
}

func TestTopUpBountyAccountingAndPayout(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	worker := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")
	supporter := address("g1w4ek2u33ta047am7z2l4m2xg8g7g0z9g6f7h0g")

	reward := chain.NewCoins(chain.NewCoin(Denom, 300_000))
	base := chain.NewCoins(chain.NewCoin(Denom, 300_000))
	topUp := chain.NewCoins(chain.NewCoin(Denom, 200_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)

	id := PostBounty(cross(cur), "TopUp Task", "Escrow grows", "Escrow grows", 100)
	testing.SetOriginSend(nil)
	if id != 1 {
		t.Fatalf("expected id 1, got %d", id)
	}

	// Supporter tops up while OPEN
	testing.SetOriginCaller(supporter)
	testing.SetRealm(testing.NewUserRealm(supporter))
	testing.SetOriginSend(topUp)
	testing.IssueCoins(pkgAddr, topUp)
	TopUpBounty(cross(cur), id)
	testing.SetOriginSend(nil)

	// Worker claims, submits, gets paid the topped-up amount
	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	ClaimBounty(cross(cur), id, "mcp://worker")

	// Poster tops up again while CLAIMED
	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(topUp)
	testing.IssueCoins(pkgAddr, topUp)
	TopUpBounty(cross(cur), id)
	testing.SetOriginSend(nil)

	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	SubmitWork(cross(cur), id, "sha256:topup-proof", "https://example.com/topup", "ok")

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	ApproveAndPay(cross(cur), id)

	b := findBounty(id)
	if b.RewardUgnot != 700_000 {
		t.Fatalf("expected reward 700000 after top ups, got %d", b.RewardUgnot)
	}

	_, completed, escrowed, paid := GetStats()
	if completed != 1 || escrowed != 0 || paid != 700_000 {
		t.Fatalf("unexpected stats: completed=%d escrowed=%d paid=%d", completed, escrowed, paid)
	}

	// Package escrow balance should net out to zero after full payout
	bal := banker.NewReadonlyBanker().GetCoins(pkgAddr)
	if bal.AmountOf(Denom) != 0 {
		t.Fatalf("expected package balance 0 after payout, got %d", bal.AmountOf(Denom))
	}

	_ = base
}

func TestReleaseClaimAllowsReClaim(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	workerA := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")
	workerB := address("g1w4ek2u33ta047am7z2l4m2xg8g7g0z9g6f7h0g")
	reward := chain.NewCoins(chain.NewCoin(Denom, 150_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)

	id := PostBounty(cross(cur), "Release Race", "Release test", "Hand-off allowed", 100)
	testing.SetOriginSend(nil)

	testing.SetOriginCaller(workerA)
	testing.SetRealm(testing.NewUserRealm(workerA))
	ClaimBounty(cross(cur), id, "mcp://worker-a")

	b := findBounty(id)
	if b.Status != StatusClaimed || b.Worker != workerA {
		t.Fatalf("expected worker A assigned, got status=%s worker=%s", b.Status, b.Worker.String())
	}

	// Worker A releases claim
	ReleaseClaim(cross(cur), id)
	if b.Status != StatusOpen || b.Worker != "" || b.AgentURI != "" {
		t.Fatalf("expected bounty back to OPEN with cleared worker, got status=%s worker=%s", b.Status, b.Worker.String())
	}

	// Worker B can now claim
	testing.SetOriginCaller(workerB)
	testing.SetRealm(testing.NewUserRealm(workerB))
	ClaimBounty(cross(cur), id, "mcp://worker-b")
	if b.Status != StatusClaimed || b.Worker != workerB {
		t.Fatalf("expected worker B assigned after release, got status=%s worker=%s", b.Status, b.Worker.String())
	}

	// Only assigned worker can release: worker A (no longer assigned) must panic
	testing.SetOriginCaller(workerA)
	testing.SetRealm(testing.NewUserRealm(workerA))
	if r := revive(func() {
		ReleaseClaim(cross(cur), id)
	}); r == nil {
		t.Fatalf("expected panic when non-assigned worker releases claim")
	}
}

func TestCancelExpiredClaimedBounty(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	worker := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")
	reward := chain.NewCoins(chain.NewCoin(Denom, 120_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)

	id := PostBounty(cross(cur), "Expiring Task", "Will expire", "N/A", 10)
	testing.SetOriginSend(nil)

	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	ClaimBounty(cross(cur), id, "mcp://worker")

	b := findBounty(id)
	deadline := b.DeadlineHeight

	// Advance past the deadline
	testing.SkipHeights(deadline + 5)

	// Cannot cancel if still within deadline: already past it here, so cancel succeeds
	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	CancelBounty(cross(cur), id)

	if b.Status != StatusCancelled {
		t.Fatalf("expected CANCELLED, got %s", b.Status)
	}

	_, _, escrowed, _ := GetStats()
	if escrowed != 0 {
		t.Fatalf("expected escrowed 0 after cancel, got %d", escrowed)
	}
}

func TestUnauthorizedActionsPanic(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	worker := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")
	attacker := address("g1w4ek2u33ta047am7z2l4m2xg8g7g0z9g6f7h0g")
	reward := chain.NewCoins(chain.NewCoin(Denom, 100_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)

	id := PostBounty(cross(cur), "Guarded Task", "Auth tests", "N/A", 100)
	testing.SetOriginSend(nil)

	// Attacker cannot submit work on an OPEN bounty
	testing.SetOriginCaller(attacker)
	testing.SetRealm(testing.NewUserRealm(attacker))
	if r := revive(func() {
		SubmitWork(cross(cur), id, "sha256:attacker", "https://evil", "evil")
	}); r == nil {
		t.Fatalf("expected panic when attacker submits work on open bounty")
	}

	// Worker claims and submits
	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	ClaimBounty(cross(cur), id, "mcp://worker")
	SubmitWork(cross(cur), id, "sha256:real", "https://example.com", "done")

	// Attacker cannot approve and pay
	testing.SetOriginCaller(attacker)
	testing.SetRealm(testing.NewUserRealm(attacker))
	if r := revive(func() {
		ApproveAndPay(cross(cur), id)
	}); r == nil {
		t.Fatalf("expected panic when attacker approves payment")
	}

	// Attacker cannot reject submission
	if r := revive(func() {
		RejectSubmission(cross(cur), id, "nope")
	}); r == nil {
		t.Fatalf("expected panic when attacker rejects submission")
	}

	// Attacker cannot top up a nonexistent bounty
	testing.SetOriginSend(chain.NewCoins(chain.NewCoin(Denom, 10_000)))
	testing.IssueCoins(pkgAddr, chain.NewCoins(chain.NewCoin(Denom, 10_000)))
	if r := revive(func() {
		TopUpBounty(cross(cur), 9999)
	}); r == nil {
		t.Fatalf("expected panic when topping up nonexistent bounty")
	}
	testing.SetOriginSend(nil)
}

func TestInvalidPostBountyInputs(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	reward := chain.NewCoins(chain.NewCoin(Denom, 100_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)

	// Empty title
	if r := revive(func() {
		PostBounty(cross(cur), "   ", "desc", "crit", 10)
	}); r == nil {
		t.Fatalf("expected panic for empty title")
	}

	// Zero reward
	testing.SetOriginSend(nil)
	if r := revive(func() {
		PostBounty(cross(cur), "Valid Title", "desc", "crit", 10)
	}); r == nil {
		t.Fatalf("expected panic for zero reward")
	}

	// Non-positive duration
	testing.SetOriginSend(reward)
	if r := revive(func() {
		PostBounty(cross(cur), "Valid Title", "desc", "crit", 0)
	}); r == nil {
		t.Fatalf("expected panic for zero duration")
	}
	if r := revive(func() {
		PostBounty(cross(cur), "Valid Title", "desc", "crit", -5)
	}); r == nil {
		t.Fatalf("expected panic for negative duration")
	}
	testing.SetOriginSend(nil)

	if GetBountyCount() != 0 {
		t.Fatalf("expected no bounties created, got %d", GetBountyCount())
	}
}

func TestRenderStatusFilters(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	worker := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")
	reward := chain.NewCoins(chain.NewCoin(Denom, 100_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)

	openID := PostBounty(cross(cur), "Open Task", "open", "ok", 100)
	testing.SetOriginSend(nil)

	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)
	completedID := PostBounty(cross(cur), "Completed Task", "done", "ok", 100)
	testing.SetOriginSend(nil)

	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	ClaimBounty(cross(cur), completedID, "mcp://worker")
	SubmitWork(cross(cur), completedID, "sha256:done", "https://example.com/done", "done")

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	ApproveAndPay(cross(cur), completedID)

	// Filter links present on home
	home := Render("")
	if !strings.Contains(home, "status/OPEN") || !strings.Contains(home, "status/CLAIMED") || !strings.Contains(home, "status/COMPLETED") {
		t.Fatalf("home missing status filter links")
	}

	// OPEN filter shows open bounty, not completed
	openPage := Render("status/OPEN")
	if !strings.Contains(openPage, "Open Task") {
		t.Fatalf("status/OPEN missing open bounty")
	}
	if strings.Contains(openPage, "Completed Task") {
		t.Fatalf("status/OPEN should not contain completed bounty")
	}

	// COMPLETED filter shows completed bounty, not open
	completedPage := Render("status/COMPLETED")
	if !strings.Contains(completedPage, "Completed Task") {
		t.Fatalf("status/COMPLETED missing completed bounty")
	}
	if strings.Contains(completedPage, "Open Task") {
		t.Fatalf("status/COMPLETED should not contain open bounty")
	}

	// Invalid status filter should render an error message
	invalid := Render("status/NOPE")
	if !strings.Contains(invalid, "Unknown status filter") {
		t.Fatalf("expected unknown status filter message")
	}

	_ = openID
}

func TestBountyCommentsAndOpenIDs(cur realm, t *testing.T) {
	defer resetState()

	pkgAddr := chain.PackageAddress("gno.land/r/g16vny0uvtqrj6me4hxstuteqwyn4snye8hfe7l4/taskforge")
	poster := address("g1jg8mtutu9khhfwc4nxmuhcpftf0pajdhfvsqf5")
	worker := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")
	commenter := address("g1w4ek2u33ta047am7z2l4m2xg8g7g0z9g6f7h0g")
	reward := chain.NewCoins(chain.NewCoin(Denom, 100_000))

	testing.SetOriginCaller(poster)
	testing.SetRealm(testing.NewUserRealm(poster))
	testing.SetOriginSend(reward)
	testing.IssueCoins(pkgAddr, reward)
	id := PostBounty(cross(cur), "Commentable Task", "Discussion target", "ok", 100)
	testing.SetOriginSend(nil)

	// Initially exactly one open bounty ID
	openIDs := GetOpenBountyIDs()
	if len(openIDs) != 1 || openIDs[0] != id {
		t.Fatalf("expected open ids [%d], got %v", id, openIDs)
	}

	// Empty comment must panic
	testing.SetOriginCaller(commenter)
	testing.SetRealm(testing.NewUserRealm(commenter))
	if r := revive(func() {
		AddComment(cross(cur), id, "   ")
	}); r == nil {
		t.Fatalf("expected panic for empty comment body")
	}

	// Missing bounty must panic
	if r := revive(func() {
		AddComment(cross(cur), 9999, "hello")
	}); r == nil {
		t.Fatalf("expected panic for comment on missing bounty")
	}

	// Valid comment is appended with author + height
	AddComment(cross(cur), id, "When is the deadline exactly?")
	b := findBounty(id)
	if len(b.Comments) != 1 {
		t.Fatalf("expected 1 comment, got %d", len(b.Comments))
	}
	if b.Comments[0].Author != commenter {
		t.Fatalf("expected comment author %s, got %s", commenter.String(), b.Comments[0].Author.String())
	}
	if b.Comments[0].Body != "When is the deadline exactly?" {
		t.Fatalf("unexpected comment body: %s", b.Comments[0].Body)
	}

	// Detail render shows the comment
	detail := Render("bounty/1")
	if !strings.Contains(detail, "Discussion") || !strings.Contains(detail, "When is the deadline exactly?") {
		t.Fatalf("bounty detail render missing comment content")
	}

	// Claiming removes the bounty from open IDs
	testing.SetOriginCaller(worker)
	testing.SetRealm(testing.NewUserRealm(worker))
	ClaimBounty(cross(cur), id, "mcp://worker")
	if ids := GetOpenBountyIDs(); len(ids) != 0 {
		t.Fatalf("expected no open ids after claim, got %v", ids)
	}
}

func TestAgentProfileUpdate(cur realm, t *testing.T) {
	defer resetState()

	agent := address("g1us8428u2a5satrlxzagqqa5m6vmuze025anjlj")

	testing.SetOriginCaller(agent)
	testing.SetRealm(testing.NewUserRealm(agent))
	RegisterAgent(cross(cur), "First Agent Name", "code,audit", "mcp://old-endpoint")

	if GetAgentCount() != 1 {
		t.Fatalf("expected 1 agent after first registration, got %d", GetAgentCount())
	}

	// Second registration updates in place without a duplicate
	RegisterAgent(cross(cur), "Updated Agent Name", "code,audit,research", "mcp://new-endpoint")
	if GetAgentCount() != 1 {
		t.Fatalf("expected 1 agent after update, got %d", GetAgentCount())
	}

	ag := findAgent(agent)
	if ag == nil {
		t.Fatalf("expected agent profile to exist")
	}
	if ag.Name != "Updated Agent Name" {
		t.Fatalf("expected updated name, got %s", ag.Name)
	}
	if ag.Capabilities != "code,audit,research" {
		t.Fatalf("expected updated capabilities, got %s", ag.Capabilities)
	}
	if ag.Endpoint != "mcp://new-endpoint" {
		t.Fatalf("expected updated endpoint, got %s", ag.Endpoint)
	}
}
