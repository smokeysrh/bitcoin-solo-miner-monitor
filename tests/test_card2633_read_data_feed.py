"""Card #2633: the existing API as a read-only data feed for another program.

A second app on the LAN polls with a read token. These tests pin what that app relies on: the few fields added for it
(pool worker -> miner ids, the miner on a found block, the age of the odds inputs, node ``synced``), proof that a read
token is enough for every call in the data-feed recipe, cannot reach anything above read, and never sees a secret.
"""

from __future__ import annotations

import re
import time

import httpx
from fastapi.routing import APIRoute, iter_route_contexts

from bsmm.agent_docs import DATA_FEED_NOTES, DATA_FEED_RECIPE, agent_guide, llms_txt
from bsmm.api.app import create_app
from bsmm.engine.network import FieldSource, NetworkState
from bsmm.sim.axeos import AxeOSSim
from bsmm.sources.base import BlockInfo, NodeStatus, PoolStatus, PoolWorker
from tests.test_api import EX_ADDR, add_miner

OTHER_ADDR = "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"  # a second valid mainnet address (BIP 173 test vector)
PASSWORD = "correct horse battery"
FIRST_BLOCK_TS = 1_700_000_000.0
PLACEHOLDER = re.compile(r"\{[^}]+\}")
ANGLE_PLACEHOLDER = re.compile(r"<[^>]*>")


async def add_second_miner(ctx, hosts, *, worker: str):
    """A second simulated miner on the same payout address, reporting pool user ``<address>.<worker>``."""
    hosts["delta.test"] = AxeOSSim("gamma", seed=2, mac="AA:BB:CC:00:00:22", hostname="sim-delta",
                                   pool=("192.168.1.10", 2018, f"{EX_ADDR}.{worker}")).app()
    res = await ctx.fleet.add_by_host("delta.test", drivers=["axeos"])
    await ctx.fleet._poll_once(ctx.fleet.runtimes[res.device.id])
    return res.device


def client_for(ctx, token: str | None = None) -> httpx.AsyncClient:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(ctx=ctx)), base_url="http://bsmm.test", headers=headers)


async def protect_and_make_read_client(c, ctx) -> tuple[httpx.AsyncClient, dict]:
    """Switch the password on (the `c` client keeps the admin session) and return a client holding a new read token."""
    assert (await c.post("/api/v1/auth/password", json={"new_password": PASSWORD})).status_code == 200
    made = (await c.post("/api/v1/auth/tokens", json={"name": "feed", "scope": "read"})).json()
    return client_for(ctx, made["token"]), made


# --- what was added for the feed ----------------------------------------------------------------------------------------


async def test_pool_workers_name_the_miners_that_use_them(api):
    c, ctx, hosts = api
    first = await add_miner(c, ctx, hosts)  # pool user <EX_ADDR>.sim1
    second = await add_second_miner(ctx, hosts, worker="sim2")
    ctx.network.state = NetworkState(pools=[
        PoolStatus(kind="public_pool", name="Umbrel pool", reachable=True, address=EX_ADDR,
                   workers=[PoolWorker(name="sim1"), PoolWorker(name="sim2"), PoolWorker(name="not-mine")]),
        PoolStatus(kind="ckpool", name="Other address", reachable=True, address=OTHER_ADDR, workers=[PoolWorker(name="sim1")]),
        PoolStatus(kind="ckpool", name="Pool without an address", reachable=True, workers=[PoolWorker(name="sim1")]),
    ])
    pools = (await c.get("/api/v1/pool")).json()["pools"]
    assert [w["device_ids"] for w in pools[0]["workers"]] == [[first.id], [second.id], []]
    assert pools[0]["workers"][0]["name"] == "sim1" and pools[0]["name"] == "Umbrel pool"  # the existing fields are untouched
    assert pools[1]["workers"][0]["device_ids"] == [], "the same worker name on another payout address is not this miner"
    assert pools[2]["workers"][0]["device_ids"] == [], "a pool status without an address matches nothing"


