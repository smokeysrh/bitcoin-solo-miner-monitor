"""Plausible, self-contained network data for demo mode (no internet, no node needed)."""

from __future__ import annotations

import hashlib
import math
import time
from typing import ClassVar

from bsmm.sources.base import (
    BlockInfo,
    ConnectionTest,
    DataSource,
    NetworkHistory,
    NetworkSnapshot,
    NodeStatus,
    PoolStatus,
    PoolWorker,
)
from bsmm.sources.mempool_space import SOLO_POOLS, SoloPool

BASE_HEIGHT = 972_175
DIFFICULTY = 140_577_680_051_919.6
NET_HASHRATE = 1.0325e21
EX_ADDR = "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"
_T0 = time.time()
SECONDS_PER_DAY = 86_400
BLOCKS_PER_DAY = 144
DAYS_PER_YEAR = 365
#: The demo network grows by half a year over year, so older history is lower and today's value is the live one.
DEMO_ANNUAL_GROWTH = 1.5
DIFFICULTY_PERIOD_DAYS = 14  # 2016 blocks at about ten minutes each
DEMO_LAST_ADJUSTMENT_DAYS_AGO = 3
#: (days ago, index into SOLO_POOLS), newest first. Fixed, so the demo list is the same on every start.
DEMO_SOLO_BLOCKS: tuple[tuple[float, int], ...] = (
    (2.4, 0), (7.9, 1), (15.3, 0), (21.6, 2), (29.1, 1), (36.8, 0), (44.2, 3), (53.0, 0), (61.5, 1), (70.9, 4),
    (79.4, 0), (88.7, 2), (97.3, 1), (108.2, 0), (119.6, 1), (131.0, 3), (142.8, 0), (155.4, 2), (168.9, 1), (183.5, 0),
)


def _height(now: float) -> int:
    return BASE_HEIGHT + int((now - _T0) // 600)


def demo_solo_blocks(now: float) -> dict[SoloPool, list[BlockInfo]]:
    """Synthetic blocks per solo pool, shaped like mempool.space's pool lists. Same heights, hashes and pools every time."""
    by_pool: dict[SoloPool, list[BlockInfo]] = {pool: [] for pool in SOLO_POOLS}
    for days_ago, pool_index in DEMO_SOLO_BLOCKS:
        height = BASE_HEIGHT - round(days_ago * BLOCKS_PER_DAY)
        digest = hashlib.sha256(f"bsmm-demo-solo-block-{height}".encode()).hexdigest()
        by_pool[SOLO_POOLS[pool_index]].append(
            BlockInfo(hash=digest, height=height, ts=now - days_ago * SECONDS_PER_DAY, tx_count=2000 + height % 2500))
    return by_pool


def _demo_growth(days_ago: float) -> float:
    """How much lower the demo network was this many days ago (1.0 today)."""
    return float(DEMO_ANNUAL_GROWTH ** (-days_ago / DAYS_PER_YEAR))  # float ** float is typed Any


def demo_network_history(now: float, days: int) -> NetworkHistory:
    """A believable synthetic network history: daily hashrate with a little wobble and a difficulty step every two weeks.

    Smooth, fixed formulas (no randomness), so the same day gives the same chart; it ends on the demo's current values.
    """
    today = now - now % SECONDS_PER_DAY
    hashrate = [
        (today - age * SECONDS_PER_DAY, NET_HASHRATE * _demo_growth(age) * (1 + 0.04 * math.sin(age * 1.7) + 0.02 * math.sin(age * 0.37)))
        for age in range(days, -1, -1)
    ]
    difficulty: list[tuple[float, float]] = []
    for step in range(days // DIFFICULTY_PERIOD_DAYS, -1, -1):
        age = step * DIFFICULTY_PERIOD_DAYS
        when = today - (age + DEMO_LAST_ADJUSTMENT_DAYS_AGO) * SECONDS_PER_DAY
        if when >= today - days * SECONDS_PER_DAY:
            difficulty.append((when, DIFFICULTY * _demo_growth(age) * (1 + 0.015 * math.sin(step * 2.3))))
    difficulty.append((today, DIFFICULTY))  # the step in force today carries on to today
    return NetworkHistory(hashrate=hashrate, difficulty=difficulty)


class DemoSource(DataSource):
    kind: ClassVar[str] = "demo"
    label: ClassVar[str] = "Demo data"

    async def network(self) -> NetworkSnapshot | None:
        now = time.time()
        h = _height(now)
        tip_time = _T0 + (h - BASE_HEIGHT) * 600 - 90
        pools = ["Foundry USA", "AntPool", "ViaBTC", "MARA Pool", "F2Pool", "Luxor"]
        blocks = [
            BlockInfo(hash=f"{(h - i):064x}", height=h - i, ts=tip_time - i * 600, tx_count=3200 + 90 * i, pool_name=pools[i % len(pools)],
                      reward_sats=312_500_000 + 9_000_000 + i * 700_000, fees_sats=9_000_000 + i * 700_000,
                      coinbase_addresses=["bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh"])
            for i in range(8)
        ]
        return NetworkSnapshot(
            source="demo", ts=now, height=h, tip_hash=blocks[0].hash, tip_time=tip_time, difficulty=DIFFICULTY,
            network_hashrate_hs=NET_HASHRATE, epoch_start_time=tip_time - (h % 2016) * 598,
            mempool_tx_count=24_500, mempool_vsize=18_200_000,
            fees_sat_vb={"fastest": 5.0, "half_hour": 4.0, "hour": 3.0, "economy": 2.0, "minimum": 1.0},
            prices={"USD": 82_000.0, "EUR": 73_100.0, "GBP": 61_600.0}, recent_blocks=blocks,
        )

    async def node(self) -> NodeStatus | None:
        h = _height(time.time())
        return NodeStatus(
            reachable=True, version="29.0.0", subversion="/Satoshi:29.0.0/", chain="main", blocks=h, headers=h,
            initial_block_download=False, verification_progress=0.99999, connections=18, connections_in=6, connections_out=12,
            mempool_tx_count=24_500, mempool_bytes=18_200_000, mempool_max_bytes=300_000_000, min_relay_fee_sat_vb=1.0,
            size_on_disk=780_000_000_000, pruned=False, uptime_s=int(time.time() - _T0) + 12 * 86400, network_active=True,
            difficulty=DIFFICULTY, network_hashrate_hs=NET_HASHRATE,
        )

    async def pool(self, addresses: list[str]) -> list[PoolStatus]:
        now = time.time()
        workers = [PoolWorker(name=n, hashrate_hs=hr, best_difficulty=bd, last_seen=now - 12, started=now - 86400 * 9)
                   for n, hr, bd in (("gamma1", 1.15e12, 2.1e9), ("nerdqaxe1", 4.8e12, 5.1e10), ("avalon1", 3.9e12, 8.3e9))]
        return [PoolStatus(kind="public_pool", name="Demo Public Pool", reachable=True, pool_hashrate_hs=sum(w.hashrate_hs or 0 for w in workers),
                           pool_miners=len(workers), blocks_found=0, address=addresses[0] if addresses else EX_ADDR,
                           hashrate_hs=sum(w.hashrate_hs or 0 for w in workers), best_difficulty=5.1e10, best_difficulty_ever=5.1e10,
                           workers=workers, last_share=now - 12)]

    async def test(self) -> ConnectionTest:
        return ConnectionTest(ok=True, message="Demo data is always available.")
