"""Bitcoin network, your node and pool, solo-mining odds and blocks."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from bsmm.api.deps import get_ctx, require
from bsmm.api.errors import ApiError, bad_request, not_found
from bsmm.auth import Principal
from bsmm.context import AppContext
from bsmm.engine.network import PUBLIC_SOURCE_ID, SOURCE_CLASSES
from bsmm.engine.odds import build_odds
from bsmm.engine.solo_blocks import SOLO_BLOCKS_LIMIT
from bsmm.models import Source
from bsmm.sources.base import (
    URL_LOGIN_HINT,
    URL_LOGIN_MESSAGE,
    ConnectionTest,
    NodeStatus,
    SourceError,
    hide_url_login,
    url_has_login,
)
from bsmm.sources.bitcoin_core import LOGIN_RECIPE, check_cookie_option, node_host
from bsmm.sources.mempool_space import DEFAULT_HISTORY_RANGE, HISTORY_RANGES, SOLO_POOLS

router = APIRouter()


async def _my_block_hashes(ctx: AppContext) -> set[str]:
    """Hashes of blocks that paid one of the user's addresses (replaced blocks excluded): what "yours" means in block lists."""
    return {b["hash"] for b in await ctx.store.list_blocks_found()}


@router.get("/network", tags=["bitcoin"], operation_id="getNetwork",
            summary="Bitcoin network state: block height, difficulty, hashrate, halving, difficulty adjustment, fees, price",
            description="Merged from your node, your pool and mempool.space, in that order of preference. `source` says which one answered.")
async def network(ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("read"))) -> dict[str, Any]:
    return ctx.network.state.model_dump(mode="json", exclude={"pools"})


@router.get("/network/history", tags=["bitcoin"], operation_id="getNetworkHistory",
            summary="Bitcoin network hashrate and difficulty history over a past range",
            description="Two series for charts: `hashrate` (`t` in unix seconds and `hashrate_hs`) and `difficulty` (`t` and `difficulty`, one point per adjustment), "
            f"oldest first. `range` is one of {', '.join(HISTORY_RANGES)} (default {DEFAULT_HISTORY_RANGE}); anything else is a 400. "
            "The data comes from mempool.space and is cached for 30 minutes per range. `available: false` means outside lookups are off (`message` says so); "
            "that is not an error and not an empty history. `stale: true` means a refresh failed and the series are the last good ones. "
            "If nothing could be read at all the answer is a 502 error. Demo mode returns synthetic history.")
async def network_history(
    range: str = Query(DEFAULT_HISTORY_RANGE, description=f"One of {', '.join(HISTORY_RANGES)}"),
    ctx: AppContext = Depends(get_ctx),
    _: Principal = Depends(require("read")),
) -> dict[str, Any]:
    if range not in HISTORY_RANGES:
        raise bad_request(f"Unknown range {range!r}.", "Valid: " + ", ".join(HISTORY_RANGES))
    return (await ctx.network_history.get(range)).model_dump(mode="json")


def node_synced(n: NodeStatus | None) -> bool | None:
    """True or False only from the node's own sync evidence; None (unknown) for no node, no answer, an error or missing counts."""
    if n is None or not n.reachable or n.error is not None:
        return None
    if n.initial_block_download:
        return False
    if n.initial_block_download is None or n.blocks is None or n.headers is None:
        return None
    return n.synced


@router.get("/node", tags=["bitcoin"], operation_id="getNode", summary="Your Bitcoin node: sync, peers, mempool, version",
            description="`synced` is true when the node answers without an error, has finished its first download and is at most 2 blocks behind its headers; "
            "false while it is still in its first download or more than 2 blocks behind; "
            "`null` when the node is unconfigured, silent, reports an error (such as still starting up) or has not yet reported its block and header counts. "
            "`node.checked_at` (Unix seconds) is when the node was last asked.")
async def node(ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("read"))) -> dict[str, Any]:
    n = ctx.network.state.node
    return {"configured": n is not None, "node": n.model_dump(mode="json") if n else None, "behind_by": ctx.network.state.node_behind_by,
            "synced": node_synced(n)}


@router.get("/pool", tags=["bitcoin"], operation_id="getPool", summary="Your pool's view of your workers and best shares",
            description="Each worker carries `device_ids`: the miners whose last reading says they mine to that payout address under that "
            "worker name (empty when none matches, more than one when miners share a worker name). `checked_at` (Unix seconds) is when the pool was last asked; "
            "`last_share` and a worker's `last_seen` are Unix seconds as the pool reports them.")