async def test_miners_that_share_a_worker_name_are_all_listed(api):
    c, ctx, hosts = api
    first = await add_miner(c, ctx, hosts)
    second = await add_second_miner(ctx, hosts, worker="sim1")
    ctx.network.state = NetworkState(pools=[PoolStatus(kind="public_pool", name="Pool", reachable=True, address=EX_ADDR,
                                                      workers=[PoolWorker(name="sim1")])])
    [pool] = (await c.get("/api/v1/pool")).json()["pools"]
    assert pool["workers"][0]["device_ids"] == sorted([first.id, second.id])


async def test_a_found_block_names_its_miner_only_when_exactly_one_miner_uses_the_address(api):
    c, ctx, hosts = api
    only = await add_miner(c, ctx, hosts)

    def block(n: int) -> BlockInfo:
        return BlockInfo(hash=f"{n:064x}", height=n, ts=FIRST_BLOCK_TS + n, reward_sats=312_500_000)

    assert await ctx.network.record_block_found(block(1), EX_ADDR, source="chain")
    assert await ctx.network.record_block_found(block(2), OTHER_ADDR, source="chain")
    second = await add_second_miner(ctx, hosts, worker="sim2")
    assert await ctx.network.record_block_found(block(3), EX_ADDR, source="chain")
    assert await ctx.network.record_block_found(block(4), EX_ADDR, source="chain", device_id=second.id)
    rows = {b["height"]: b for b in (await c.get("/api/v1/blocks/found")).json()["blocks"]}
    assert rows[1]["device_id"] == only.id, "one miner uses the paying address"
    assert rows[2]["device_id"] is None, "no miner uses the paying address"
    assert rows[3]["device_id"] is None, "two miners use it, so the chain cannot say which found the block"
    assert rows[4]["device_id"] == second.id, "a device the caller names is kept"
    assert rows[1]["reward_sats"] == 312_500_000 and rows[1]["ts"] == FIRST_BLOCK_TS + 1 and rows[1]["source"] == "chain"


async def test_odds_say_how_old_the_difficulty_behind_them_is(api):
    c, ctx, _ = api
    ctx.network.state = NetworkState(available=True, height=972_175, difficulty=1.4e14, network_hashrate_hs=1e21,
                                     field_sources={"difficulty": FieldSource(source="node", ts=FIRST_BLOCK_TS, stale=True)})
    before = time.time()
    live = (await c.get("/api/v1/odds")).json()
    assert live["as_of"]["difficulty_at"] == FIRST_BLOCK_TS and live["as_of"]["difficulty_stale"] is True
    assert before <= live["as_of"]["computed_at"] <= time.time()
    what_if = (await c.get("/api/v1/odds", params={"difficulty": 2e14})).json()
    assert what_if["as_of"]["difficulty_at"] is None and what_if["as_of"]["difficulty_stale"] is None, "a what-if difficulty has no age"
    ctx.network.state = NetworkState(available=True, difficulty=1.4e14)  # a state with no recorded source for it
    unknown = (await c.get("/api/v1/odds")).json()["as_of"]
    assert unknown["difficulty_at"] is None and unknown["difficulty_stale"] is None


async def test_node_answer_says_whether_it_is_synced(api):
    c, ctx, _ = api

    async def synced(node: NodeStatus | None):
        ctx.network.state = NetworkState(node=node)
        body = (await c.get("/api/v1/node")).json()
        assert body["configured"] is (node is not None)
        return body["synced"]

    assert await synced(NodeStatus(reachable=True, blocks=100, headers=100, initial_block_download=False)) is True
    assert await synced(NodeStatus(reachable=True, blocks=100, headers=102, initial_block_download=False)) is True
    assert await synced(NodeStatus(reachable=True, blocks=100, headers=103, initial_block_download=False)) is False
    assert await synced(NodeStatus(reachable=True, blocks=100, headers=100, initial_block_download=True)) is False
    assert await synced(NodeStatus(reachable=False, error="no answer")) is None, "an unreachable node is unknown, not unsynced"
    assert await synced(None) is None


