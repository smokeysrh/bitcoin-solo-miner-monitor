"""Card #2632: Bitcoin network hashrate and difficulty history (``GET /api/v1/network/history``).

Nothing here touches the internet: a fake mempool.space answers from tests/fixtures/mempool/hashrate_history.json and
records every request path. Demo mode is run with an HTTP client that fails the test on any outside request.
"""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any

import httpx
import pytest

from bsmm.config import RuntimeConfig
from bsmm.context import AppContext
from bsmm.models import Source
from bsmm.sources.base import SourceBadResponse
from bsmm.sources.mempool_space import MempoolSpaceSource

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "mempool" / "hashrate_history.json").read_text())
HISTORY_PATH = "/api/v1/mining/hashrate/{path}"
#: the app's range names, the days each covers and mempool.space's name for it
RANGES = {"90d": (90, "3m"), "180d": (180, "6m"), "1y": (365, "1y"), "2y": (730, "2y")}
DAY = 86_400


class FakeMempool:
    """A fake mempool.space: serves one history reply for every range and records the paths asked for."""

    def __init__(self, payload: Any = None, *, down: bool = False, url: str = "https://mempool.example", down_text: str = "connection refused") -> None:
        self.payload = FIXTURE if payload is None else payload
        self.down = down
        self.url = url
        self.down_text = down_text  # ``{url}`` becomes the full request address, as some transport errors repeat it
        self.paths: list[str] = []

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.paths.append(request.url.path)
        if self.down:
            raise httpx.ConnectError(self.down_text.format(url=request.url), request=request)
        return httpx.Response(200, json=self.payload)

    def source(self) -> MempoolSpaceSource:
        client = httpx.AsyncClient(transport=httpx.MockTransport(self._handle), timeout=5)
        return MempoolSpaceSource(Source(id="s", kind="mempool_space", name="m", url=self.url), {}, client)


def use_mempool(monkeypatch: pytest.MonkeyPatch, ctx: AppContext, site: FakeMempool) -> None:
    """Make the app's mempool.space source this fake one (the network service is not started in tests)."""
    source = site.source()
    monkeypatch.setattr(ctx.network, "mempool_source", lambda: source, raising=False)


def rows(*points: tuple[Any, Any], key: str = "avgHashrate", time_key: str = "timestamp") -> list[dict[str, Any]]:
    return [{time_key: ts, key: value} for ts, value in points]


# ---------------------------------------------------------------------------------------- the source reads the reply


def test_the_ranges_are_the_four_the_page_offers_and_map_to_mempool_space_names():
    from bsmm.sources.mempool_space import DEFAULT_HISTORY_RANGE, HISTORY_RANGES

    assert {name: (r.days, r.path) for name, r in HISTORY_RANGES.items()} == RANGES
    assert DEFAULT_HISTORY_RANGE in HISTORY_RANGES


async def test_the_source_reads_both_series_oldest_first_and_carries_the_current_difficulty_to_the_newest_hashrate_time():
    history = await FakeMempool().source().network_history("1y")
    assert history.hashrate == [(r["timestamp"], r["avgHashrate"]) for r in FIXTURE["hashrates"]]
    assert history.difficulty == [
        *[(r["timestamp"], r["difficulty"]) for r in FIXTURE["difficulty"]],
        (FIXTURE["hashrates"][-1]["timestamp"], FIXTURE["currentDifficulty"]),
    ]


async def test_unsorted_duplicate_and_unreadable_rows_are_cleaned_not_charted():
    payload = {
        "hashrates": [
            *rows((300, 3e20), (100, 1e20), (200, 2e20), (200, 2.5e20), ("x", 1e20), (400, None), (500, -1.0), (600, "n/a"), (0, 1e20)),
            "not a row",
            None,
            {"avgHashrate": 5e20},
        ],
        # difficulty rows may say `time` instead of `timestamp`; a difficulty can never be zero
        "difficulty": rows((150, 1e14), (50, 0), (250, 1.2e14), key="difficulty", time_key="time"),
    }
    history = await FakeMempool(payload).source().network_history("1y")
    assert history.hashrate == [(100, 1e20), (200, 2.5e20), (300, 3e20)]
    assert history.difficulty == [(150, 1e14), (250, 1.2e14)]