async def pool(ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("read"))) -> dict[str, Any]:
    pools: list[dict[str, Any]] = []
    for p in ctx.network.state.pools:
        out = p.model_dump(mode="json")
        for worker, shown in zip(p.workers, out["workers"], strict=True):
            shown["device_ids"] = ctx.fleet.device_ids_for_address(p.address, worker.name) if p.address else []
        pools.append(out)
    return {"pools": pools}


@router.get("/blocks/recent", tags=["bitcoin"], operation_id="getRecentBlocks", summary="The latest blocks on the chain")
async def recent_blocks(ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("read"))) -> dict[str, Any]:
    mine = await _my_block_hashes(ctx)
    return {"blocks": [{**b.model_dump(mode="json"), "yours": b.hash in mine} for b in ctx.network.state.recent_blocks]}


@router.get("/blocks/solo", tags=["bitcoin"], operation_id="getSoloBlocks", summary="The latest blocks found by solo pools, newest first",
            description=f"Up to {SOLO_BLOCKS_LIMIT} blocks mempool.space attributes to {', '.join(p.name for p in SOLO_POOLS)}, "
            "with height, time, pool and a mempool.space link. `yours` marks a block that paid one of your addresses (the same rule as "
            "`/blocks/recent`). `available: false` means outside lookups are off (`message` says so); that is not an error and not an empty list. "
            "`failed_pools` names pools that could not be read, and `stale: true` means a refresh failed and `blocks` is the last good list. "
            "If nothing could be read at all the answer is a 502 error. The list is cached for 30 minutes. Demo mode returns synthetic blocks.")
async def solo_blocks(ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("read"))) -> dict[str, Any]:
    result = await ctx.solo_blocks.get()
    mine = await _my_block_hashes(ctx)
    flagged = result.model_copy(update={"blocks": [b.model_copy(update={"yours": b.hash in mine}) for b in result.blocks]})
    return {**flagged.model_dump(mode="json"), "pools": [{"slug": p.slug, "name": p.name} for p in SOLO_POOLS], "limit": SOLO_BLOCKS_LIMIT}


@router.get("/blocks/found", tags=["bitcoin"], operation_id="getBlocksFound", summary="Blocks that paid one of your addresses (hopefully a long list)",
            description="The permanent list, newest first; `ts` is the block's own time and `reward_sats` its reward in satoshis. `device_id` names a miner "
            "only when exactly one miner reported the paying address as its payout address when the block was recorded; otherwise it is null, "
            "because a block pays an address. `data.pool` is the pool name the chain source shows for the block, or null. "
            "A miner's own block counter going up is a `block_found` event with `data.source` set to `device`.")
async def blocks_found(ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("read"))) -> dict[str, Any]:
    blocks = await ctx.store.list_blocks_found()
    return {
        "count": len(blocks), "total_reward_sats": sum(b.get("reward_sats") or 0 for b in blocks), "blocks": blocks,
        # Found blocks later replaced on the chain: kept as history, not counted.
        "orphaned": await ctx.store.list_blocks_found(orphaned=True),
    }


@router.get(
    "/odds",
    tags=["bitcoin"],
    operation_id="getOdds",
    summary="Your chance of finding a block, expected cost, and 'what if' calculations",
    description="With no parameters it uses your live fleet hashrate and the current difficulty. Add `hashrate_ths` and/or `difficulty` "
    "to ask 'what if I had 50 TH/s?' or 'what if difficulty doubles?'. `growth` models the network growing by that fraction per year "
    "(0.3 = 30%). `horizons.ten_minutes` gives Next 10 minutes: a fixed 600-second Poisson window, not the chance of winning "
    "the very next network block. Bitcoin targets 10-minute blocks; the exact future block time is unknown. "
    "Units: `hashrate` and `network_hashrate` are H/s, `difficulty` is a plain number, `expected_seconds`, `median_seconds` and `horizons.*.seconds` are seconds, "
    "`probability` is a fraction from 0 to 1, and `economics` amounts are in `economics.currency`, with `price_per_kwh` the price of one kWh. "
    "`as_of` says how old the inputs are: `computed_at` is this answer's time, `difficulty_at` (Unix seconds) and `difficulty_stale` come from the network source "
    "(both null for a what-if difficulty).",
)
async def odds(
    hashrate_ths: float | None = Query(None, ge=0, allow_inf_nan=False, description="Hashrate in TH/s to use instead of your fleet's"),
    difficulty: float | None = Query(None, gt=0, allow_inf_nan=False),
    power_w: float | None = Query(None, ge=0, allow_inf_nan=False, description="Power draw in watts to cost against"),
    growth: float | None = Query(None, ge=-0.9, le=10, allow_inf_nan=False),
    ctx: AppContext = Depends(get_ctx),
    _: Principal = Depends(require("read")),
) -> dict[str, Any]:
    summary = ctx.fleet.summary(fresh=True)
    work_hashes, work_blocks = ctx.fleet.work
    found = await ctx.store.list_blocks_found()
    return build_odds(
        summary, ctx.network.state, ctx.settings.current, work_hashes=work_hashes, expected_blocks_of_work=work_blocks,
        blocks_found=len(found), hashrate_hs=None if hashrate_ths is None else hashrate_ths * 1e12, difficulty=difficulty,
        power_w=power_w, growth=growth,
    )


