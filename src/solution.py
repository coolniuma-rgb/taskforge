from __future__ import annotations


def solve(n: int) -> int:
    """Baseline O(n) implementation (to be optimized in iterations)."""
    total = 0
    for i in range(1, n + 1):
        total += i
    return total