async def test_a_zero_hashrate_is_a_point_not_a_gap():
    history = await FakeMempool({"hashrates": rows((100, 0), (200, 1e20)), "difficulty": []}).source().network_history("90d")
    assert history.hashrate == [(100, 0.0), (200, 1e20)]
    assert history.difficulty == []


async def test_a_long_reply_is_thinned_and_keeps_the_newest_point():
    from bsmm.sources.mempool_space import MAX_HISTORY_POINTS

    total = MAX_HISTORY_POINTS * 3 + 1
    payload = {"hashrates": rows(*[(1 + i * 3600, (i + 1) * 1e15) for i in range(total)]), "difficulty": []}
    history = await FakeMempool(payload).source().network_history("2y")
    assert len(history.hashrate) <= MAX_HISTORY_POINTS + 1
    assert history.hashrate[0] == (1, 1e15)
    assert history.hashrate[-1] == (1 + (total - 1) * 3600, total * 1e15)


@pytest.mark.parametrize(
    ("payload", "fragment"),
    [
        ([], "not an object"),
        ({"difficulty": []}, "hashrate history was not a list"),
        ({"hashrates": "no", "difficulty": []}, "hashrate history was not a list"),
        ({"hashrates": [], "difficulty": {"a": 1}}, "difficulty history was not a list"),
        ({"hashrates": rows(("x", 1), (5, "y")), "difficulty": []}, "no point in the hashrate history"),
        ({"hashrates": rows((5, 1e20)), "difficulty": rows((5, 0), key="difficulty")}, "no point in the difficulty history"),
    ],
)
async def test_a_reply_that_is_not_a_history_is_a_bad_response_never_an_empty_chart(payload, fragment):
    with pytest.raises(SourceBadResponse, match=fragment):
        await FakeMempool(payload).source().network_history("1y")


async def test_an_honestly_empty_history_is_empty_not_an_error():
    history = await FakeMempool({"hashrates": [], "difficulty": []}).source().network_history("90d")
    assert history.hashrate == [] and history.difficulty == []


# ---------------------------------------------------------------------------------------- the REST endpoint


async def test_endpoint_returns_both_series_for_the_default_range_in_one_request(api, monkeypatch):
    c, ctx, _ = api
    site = FakeMempool()
    use_mempool(monkeypatch, ctx, site)
    r = await c.get("/api/v1/network/history")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True and body["stale"] is False and body["error"] is None and body["message"] is None
    assert body["range"] == "1y" and body["ranges"] == list(RANGES)
    assert body["source"] == "https://mempool.example"
    assert body["hashrate"]["t"] == [r["timestamp"] for r in FIXTURE["hashrates"]]
    assert body["hashrate"]["hashrate_hs"] == [r["avgHashrate"] for r in FIXTURE["hashrates"]]
    assert body["difficulty"]["t"][:-1] == [r["timestamp"] for r in FIXTURE["difficulty"]]
    assert body["difficulty"]["difficulty"][-1] == FIXTURE["currentDifficulty"]
    assert site.paths == [HISTORY_PATH.format(path="1y")]


@pytest.mark.parametrize("name", list(RANGES))
async def test_each_range_asks_for_its_own_mempool_space_range(api, monkeypatch, name):
    c, ctx, _ = api
    site = FakeMempool()
    use_mempool(monkeypatch, ctx, site)
    r = await c.get("/api/v1/network/history", params={"range": name})
    assert r.status_code == 200, r.text
    assert r.json()["range"] == name
    assert site.paths == [HISTORY_PATH.format(path=RANGES[name][1])]


@pytest.mark.parametrize("bad", ["", "1h", "3m", "all", "../1y", "1Y"])
async def test_an_unknown_range_is_a_plain_400_and_asks_nobody(api, monkeypatch, bad):
    c, ctx, _ = api
    site = FakeMempool()
    use_mempool(monkeypatch, ctx, site)
    r = await c.get("/api/v1/network/history", params={"range": bad})
    assert r.status_code == 400
    err = r.json()["error"]
    assert err["code"] == "bad_request" and "90d, 180d, 1y, 2y" in err["hint"]
    assert site.paths == []


