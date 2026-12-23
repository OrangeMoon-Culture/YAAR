"""BLE event-level estimates. No RF measurements. Run from the project root."""
import math
import numpy as np
from consumption import PROFILES, OUT, table, publish


def trial(name, other, others, losses=0.20, n=4096, seed=2077, horizon=30):
    # One packet on the scanner's current channel out of the three advertising channels.
    # Unslotted ALOHA vulnerable window 2*376 us. Independent radios, no capture,
    # no co-channel Wi-Fi model. Hybrid crowd: half beacons, half 180-ms advertisers.
    gen = np.random.default_rng(seed)
    local, scan, window = PROFILES[name]
    adv = PROFILES[other][0]
    offered = others * (0.5 / 645 + 0.5 / 185)
    good = (1 - losses) * math.exp(-2 * 0.376 * offered) * (1 - 2.1 / (local + 5))
    phase = gen.uniform(0, scan, n)
    t = gen.uniform(0, adv + 5, n)
    first = np.full(n, np.inf)
    count = np.zeros(n, dtype=int)
    early = np.zeros(n, dtype=int)
    while t.min() < horizon * 1000:
        hit = (
            (((phase + t) % scan) < (window - 0.376))
            & (t <= horizon * 1000)
            & (gen.random(n) < good)
        )
        early += hit & (t <= 6000)
        count += hit
        first = np.where(hit, np.minimum(first, t / 1000), first)
        t += adv + gen.random(n) * 10
    pct = lambda b: round(np.mean(b) * 100, 2)
    ordered = np.sort(first)

    def q(p):
        val = ordered[math.ceil(n * p) - 1]
        return round(float(val), 3) if math.isfinite(val) else f">{horizon}"

    return [
        name,
        other,
        others,
        q(0.50),
        q(0.95),
        pct(first <= 5),
        pct(first <= 10),
        pct(count > 0),
        pct(early >= 3),
    ]


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    rows = [
        trial(a, b, n)
        for a, b in [
            ("economy", "beacon"),
            ("rest", "beacon"),
            ("radar", "beacon"),
            ("radar", "radar"),
            ("focus", "focus"),
            ("sync", "sync"),
            ("team", "team"),
        ]
        for n in [0, 49, 245, 799, 1599]
    ]
    table(
        "discovery.csv",
        "listener,advertiser,other_nodes,p50_s,p95_s,first_by_5s_pct,first_by_10s_pct,first_by_30s_pct,at_least_3_by_6s_pct",
        rows,
    )
    power = publish()
    for row in rows:
        if row[2] in (0, 245, 799):
            print(*row)
    for row in power:
        print(*row)
    # Reproducible checks for the chosen schedule (not a delivery guarantee).
    assert trial("radar", "radar", 245)[6] >= 95
    assert trial("focus", "focus", 245)[-1] > 99