# ------------------------------------------------------------------------------------------ sources


class SourceBody(BaseModel):
    kind: str = Field(description="bitcoin_core | public_pool | ckpool | mempool_space")
    name: str | None = Field(None, max_length=60)
    url: str | None = Field(None, max_length=300)
    secret: dict[str, str] = Field(default_factory=dict, description="Write-only. bitcoin_core: {rpc_user, rpc_password}")
    options: dict[str, Any] = Field(default_factory=dict, description="bitcoin_core: {cookie_path}")
    enabled: bool = True


class SourcePatch(BaseModel):
    name: str | None = None
    url: str | None = None
    secret: dict[str, str] | None = Field(None, description="Send to replace; omit to keep the stored secret; {} to clear")
    options: dict[str, Any] | None = None
    enabled: bool | None = None


SOURCE_HELP: dict[str, dict[str, Any]] = {
    "bitcoin_core": {
        "title": "Bitcoin Core node (RPC)",
        "url_example": "http://umbrel.local:8332",
        "secret_fields": [{"name": "rpc_user", "label": "RPC user name"}, {"name": "rpc_password", "label": "RPC password", "secret": True}],
        "option_fields": [{"name": "cookie_path", "label": "Cookie file (alternative to user/password, same computer only)"}],
        "gives": ["sync status", "peers", "mempool", "your own difficulty and height", "recognising a block you find"],
        "where_to_find_login": " ".join(LOGIN_RECIPE[:2]),
    },
    "public_pool": {
        "title": "Public Pool (Umbrel / Start9 / self-hosted solo pool)",
        "url_example": "http://umbrel.local:2019",
        "secret_fields": [],
        "gives": ["network height and difficulty", "your workers' pool-side hashrate", "best shares", "blocks found by the pool"],
        "where_to_find_login": "No login. Use the pool's web/API port (Umbrel: 2019), not the stratum port (2018).",
    },
    "ckpool": {
        "title": "ckpool solo (solo.ckpool.org or your own)",
        "url_example": "https://solo.ckpool.org",
        "secret_fields": [],
        "gives": ["pool-side hashrate per worker", "best share ever", "last share time"],
        "where_to_find_login": "No login. Your payout address is the account; stats appear after your first share.",
    },
    "mempool_space": {
        "title": "mempool.space or your own mempool",
        "url_example": "https://mempool.space  or  http://umbrel.local:3006",
        "secret_fields": [],
        "gives": ["difficulty, height, halving, difficulty adjustment estimate", "fees", "BTC price", "recent blocks"],
        "where_to_find_login": "No login.",
    },
}


def _public(src: Source) -> dict[str, Any]:
    out = src.model_dump(mode="json")
    out["url"] = hide_url_login(src.url)  # an address saved earlier with a login in it is never returned
    return out


def _refuse_url_login(url: str | None) -> None:
    if url_has_login(url):
        raise bad_request(URL_LOGIN_MESSAGE, URL_LOGIN_HINT)


@router.get("/sources/kinds", tags=["sources"], operation_id="listSourceKinds", summary="The kinds of node/pool/data sources you can add, with what each needs")
async def source_kinds(_: Principal = Depends(require("read"))) -> dict[str, Any]:
    return {"kinds": [{"kind": k, "label": SOURCE_CLASSES[k].label, **SOURCE_HELP.get(k, {})} for k in SOURCE_CLASSES if k != "demo"]}


