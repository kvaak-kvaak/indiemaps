"""Review badges from the review dump's star counts (decision D7).

The badge is the one-sided 95% Wilson lower bound on the share of
excellent and very good reviews. Only the badge is published: no
percentage, review count or dump id (D4). Both Kartat apps apply the
same thresholds; tests/test_badges.py holds the shared cases.
"""
import math

Z = 1.6448536269514722  # one-sided 95%
HIGHLY, RECOMMENDED, OKAY = 'highly_recommended', 'recommended', 'okay'
THRESHOLDS = ((0.90, HIGHLY), (0.80, RECOMMENDED), (0.65, OKAY))


def wilson_lower(pos, n, z=Z):
    """Lower bound of the positive share pos/n; 0 when there are no reviews."""
    if n <= 0:
        return 0.0
    p = pos / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def from_bound(bound):
    """Badge for an already computed bound (0-1), or None."""
    if bound is None or not math.isfinite(bound):
        return None
    for threshold, name in THRESHOLDS:
        if bound >= threshold:
            return name
    return None


def badge(stars):
    """Badge from counts of excellent, very good, average, poor, terrible."""
    if stars is None or len(stars) < 5:
        return None
    n = sum(stars[:5])
    if n <= 0:
        return None
    return from_bound(wilson_lower(stars[0] + stars[1], n))
