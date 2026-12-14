# Experiment & SOTA Log

| Time | Iter | Hypothesis | Score | Delta | Decision | SOTA Tag | Notes |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | :--- |
| 2026-12-14 14:13 | `iter_001` | Verify baseline pipeline and establish initial SOTA score. | 99.999 | baseline | **PROMOTE_SOTA** | `sota-v1-iter_001` | Baseline dry-run verification |
| 2026-12-14 16:06 | `iter_002` | Add TopUpBounty crowdfunding escrow, category/status filtering routes in gnoweb Render(), and comprehensive edge-case tests to raise Technical Quality & User Appeal SOTA score. | 83 | +12 | **PROMOTE_SOTA** | `sota-v2-iter_002` | Added TopUpBounty, ReleaseClaim, gnoweb status filters, and 6 new edge-case tests (9/9 PASS) |
| 2026-12-14 16:13 | `iter_003` | Add on-chain bounty discussion comments (AddComment), composable GetOpenBountyIDs() query helper for other realms and gnomcp agents, and 2 additional unit tests to reach 11 passing GnoVM tests and max out local SOTA score (85.0). | 85 | +2 | **PROMOTE_SOTA** | `sota-v3-iter_003` | Added on-chain bounty discussion comments (Comment struct, Comments field, AddComment with author/height and CommentAdded event), exported GetOpenBountyIDs for realm/agent queries, rendered the Comments section plus AddComment/TopUpBounty gnokey examples, and added two new tests (comments/open IDs and agent profile update) while keeping the existing 9 tests intact. |