@router.get("/sources", tags=["sources"], operation_id="listSources", summary="Configured nodes, pools and data sources with their health")
async def list_sources(ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("read"))) -> dict[str, Any]:
    health = {h.id: h for h in ctx.network.state.sources}
    items = []
    for s in await ctx.store.list_sources():
        h = health.get(s.id)
        items.append({**_public(s), "health": h.model_dump(mode="json") if h else None})
    implicit = [{"id": h.id, "kind": h.kind, "name": h.name, "implicit": True, "health": h.model_dump(mode="json")} for h in ctx.network.state.sources if h.implicit]
    return {"sources": items, "implicit": implicit}


@router.post("/sources/test", tags=["sources"], operation_id="testSource", summary="Try a source without saving it (the wizard's Test button)",
             description="When a Bitcoin node refuses or does not answer, `refusal` says why (`needs_login`, `computer_not_allowed`, `unreachable` or `cookie_unreadable`) "
             "and what to change; it never contains a login.")
async def test_source(body: SourceBody, ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("admin"))) -> ConnectionTest:
    return await ctx.network.test_source(body.kind, body.url, body.secret, body.options)


@router.post("/sources", tags=["sources"], operation_id="addSource", summary="Add a node, pool or data source (admin)",
             description="The connection is tested first and the source is saved only if it works, unless `?force=true`. "
             "With `enabled: false` the source is saved switched off without any network contact (`test` is null); "
             "use `POST /sources/test` to try it, then enable it with `PATCH /sources/{id}`. "
             "A refused connection returns 422 `connection_failed` with the same `refusal` under `error.details`.")
async def add_source(body: SourceBody, force: bool = False, ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("admin"))) -> dict[str, Any]:
    if body.kind not in SOURCE_CLASSES or body.kind == "demo":
        raise bad_request(f"Unknown source type {body.kind!r}.", "Valid: " + ", ".join(k for k in SOURCE_CLASSES if k != "demo"))
    _refuse_url_login(body.url)
    result: ConnectionTest | None = None
    if body.enabled:
        result = await ctx.network.test_source(body.kind, body.url, body.secret, body.options)
        if not result.ok and not force:
            raise ApiError(422, "connection_failed", result.message, " ".join(result.hints) or None, result.model_dump())
    try:
        src = await ctx.network.add_source(body.kind, body.name or "", body.url, body.secret, body.options, enabled=body.enabled)
    except ValueError as e:
        raise bad_request(str(e)) from e
    return {"source": _public(src), "test": result.model_dump() if result else None}


@router.patch("/sources/{source_id}", tags=["sources"], operation_id="updateSource", summary="Edit a source (admin)")
async def update_source(source_id: str, body: SourcePatch, ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("admin"))) -> dict[str, Any]:
    src = await ctx.store.get_source(source_id)
    if src is None:
        raise not_found("That source")
    data = body.model_dump(exclude_unset=True)
    _refuse_url_login(data.get("url"))
    saved_cookie = src.options.get("cookie_path")
    saved_host = node_host(src.url)
    for k in ("name", "url", "options", "enabled"):
        if k in data and data[k] is not None:
            setattr(src, k, data[k])
    cookie = src.options.get("cookie_path")
    if src.kind == "bitcoin_core" and cookie:
        if cookie != saved_cookie:
            try:
                await check_cookie_option(src.options)
            except SourceError as e:
                raise bad_request(str(e)) from e
        elif node_host(src.url) != saved_host:  # a saved cookie path stays with the node it was set up for
            src.options = {k: v for k, v in src.options.items() if k != "cookie_path"}
    await ctx.store.save_source(src, secret=data.get("secret"))
    await ctx.network.reload_sources()
    ctx.network.refresh_soon()
    return {"source": _public((await ctx.store.get_source(source_id)) or src)}


@router.delete("/sources/{source_id}", tags=["sources"], operation_id="deleteSource", summary="Remove a source (admin)")
async def delete_source(source_id: str, ctx: AppContext = Depends(get_ctx), _: Principal = Depends(require("admin"))) -> dict[str, bool]:
    if source_id == PUBLIC_SOURCE_ID:
        raise bad_request("The built-in public data source is controlled by Settings > Data sources > 'Use public data'.")
    if not await ctx.store.delete_source(source_id):
        raise not_found("That source")
    await ctx.network.reload_sources()
    ctx.network.refresh_soon()  # the merged picture drops the removed source on the next round
    return {"ok": True}
