"""Bitcoin network hashrate and difficulty history, from mempool.space (Bitcoin page, ``GET /api/v1/network/history``).

The app keeps no series of its own for the network: mempool.space already publishes both over a past range in the
same reply family the current hashrate comes from, so one request per range gives both charts. The reply is cached
per range, because the series are daily values and asking again within half an hour would only add load.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import BaseModel, Field

from bsmm.engine.network import NetworkService
from bsmm.sources.base import NetworkHistory, SourceError, hide_url_login
from bsmm.sources.demo import demo_network_history
from bsmm.sources.mempool_space import HISTORY_RANGES, MempoolSpaceSource

log = logging.getLogger(__name__)

#: A reply is reused this long: the newest point is today's value and the rest is settled.
NETWORK_HISTORY_CACHE_S = 1800.0


class NetworkHistoryUnavailable(SourceError):
    """The source could not be read: there is nothing to show, and that is not the same as an empty history."""

    code = "network_history_unavailable"


class HashrateSeries(BaseModel):
    t: list[float] = Field(default_factory=list, description="Unix seconds, oldest first")
    hashrate_hs: list[float] = Field(default_factory=list, description="Network hashrate in H/s, one per `t`")


class DifficultySeries(BaseModel):
    t: list[float] = Field(default_factory=list, description="Unix seconds, oldest first")
    difficulty: list[float] = Field(default_factory=list, description="Network difficulty, one per `t`")


class NetworkHistoryResult(BaseModel):
    #: False when outside lookups are off: ``message`` says so in plain words and the series are not a finding
    available: bool = True
    message: str | None = None
    range: str
    ranges: list[str] = Field(default_factory=lambda: list(HISTORY_RANGES))
    hashrate: HashrateSeries = Field(default_factory=HashrateSeries)
    difficulty: DifficultySeries = Field(default_factory=DifficultySeries)
    source: str | None = None
    fetched_at: float | None = None
    #: True when a refresh failed and the series are the last good ones; ``error`` says why
    stale: bool = False
    error: str | None = None


def shown_address(base: str) -> str:
    """The source address as it may be shown: a saved user name or password becomes ``***``."""
    return hide_url_login(base) or base


def hide_login_in(text: str, base: str) -> str:
    """``text`` with the address's login removed, also where a source error repeated the address (possibly cut short)."""
    text = text.replace(base, shown_address(base))
    userinfo = base.split("//", 1)[-1].split("/", 1)[0].rpartition("@")[0]
    for secret in (userinfo, *userinfo.split(":")):
        if secret:
            text = text.replace(secret, "***")
    return text


def to_result(history: NetworkHistory, range_key: str, *, source: str, fetched_at: float) -> NetworkHistoryResult:
    return NetworkHistoryResult(
        range=range_key,
        hashrate=HashrateSeries(t=[t for t, _ in history.hashrate], hashrate_hs=[v for _, v in history.hashrate]),
        difficulty=DifficultySeries(t=[t for t, _ in history.difficulty], difficulty=[v for _, v in history.difficulty]),
        source=source,
        fetched_at=fetched_at,
    )


@dataclass(slots=True)
class _Cached:
    expires: float
    result: NetworkHistoryResult


class NetworkHistoryService:
    def __init__(self, network: NetworkService, *, clock: Callable[[], float] = time.monotonic) -> None:
        self.network = network
        #: monotonic seconds; replaceable so tests can move time
        self.clock = clock
        self._cache: dict[tuple[str, str], _Cached] = {}  # (mempool.space address, range) -> last good answer
        self._lock = asyncio.Lock()

    async def get(self, range_key: str) -> NetworkHistoryResult:
        """The history for one of ``HISTORY_RANGES``, from the cache when fresh. Raises ``NetworkHistoryUnavailable`` if nothing can be shown."""
        if range_key not in HISTORY_RANGES:
            raise ValueError(f"unknown range {range_key!r}")
        if self.network.demo:
            now = time.time()
            return to_result(demo_network_history(now, HISTORY_RANGES[range_key].days), range_key, source="demo", fetched_at=now)
        source = self.network.mempool_source()
        if source is None:
            return NetworkHistoryResult(available=False, message=self._why_off(), range=range_key)
        async with self._lock:  # a second visitor waits for the first lookup instead of repeating it
            key = (source.base, range_key)
            cached = self._cache.get(key)
            if cached and self.clock() < cached.expires:
                return cached.result
            try:
                fresh = await self._fetch(source, range_key)
            except NetworkHistoryUnavailable as e:
                if cached:
                    log.warning("Network history refresh failed, serving the last answer: %s", e)
                    return cached.result.model_copy(update={"stale": True, "error": str(e)})
                raise
            self._cache[key] = _Cached(expires=self.clock() + NETWORK_HISTORY_CACHE_S, result=fresh)
            return fresh

    async def _fetch(self, source: MempoolSpaceSource, range_key: str) -> NetworkHistoryResult:
        shown = shown_address(source.base)
        try:
            history = await source.network_history(range_key)
        except SourceError as e:
            # an address saved with a login by an earlier release must not reach the response, the error body or the log
            raise NetworkHistoryUnavailable(f"Could not read network history from {shown}: {hide_login_in(str(e), source.base)}") from e
        return to_result(history, range_key, source=shown, fetched_at=time.time())

    def _why_off(self) -> str:
        if self.network.offline:
            return "This app is in offline mode, so network history from mempool.space waits until you go online."
        if not self.network.settings.current.network.use_public_apis:
            return "Outside lookups are turned off. Turn on “Use mempool.space” in Settings > Node & pool to see network history."
        return "No mempool.space source is connected yet. Add one in Settings > Node & pool to see network history."