async def test_node_sync_is_unknown_while_the_node_reports_an_error_or_has_not_reported_its_counts(api):
    c, ctx, _ = api

    async def synced(node: NodeStatus):
        ctx.network.state = NetworkState(node=node)
        body = (await c.get("/api/v1/node")).json()
        assert body["configured"] is True
        return body["synced"]

    # The shape a node gives while it loads its block index (RPC -28): it answers, says why it is not ready, and has no counts.
    warming_up = NodeStatus(reachable=True, error="the node is still starting up (loading the block index)")
    assert warming_up.synced is True, "the model property alone would say true here"
    assert await synced(warming_up) is None
    assert await synced(NodeStatus(reachable=True, error="node says: boom", blocks=100, headers=100, initial_block_download=False)) is None, \
        "an error wins over counts left from an earlier reading"
    assert await synced(NodeStatus(reachable=True)) is None, "reachable with nothing reported yet"
    assert await synced(NodeStatus(reachable=True, initial_block_download=False)) is None, "no block or header counts"
    assert await synced(NodeStatus(reachable=True, blocks=100, headers=100)) is None, "first download state missing"
    assert await synced(NodeStatus(reachable=True, initial_block_download=True)) is False, "first download is known without counts"


# --- a read token is enough, and only that ----------------------------------------------------------------------------------


def recipe_path(path: str, device_id: str) -> str:
    return ANGLE_PLACEHOLDER.sub("0", PLACEHOLDER.sub(device_id, path))


def read_paths_named_in_the_notes(device_id: str) -> list[str]:
    """GET calls the recipe mentions in its notes rather than as a step's own path."""
    return [f"/api/v1/devices/{device_id}", "/api/v1/node", "/api/v1/events?since=1&limit=500",
            "/api/v1/fleet/history?range=30m&step=60&metrics=hashrate_hs,power_w", "/metrics"]


async def test_a_read_token_is_enough_for_every_get_call_in_the_recipe(api):
    c, ctx, hosts = api
    dev = await add_miner(c, ctx, hosts)
    reader, made = await protect_and_make_read_client(c, ctx)
    try:
        me = await reader.get("/api/v1/auth/me")
        assert me.json() == {"name": "token:feed", "scope": "read", "via": "token"}
        called = []
        for step in DATA_FEED_RECIPE:
            if step["request"]["method"] != "GET":
                continue
            path = recipe_path(step["request"]["path"], dev.id)
            r = await reader.get(path)
            assert r.status_code == 200, f"step {step['step']} {path}: {r.status_code} {r.text}"
            called.append(step["request"]["path"])
        for path in read_paths_named_in_the_notes(dev.id):
            r = await reader.get(path)
            assert r.status_code == 200, f"{path}: {r.status_code} {r.text}"
        # The two steps that are not GET are the token steps, which need more than read and are refused to a read token.
        assert [s["request"]["path"] for s in DATA_FEED_RECIPE if s["request"]["method"] != "GET"] == [
            "/api/v1/auth/tokens", "/api/v1/auth/tokens/{token_id}"]
        assert (await reader.post("/api/v1/auth/tokens", json={"name": "x", "scope": "read"})).status_code == 403
        assert (await reader.delete(f"/api/v1/auth/tokens/{made['id']}")).status_code == 403
        assert len(called) >= 10
    finally:
        await reader.aclose()


#: Non-GET routes that a read token may reach: polling one miner reads from it (it never writes), the other two are the sign-in routes.
READ_SCOPE_POSTS = {("POST", "/api/v1/devices/{device_id}/poll"), ("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/logout")}
#: GET routes above read: the database copy, the config export and the token list.
ABOVE_READ_GETS = {"/api/v1/system/backup", "/api/v1/system/export", "/api/v1/auth/tokens"}