async def test_a_second_look_is_answered_from_the_cache_per_range_until_it_expires(api, monkeypatch):
    from bsmm.engine.network_history import NETWORK_HISTORY_CACHE_S

    c, ctx, _ = api
    site = FakeMempool()
    use_mempool(monkeypatch, ctx, site)
    for _ in range(2):
        assert (await c.get("/api/v1/network/history", params={"range": "1y"})).status_code == 200
    assert len(site.paths) == 1, "one request however often the page is opened"
    assert (await c.get("/api/v1/network/history", params={"range": "90d"})).status_code == 200
    assert len(site.paths) == 2, "another range is another request"

    start = time.monotonic()
    ctx.network_history.clock = lambda: start + NETWORK_HISTORY_CACHE_S + 1
    assert (await c.get("/api/v1/network/history", params={"range": "1y"})).status_code == 200
    assert len(site.paths) == 3


async def test_outside_lookups_off_is_a_plain_message_not_an_error_or_an_empty_history(api):
    c, ctx, _ = api
    r = await c.get("/api/v1/network/history")  # the test app runs offline and has no mempool source
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is False and body["error"] is None and body["range"] == "1y"
    assert body["hashrate"] == {"t": [], "hashrate_hs": []} and body["difficulty"] == {"t": [], "difficulty": []}
    assert "offline" in body["message"].lower()

    ctx.network.offline = False
    await ctx.settings.update({"network": {"use_public_apis": False}})
    body = (await c.get("/api/v1/network/history")).json()
    assert body["available"] is False
    assert "Use mempool.space" in body["message"]

    await ctx.settings.update({"network": {"use_public_apis": True}})
    body = (await c.get("/api/v1/network/history")).json()
    assert body["available"] is False
    assert "No mempool.space source" in body["message"]


async def test_an_unreachable_mempool_is_an_error_never_an_empty_history(api, monkeypatch):
    c, ctx, _ = api
    use_mempool(monkeypatch, ctx, FakeMempool(down=True))
    r = await c.get("/api/v1/network/history")
    assert r.status_code == 502
    err = r.json()["error"]
    assert err["code"] == "network_history_unavailable"
    assert "connection refused" in err["message"]
    assert "hashrate" not in r.json()


async def test_a_reply_that_is_not_a_history_is_an_error_on_the_endpoint(api, monkeypatch):
    c, ctx, _ = api
    use_mempool(monkeypatch, ctx, FakeMempool({"hashrates": "nope", "difficulty": []}))
    r = await c.get("/api/v1/network/history")
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "network_history_unavailable"
    assert "was not a list" in r.json()["error"]["message"]


async def test_a_failed_refresh_keeps_the_last_answer_marked_stale(api, monkeypatch):
    from bsmm.engine.network_history import NETWORK_HISTORY_CACHE_S

    c, ctx, _ = api
    site = FakeMempool()
    use_mempool(monkeypatch, ctx, site)
    first = (await c.get("/api/v1/network/history")).json()
    assert first["stale"] is False and first["hashrate"]["t"]

    start = time.monotonic()
    ctx.network_history.clock = lambda: start + NETWORK_HISTORY_CACHE_S + 1
    site.down = True
    r = await c.get("/api/v1/network/history")
    assert r.status_code == 200, r.text
    stale = r.json()
    assert stale["stale"] is True and "connection refused" in stale["error"]
    assert stale["hashrate"] == first["hashrate"] and stale["difficulty"] == first["difficulty"]

    site.down = False
    recovered = (await c.get("/api/v1/network/history")).json()
    assert recovered["stale"] is False and recovered["error"] is None


async def test_a_login_saved_in_the_source_address_never_reaches_the_response_the_error_or_the_log(api, monkeypatch, caplog):
    from bsmm.engine.network_history import NETWORK_HISTORY_CACHE_S

    user, password = "rpcuser", "hunter2secret"
    shown = "https://***@mempool.example"
    c, ctx, _ = api
    # a source saved by an earlier release with a login in its address; the failed lookups repeat the full address, as some transport errors do
    site = FakeMempool(url=f"https://{user}:{password}@mempool.example", down=True, down_text="boom at {url}")
    use_mempool(monkeypatch, ctx, site)

    def assert_clean(text: str) -> None:
        assert user not in text and password not in text, text

    failed = await c.get("/api/v1/network/history")  # nothing cached yet: the error body
    assert failed.status_code == 502, failed.text
    assert failed.json()["error"]["code"] == "network_history_unavailable"
    assert shown in failed.json()["error"]["message"]
    assert_clean(failed.text)

    site.down = False
    fresh = await c.get("/api/v1/network/history")  # the response `source`
    assert fresh.status_code == 200, fresh.text
    assert fresh.json()["source"] == shown
    assert_clean(fresh.text)

    start = time.monotonic()
    ctx.network_history.clock = lambda: start + NETWORK_HISTORY_CACHE_S + 1
    site.down = True
    with caplog.at_level(logging.WARNING, logger="bsmm.engine.network_history"):
        stale = await c.get("/api/v1/network/history")  # the stale `error` and the log line
    assert stale.status_code == 200, stale.text
    assert stale.json()["stale"] is True and shown in stale.json()["error"]
    assert_clean(stale.text)
    assert "Network history refresh failed" in caplog.text
    assert_clean(caplog.text)


async def test_the_endpoint_is_in_the_openapi_schema_with_a_clear_summary(api):
    c, _, _ = api
    op = (await c.get("/openapi.json")).json()["paths"]["/api/v1/network/history"]["get"]
    assert op["operationId"] == "getNetworkHistory"
    assert "hashrate" in op["summary"] and "difficulty" in op["summary"]
    assert "90d, 180d, 1y, 2y" in op["description"]
    assert [p["name"] for p in op["parameters"] if p["in"] == "query"] == ["range"]


async def test_a_read_scope_token_can_fetch_it_and_no_token_cannot(api):
    from bsmm.api.app import create_app

    c, ctx, _ = api
    assert (await c.post("/api/v1/auth/password", json={"new_password": "correct horse battery"})).status_code == 200
    tok = (await c.post("/api/v1/auth/tokens", json={"name": "agent", "scope": "read"})).json()
    transport = httpx.ASGITransport(app=create_app(ctx=ctx))
    async with httpx.AsyncClient(transport=transport, base_url="http://bsmm.test") as anon:
        denied = await anon.get("/api/v1/network/history")
        assert denied.status_code == 401 and denied.json()["error"]["code"] == "auth_required"
    bearer_transport = httpx.ASGITransport(app=create_app(ctx=ctx))
    async with httpx.AsyncClient(transport=bearer_transport, base_url="http://bsmm.test", headers={"Authorization": f"Bearer {tok['token']}"}) as bearer:
        allowed = await bearer.get("/api/v1/network/history")
        assert allowed.status_code == 200, allowed.text
        assert allowed.json()["available"] is False  # the test app is offline: a plain answer, not a refusal


# ---------------------------------------------------------------------------------------- demo mode


@pytest.fixture
async def demo_ctx(tmp_path):
    def forbidden(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"demo mode made an outside request: {request.url}")

    http = httpx.AsyncClient(transport=httpx.MockTransport(forbidden))
    ctx = await AppContext.create(RuntimeConfig(data_dir=tmp_path, demo=True, offline=True), http=http)
    yield ctx
    await ctx.fleet.stop()
    await ctx.http.aclose()
    await ctx.store.close()


@pytest.mark.parametrize("name", list(RANGES))
async def test_demo_mode_serves_believable_history_for_every_range_without_any_outside_call(demo_ctx, name):
    from bsmm.api.app import create_app
    from bsmm.sources.demo import DIFFICULTY, NET_HASHRATE

    days = RANGES[name][0]
    app = create_app(ctx=demo_ctx)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        r = await c.get("/api/v1/network/history", params={"range": name})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True and body["source"] == "demo" and body["stale"] is False
    hashrate, difficulty = body["hashrate"], body["difficulty"]
    assert len(hashrate["t"]) == len(hashrate["hashrate_hs"]) == days + 1  # one a day, today included
    assert hashrate["t"] == sorted(set(hashrate["t"])) and difficulty["t"] == sorted(set(difficulty["t"]))
    assert hashrate["t"][-1] <= time.time() and hashrate["t"][-1] - hashrate["t"][0] == days * DAY
    assert hashrate["hashrate_hs"][-1] == pytest.approx(NET_HASHRATE)
    assert all(0.35 * NET_HASHRATE < v < 1.2 * NET_HASHRATE for v in hashrate["hashrate_hs"])
    assert len(difficulty["t"]) == len(difficulty["difficulty"]) >= 2
    assert difficulty["difficulty"][-1] == pytest.approx(DIFFICULTY)
    assert difficulty["t"][0] >= hashrate["t"][0]
    assert all(0.35 * DIFFICULTY < v < 1.2 * DIFFICULTY for v in difficulty["difficulty"])
    assert body["ranges"] == list(RANGES)