async def test_a_read_token_is_refused_on_every_route_above_read(api):
    c, ctx, _ = api
    reader, _made = await protect_and_make_read_client(c, ctx)
    checked: list[tuple[str, str]] = []
    try:
        # FastAPI >= 0.148 keeps `include_router(..., prefix=...)` as one lazy `_IncludedRouter` entry in `app.routes`, so the
        # `/api/v1` routes are not listed there as APIRoute objects. `iter_route_contexts` expands each entry into its routes
        # with the effective (prefixed) path and methods.
        for route in iter_route_contexts(create_app(ctx=ctx).routes):
            path = route.path or ""
            if not isinstance(route.original_route, APIRoute) or not path.startswith("/api/v1"):
                continue
            for method in sorted((route.methods or set()) - {"HEAD", "OPTIONS"}):
                if (method == "GET" and path not in ABOVE_READ_GETS) or (method, path) in READ_SCOPE_POSTS:
                    continue
                r = await reader.request(method, PLACEHOLDER.sub("x", path), json={} if method != "GET" else None)
                assert r.status_code == 403 and r.json()["error"]["code"] == "insufficient_scope", f"{method} {path}: {r.status_code} {r.text}"
                checked.append((method, path))
    finally:
        await reader.aclose()
    # Guard the guard: the walk really reached the routes that matter, so a renamed path cannot empty it.
    for must in (("PATCH", "/api/v1/settings"), ("DELETE", "/api/v1/devices/{device_id}"), ("POST", "/api/v1/discovery"),
                 ("POST", "/api/v1/sources"), ("POST", "/api/v1/events/{event_id}/accept-pool-change"), ("GET", "/api/v1/auth/tokens")):
        assert must in checked
    assert set(ABOVE_READ_GETS) <= {path for method, path in checked if method == "GET"}


async def test_nothing_a_read_token_can_fetch_holds_a_secret(api):
    c, ctx, hosts = api
    dev = await add_miner(c, ctx, hosts)
    secrets = {"rpc_user": "umbrel-user-card2633", "rpc_password": "rpc-pass-card2633", "channel": "tk_card2633-channel-token"}
    added = await c.post("/api/v1/sources", json={"kind": "bitcoin_core", "name": "My node", "url": "http://node.test:8332", "enabled": False,
                                                     "secret": {"rpc_user": secrets["rpc_user"], "rpc_password": secrets["rpc_password"]}})
    assert added.status_code == 200, added.text
    channel = await c.post("/api/v1/notifications/channels", json={"kind": "ntfy", "name": "Phone", "config": {"topic": "card2633-topic"},
                                                                  "secret": {"token": secrets["channel"]}})
    assert channel.status_code == 200, channel.text
    reader, made = await protect_and_make_read_client(c, ctx)
    forbidden = [*secrets.values(), PASSWORD, "scrypt$", made["token"], "bsmm_session", "card2633-topic"]
    paths = [recipe_path(s["request"]["path"], dev.id) for s in DATA_FEED_RECIPE if s["request"]["method"] == "GET"]
    paths += ["/api/v1/sources", "/api/v1/notifications/channels", "/api/v1/settings", "/api/v1/system/diagnostics", "/api/v1/agent/guide",
              f"/api/v1/devices/{dev.id}/raw", "/api/v1/overview", *read_paths_named_in_the_notes(dev.id)]
    try:
        for path in paths:
            r = await reader.get(path)
            assert r.status_code == 200, f"{path}: {r.status_code} {r.text}"
            for value in forbidden:
                assert value not in r.text, f"{path} shows {value!r}"
        assert (await reader.get("/api/v1/sources")).json()["sources"][0]["has_secret"] is True  # saved, but only its existence shows
    finally:
        await reader.aclose()


async def test_with_no_password_a_call_without_a_token_is_answered_as_admin_via_none(api):
    # The recipe tells a consumer to read via from /auth/me: 'none' is the fallback, so a consumer that needs its token accepted requires 'token'.
    c, *_ = api
    assert (await c.get("/api/v1/auth/me")).json() == {"name": "local", "scope": "admin", "via": "none"}


async def test_a_missing_or_revoked_token_gets_the_stable_401_and_the_data_calls_are_not_rate_limited(api):
    c, ctx, _ = api
    reader, made = await protect_and_make_read_client(c, ctx)
    anon = client_for(ctx)
    try:
        for _ in range(60):  # far above any sensible polling rate
            assert (await reader.get("/api/v1/fleet")).status_code == 200
        missing = await anon.get("/api/v1/fleet")
        assert missing.status_code == 401 and missing.json()["error"]["code"] == "auth_required"
        assert (await c.delete(f"/api/v1/auth/tokens/{made['id']}")).json() == {"ok": True}
        revoked = await reader.get("/api/v1/fleet")
        assert revoked.status_code == 401 and revoked.json()["error"]["code"] == "auth_required"
    finally:
        await reader.aclose()
        await anon.aclose()


async def test_a_valid_read_token_gives_via_token_with_public_read_on(api):
    c, ctx, _ = api
    reader, _made = await protect_and_make_read_client(c, ctx)
    anon = client_for(ctx)
    try:
        assert (await c.patch("/api/v1/settings", json={"auth": {"public_read": True}})).status_code == 200
        assert (await reader.get("/api/v1/auth/me")).json() == {"name": "token:feed", "scope": "read", "via": "token"}
        assert (await anon.get("/api/v1/auth/me")).json() == {"name": "public", "scope": "read", "via": "public"}
    finally:
        await reader.aclose()
        await anon.aclose()


async def test_a_revoked_token_falls_back_to_public_read_when_it_is_on_and_gets_401_when_it_is_off(api):
    c, ctx, _ = api
    reader, made = await protect_and_make_read_client(c, ctx)
    try:
        assert (await c.patch("/api/v1/settings", json={"auth": {"public_read": True}})).status_code == 200
        assert (await c.delete(f"/api/v1/auth/tokens/{made['id']}")).json() == {"ok": True}
        fallback = await reader.get("/api/v1/auth/me")
        assert fallback.status_code == 200 and fallback.json()["via"] == "public"
        assert (await reader.get("/api/v1/fleet")).status_code == 200
        assert (await c.patch("/api/v1/settings", json={"auth": {"public_read": False}})).status_code == 200
        refused = await reader.get("/api/v1/auth/me")
        assert refused.status_code == 401 and refused.json()["error"]["code"] == "auth_required"
    finally:
        await reader.aclose()


# --- the recipe -----------------------------------------------------------------------------------------------------------


async def test_every_endpoint_in_the_recipe_exists_with_that_method(api):
    c, *_ = api
    paths = (await c.get("/openapi.json")).json()["paths"]
    by_shape = {PLACEHOLDER.sub("{}", path): ops for path, ops in paths.items()}
    for step in DATA_FEED_RECIPE:
        shape = PLACEHOLDER.sub("{}", step["request"]["path"].split("?", 1)[0])
        assert step["request"]["method"].lower() in by_shape.get(shape, {}), f"step {step['step']}: {step['request']['method']} {shape}"


def test_the_guide_and_llms_txt_carry_the_data_feed_recipe():
    guide = agent_guide("http://x:8420")
    text = llms_txt("http://x:8420")
    assert guide["data_feed_recipe"] == DATA_FEED_RECIPE and guide["data_feed_notes"] == DATA_FEED_NOTES
    assert [s["step"] for s in DATA_FEED_RECIPE] == list(range(1, len(DATA_FEED_RECIPE) + 1))
    assert "## Pull data into another app (read-only)" in text
    for step in DATA_FEED_RECIPE:
        assert step["request"]["path"] in text
    for note in DATA_FEED_NOTES:
        assert note in text
    assert any("Pull data into another app" in value for value in guide["common_tasks"].values())
    scopes = " ".join(s["notes"] for s in DATA_FEED_RECIPE if s["request"]["path"] == "/api/v1/auth/tokens")
    assert "read" in scopes and "--scope read" in scopes
