"""Documentation written *for AI agents*: `llms.txt` and the machine-readable agent guide.

Kept in one place so the file in the repo root, the copy the server serves at `/llms.txt`, and the
JSON from `/api/v1/agent/guide` can never drift apart.
"""

from __future__ import annotations

from typing import Any

from bsmm import __version__

REPO = "https://github.com/smokeysrh/bitcoin-solo-miner-monitor"

SETUP_PREFLIGHT: list[str] = [
    f"Read {REPO}/blob/main/AGENTS.md and choose the official platform artifact from {REPO}/releases/latest: Windows installer, GitHub release wheel for pipx, or the GHCR image for Docker. Use the release wheel URL rather than a bare PyPI package name.",
    "Before an upgrade, back up the app database and preserve its encryption key, data directory or Docker volume, settings and miner configuration. Legacy v0.9.x migrate-legacy imports miner hosts, ports and names; preserve the old data for historical telemetry.",
    "On v1.1.2 startup, existing v1.1.1 data gains history-count columns and recognized old notification credentials move from config into encrypted storage. Keep the same key and exact credentials. If credential repair refuses startup, preserve the data and matching key for recovery instead of resetting them. Old database pages and backups still need protection.",
    "After launch, read this running server's /llms.txt or /api/v1/agent/guide. Check /api/v1/meta, set authentication for the network before sharing access, and use the least scope needed. Start with monitoring only.",
    "Preserve existing settings. Ask only for missing RPC credentials, electricity price or alert preferences. Have the user enter secrets through secure app fields; keep passwords, tokens, RPC credentials and wallet addresses out of chat and logs.",
    "For CLI preflight, bsmm discover --cidr 192.168.1.0/24 --json scans without adopting; substitute the user's private range. Show candidates and wait for confirmation. bsmm setup --yes scans again and can adopt all new miners and connect a discovered Public Pool without asking. Use it only after approval of that behavior and range; for specific-device approval use the API flow below. --yes skips the password prompt, so arrange authentication first. Setup output may contain an admin token: protect it and use a read token after setup.",
]

SETUP_RECIPE: list[dict[str, Any]] = [
    {"step": 1, "goal": "Learn what this server is and how far setup has got",
     "request": {"method": "GET", "path": "/api/v1/meta"}, "notes": "No login needed. Look at auth.mode and setup.*"},
    {"step": 2, "goal": "Get a token (only if auth.mode is 'password')",
     "request": {"method": "POST", "path": "/api/v1/auth/tokens", "body": {"name": "my agent", "scope": "admin"}},
     "notes": "For setup only: needs an admin session or an existing admin token. On the server itself you can run: bsmm token create --name setup --scope admin. For monitoring use --scope read instead. Protect token output; never paste it into chat or logs."},
    {"step": 3, "goal": "Find the user's miners",
     "request": {"method": "POST", "path": "/api/v1/discovery", "body": {}},
     "notes": "Returns a job id. Poll GET /api/v1/discovery/{id} until status is 'finished' (about 20 s). Only private networks are scanned. "
              "If the server runs in Docker bridge mode pass the user's LAN, e.g. {\"cidrs\": [\"192.168.1.0/24\"]}."},
    {"step": 4, "goal": "Start monitoring what was found",
     "request": {"method": "POST", "path": "/api/v1/discovery/{id}/adopt", "body": {}},
     "notes": "Show the miner and node/pool candidates and wait for confirmation before adopting. An empty body adds every new non-duplicate miner; pass keys containing only approved host:port values to select miners. Add one approved miner by hand with POST /api/v1/devices {\"host\": \"192.168.1.50\"}."},
    {"step": 5, "goal": "Connect the user's Bitcoin node or solo pool (optional but recommended)",
     "request": {"method": "POST", "path": "/api/v1/sources", "body": {"kind": "public_pool", "url": "http://umbrel.local:2019"}},
     "notes": "The discovery result lists likely candidates under 'sources'. kinds: bitcoin_core (needs rpc_user/rpc_password in 'secret'), public_pool, ckpool, mempool_space. "
              "Connect only the approved source. Ask for missing node credentials through secure app fields; never guess or expose them in chat. "
              "A found node that refuses the app carries 'refusal' in the discovery result: follow the refusal flow below."},
    {"step": 6, "goal": "Set the electricity price so costs are right",
     "request": {"method": "PATCH", "path": "/api/v1/settings", "body": {"energy": {"price_per_kwh": 0.12}}}, "notes": "Example only: preserve an existing tariff or ask for the missing price. Currency units are the user's local currency."},
    {"step": 7, "goal": "Set up an alert channel",
     "request": {"method": "POST", "path": "/api/v1/notifications/channels", "body": {"kind": "ntfy", "name": "Phone", "config": {"topic": "pick-a-secret-topic"}}},
     "notes": "Preserve existing channels or ask which destination the user wants. GET /api/v1/notifications/channel-types lists every kind and its fields. After agreement, POST /api/v1/notifications/channels/{id}/test."},
    {"step": 8, "goal": "Protect the dashboard (recommended if others share the network)",
     "request": {"method": "POST", "path": "/api/v1/auth/password", "body": {"new_password": "<enter securely>"}}, "notes": "Do this before exposing the server to an untrusted network. Preserve existing authentication; enter the password through secure app fields. Use a read-scoped token for monitoring after setup."},
    {"step": 9, "goal": "Verify",
     "request": {"method": "GET", "path": "/api/v1/overview"}, "notes": "One call with fleet totals, odds, network, alerts, events. Also check the dashboard, GET /api/v1/health and GET /api/v1/system/diagnostics. Return the dashboard URL and a plain-English report; identify anything unavailable."},
]

#: Discover -> see the reason -> add with the user's login -> test -> done, for a found node that refuses the app.
NODE_REFUSAL_FLOW: list[str] = [
    "Discover: POST /api/v1/discovery, then GET /api/v1/discovery/{id} until status is 'finished'. Each bitcoin_core entry under 'sources' that refused the app or did not answer carries 'refusal' with reason, title, message, next_step, hints, ask_user_for and api_steps. An entry with already_configured true is a node the app already uses: it has no refusal, so do not ask for its login again; read GET /api/v1/node or the source health for its state.",
    "Read refusal.reason. needs_login: the node answered 401, so it wants a correct RPC user name and password. computer_not_allowed: the node's rpcallowip setting leaves this computer out, so no login can help until the user changes it. unreachable: nothing usable answered at that address. cookie_unreadable: the app could not read the node's cookie file and never contacted the node; Bitcoin Core deletes that file when it stops, so start the node first.",
    "Tell the user refusal.next_step in plain words. Only the user can change the node's settings or read its login; wait until they say it is done. Never guess logins.",
    "Ask for each field in refusal.ask_user_for (rpc_user, rpc_password; the list is empty for unreachable and cookie_unreadable) through secure app fields. The login is write-only: it is never returned, echoed or logged, and the placeholders in api_steps are not a login.",
    "Test without saving: POST /api/v1/sources/test (MCP: configure_source with test_only=true). needs_login and computer_not_allowed have two api_steps: send the first body with the placeholders replaced by the user's login. unreachable has one api_step, a re-check with no login: after the user says the network or node is fixed, send it unchanged; the reply is what the node answers now, so continue from that reply's refusal.reason. cookie_unreadable has none: after the node runs or the cookie path is fixed, read GET /api/v1/node. A failed test returns a new refusal: repeat from its reason.",
    "Add after the user approves, once a test with their login succeeds: POST /api/v1/sources with the second api_steps body (a refused add returns 422 connection_failed with the same refusal under error.details). Then GET /api/v1/node should show reachable true and refusal null. Report the result in plain English.",
]

#: Read-only data feed for another program (a dashboard, a home-automation hub, a script): token, scope check, endpoints, intervals.
DATA_FEED_RECIPE: list[dict[str, Any]] = [
    {"step": 1, "goal": "Check how this server is protected",
     "request": {"method": "GET", "path": "/api/v1/meta"},
     "notes": "Anyone can call it. A valid token is always checked first and gives its own scope. Without one, auth.mode 'password' with auth.public_read false answers 401 auth_required, "
              "auth.mode 'password' with auth.public_read true answers GET calls as public read, and auth.mode 'none' answers every call as admin: any computer on the network can do everything. "
              "Ask the user to set a password (Settings > Security, or bsmm password) before another app gets access."},
    {"step": 2, "goal": "Create a read token for the app",
     "request": {"method": "POST", "path": "/api/v1/auth/tokens", "body": {"name": "my app", "scope": "read", "expires_days": 365}},
     "notes": "Needs an admin session or admin token, so the user does this step. On the server itself: bsmm token create --name \"my app\" --scope read --days 365. "
              "The token is shown once. Keep it in the app's secret store, out of logs and chat. Send it on every call as 'Authorization: Bearer <token>'."},
    {"step": 3, "goal": "Confirm the token and its scope",
     "request": {"method": "GET", "path": "/api/v1/auth/me"},
     "notes": "Expect scope 'read' and via 'token', which shows the server accepted the token. via 'public' or 'none' shows the token was absent or not accepted and a fallback answered (public read, or no password): data still flows. "
              "An app that must be sure its token works requires via 'token' and asks the user for a new token otherwise. "
              "401 auth_required: the token is wrong, revoked or expired and no fallback applies (password mode with auth.public_read false, as GET /api/v1/meta reports); stop and ask the user for a new one."},
    {"step": 4, "goal": "Miners: state, readings, shares, firmware (every 30 to 60 s)",
     "request": {"method": "GET", "path": "/api/v1/devices"},
     "notes": "One entry per miner: id, name, model (model_override replaces it when set), status, status_since, last_seen_at, consecutive_failures, firmware, hashrate_smooth_hs (about 45 s), "
              "and telemetry with ts, hashrate_hs, hashrate_1m_hs (null when the firmware leaves it out), temp_asic_c, power_w, efficiency_j_th, uptime_s, best_diff, shares_accepted, shares_rejected. "
              "One miner: GET /api/v1/devices/{id}. Skip POST /api/v1/devices/{id}/poll: the app already reads each miner."},
    {"step": 5, "goal": "Fleet totals (every 30 to 60 s)",
     "request": {"method": "GET", "path": "/api/v1/fleet"},
     "notes": "updated_at is the server's clock at the moment of the call: use it as 'now' when you work out how old other times are."},
    {"step": 6, "goal": "History for one miner (about every minute)",
     "request": {"method": "GET", "path": "/api/v1/devices/{id}/history?range=30m&step=60&metrics=hashrate_hs,temp_asic_c,power_w"},
     "notes": "t is a list of Unix seconds and series.<metric> is a list of the same length; null is a gap. Fleet totals: GET /api/v1/fleet/history?range=30m&step=60&metrics=hashrate_hs,power_w."},
    {"step": 7, "goal": "Pool: workers, pool-side hashrate, last share (every 60 s)",
     "request": {"method": "GET", "path": "/api/v1/pool"},
     "notes": "pools[].workers[].device_ids lists the miners that use that payout address and worker name (empty: no match; two or more: miners share the name). "
              "Also name, checked_at, reachable, error, hashrate_hs (your address), pool_hashrate_hs (whole pool) and last_share."},
    {"step": 8, "goal": "Odds and power cost (every 60 s)",
     "request": {"method": "GET", "path": "/api/v1/odds"},
     "notes": "horizons.day.probability and horizons.year.probability (fractions 0 to 1), expected_seconds, hashrate (H/s used), economics.price_per_kwh, economics.power_w, economics.cost_per_day, economics.currency, as_of."},
    {"step": 9, "goal": "Network and node (every 60 s)",
     "request": {"method": "GET", "path": "/api/v1/network"},
     "notes": "height, difficulty, network_hashrate_hs, epoch (next_retarget_height, blocks_remaining, estimated_change_pct, estimated_date, seconds_remaining), stale, field_sources, updated_at. "
              "Your node: GET /api/v1/node gives configured, synced, node.blocks, node.headers, node.connections, node.checked_at."},
    {"step": 10, "goal": "Blocks you found: the permanent list (every 1 to 5 minutes)",
     "request": {"method": "GET", "path": "/api/v1/blocks/found"},
     "notes": "blocks[]: height, ts, hash, address, reward_sats, device_id, source, data.pool. device_id is set only when exactly one miner used the paying address, otherwise null. "
              "orphaned[] holds found blocks the chain later replaced; they are left out of the count."},
    {"step": 11, "goal": "Alerts and the activity log (every 30 to 60 s)",
     "request": {"method": "GET", "path": "/api/v1/alerts/active"},
     "notes": "Each active alert has since, severity, title, device_id. The log: GET /api/v1/events?since=<Unix seconds>&limit=500, newest first, with ts, type, severity, device_id, title, id. "
              "since includes events at exactly that time, so remember the highest id you stored and skip ids you have. More than limit events: follow next_before_id as before_id."},
    {"step": 12, "goal": "Revoke or rotate the token",
     "request": {"method": "DELETE", "path": "/api/v1/auth/tokens/{token_id}"},
     "notes": "Admin only. Rotate: create the new token (step 2), switch the app to it, check last_used_at on the new one in GET /api/v1/auth/tokens, then delete the old one. "
              "From the server: bsmm token list, bsmm token revoke <id>. With auth.public_read false in password mode, a revoked token gets 401 on its next call; with auth.public_read true, its next call falls back to public read and /api/v1/auth/me shows via 'public'."},
]

#: How a consumer tells fresh from stale, how often to ask, what the errors mean.
DATA_FEED_NOTES: list[str] = [
    "A read token can only look, and secrets stay on the server (RPC passwords, bot tokens, webhook URLs, the password). "
    "Responses include miner addresses, payout addresses, settings and the addresses of your sources, so keep the token as private as the dashboard.",
    "How often: the app reads each miner every 10 s by default and its node or pool every 12 to 60 s. Asking more often gives the same numbers. Poll one call at a time and keep the last good answer.",
    "Times are Unix seconds (UTC): ts, since, status_since, last_seen, last_share and every name ending in _at or _ts. The exception is estimated_date (in epoch and halving), which is ISO 8601 text. Work out an age as server now minus the time, with server now taken from GET /api/v1/fleet updated_at.",
    "A miner is current when its status is online, degraded or paused and telemetry.ts is no older than the larger of 30 s and three polling periods (its poll_interval_s, else settings polling.interval_s). "
    "GET /metrics gives that verdict ready-made as bsmm_device_up (read scope). An offline miner keeps its last reading in telemetry: show it as old, with telemetry.ts and last_seen_at. "
    "null means the miner left that value out; 0 is a real reading.",
    "network.stale is true when the height or difficulty is older than 10 minutes or its source failed its last poll; network.field_sources.<field> gives that value's source, ts and stale. "
    "epoch.seconds_remaining was worked out at network.updated_at, so count down from epoch.estimated_date when it is set. For the pool use checked_at, reachable and error; for the node, node.checked_at and node.reachable.",
    "Units are in the field names: hashrate_hs is H/s, power_w watts, temp_asic_c Celsius, efficiency_j_th J/TH, *_s seconds, *_pct percent, reward_sats satoshis. "
    "In odds, hashrate and network_hashrate are H/s, difficulty is a plain number, probability is a fraction from 0 to 1, and economics amounts are in economics.currency.",
    "Which miner found a block: a block pays an address, so GET /api/v1/blocks/found names a miner only when one miner used that address. A miner's own block counter going up is a block_found event in GET /api/v1/events?type=block_found "
    "with data.source 'device' and its device_id.",
    "Errors are {\"error\": {\"code\", \"message\", \"hint\", \"status\"}}; switch on code. 401 auth_required: no valid token and no fallback applies (password mode with auth.public_read false), so stop and ask the user. 403 insufficient_scope: the token is too weak for that call. "
    "400 invalid_host: use the server's LAN IP address in the URL, or ask the user to list the host name in BSMM_ALLOWED_HOSTS. 404 not_found: the miner was removed. "
    "429 rate_limited exists only on POST /api/v1/auth/login: the data calls are unlimited. 502 or a timeout: keep showing the last good answer with its age and retry later.",
    "Reaching the server from another computer: it listens on every network card, port 8420, by default (BSMM_HOST and BSMM_PORT change that). Use http://<server LAN IP>:8420.",
]

#: The MCP tools, in the order the server registers them. tests/test_agent_docs.py fails if this drifts from the real server.
MCP_TOOLS: list[str] = [
    "get_overview", "list_miners", "get_miner", "get_history", "get_odds", "get_network", "get_node_and_pool", "get_alerts",
    "list_events", "get_insights", "get_diagnostics", "get_settings", "scan_network", "add_discovered_miners", "add_miner",
    "update_miner", "remove_miner", "configure_source",
    "list_notification_channel_types", "create_notification_channel", "update_settings", "create_alert_rule", "send_notification",
]

TASKS: dict[str, str] = {
    "How are my miners doing?": "GET /api/v1/overview, then GET /api/v1/devices",
    "What are my odds of finding a block?": "GET /api/v1/odds (add ?hashrate_ths=50 for a what-if)",
    "What is my chance in the next 10 minutes?": "GET /api/v1/odds: horizons.ten_minutes (seconds=600), also in bsmm odds and MCP get_odds. "
        "This is a fixed-window Poisson chance of at least one block, not the chance of the very next network block. "
        "Bitcoin targets 10-minute blocks; the exact future block time is unknown. Your miner has no memory, so nobody is ever due.",
    "Is anything wrong?": "GET /api/v1/alerts/active and GET /api/v1/insights",
    "A miner's pool or payout settings changed": "Read pool_change in GET /api/v1/devices/{id} (needs a read token); it is empty when nothing waits. "
        "A seen event can still be waiting, so unacked=true can miss it. "
        "GET /api/v1/events?type=pool_settings_changed gives history and old and new values. "
        "Tell the user. "
        "Only after they say it was them, POST /api/v1/events/{event_id}/accept-pool-change (needs a control token). "
        "It updates HashHurdr's record and leaves the miner untouched.",
    "Which blocks did solo pools find lately?": "GET /api/v1/blocks/solo (the latest 20 from mempool.space, newest first; `yours` marks a block that paid one of the user's addresses; "
        "`available: false` means outside lookups are off; a 502 means mempool.space could not be read, which is not the same as no blocks)",
    "A found node refuses the app (401/403)": "Follow the refusal flow: read refusal.reason (needs_login, computer_not_allowed, unreachable, cookie_unreadable) on the node under the discovery result's 'sources', or at GET /api/v1/node, and tell the user refusal.next_step",
    "History / charts": "GET /api/v1/fleet/history?range=24h&metrics=hashrate_hs,power_w",
    "Show my miner data in another app": "Follow the data feed recipe (llms.txt: 'Pull data into another app'; guide keys data_feed_recipe and data_feed_notes): a read token, GET /api/v1/auth/me, then GET calls only",
    "Live updates": "GET /api/v1/stream?topics=device,event,fleet (Server-Sent Events)",
    "Prometheus / Grafana": "GET /metrics",
    "Report a bug": "Attach the output of GET /api/v1/system/diagnostics to a GitHub issue",
}

SAFETY: list[str] = [
    "Ask before deleting data or doing another destructive action. Confirm the target.",
    "Secrets (RPC passwords, bot tokens, webhook URLs) are write-only: they are never returned by any endpoint.",
    "Do not guess node credentials, wallet addresses or passwords. Ask for missing information through secure app fields; keep secrets and addresses out of chat and logs.",
    "Network scans are limited to private address ranges.",
    "Solo mining is a lottery, so keep the odds talk light. Every hash is a fresh ticket: never promise a block and never say the user is due. When available, horizons.ten_minutes (Next 10 minutes) estimates chance over a fixed 600-second window; the next network block can arrive at any time.",
]


def agent_guide(base: str, *, auth_mode: str = "none", demo: bool = False) -> dict[str, Any]:
    return {
        "name": "HashHurdr",
        "version": __version__,
        "summary": "Dashboard and API for solo Bitcoin miners: discovers miners, monitors them, watches the user's node and pool, "
                   "computes block odds and sends alerts.",
        "base_url": base,
        "api_base": f"{base}/api/v1",
        "demo": demo,
        "auth": {
            "mode": auth_mode,
            "how": "Send 'Authorization: Bearer <token>' (or header X-API-Key). When mode is 'none' no credentials are needed.",
            "scopes": {"read": "look only", "control": "scan / add, edit or remove miners in HashHurdr's own list / acknowledge alerts / accept a pool change / custom or test notifications / check for updates / dismiss insights", "admin": "settings, sources, channels, rules, tokens"},
            "create_token_on_server": "bsmm token create --name agent --scope read",
        },
        "setup_preflight": SETUP_PREFLIGHT,
        "setup_recipe": SETUP_RECIPE,
        "node_refusal_flow": NODE_REFUSAL_FLOW,
        "data_feed_recipe": DATA_FEED_RECIPE,
        "data_feed_notes": DATA_FEED_NOTES,
        "common_tasks": TASKS,
        "safety": SAFETY,
        "errors": 'Every error is {"error": {"code", "message", "hint", "status"}}. Switch on code; show message to the user; follow hint.',
        "units": {"hashrate": "H/s (fields end in _hs)", "power": "watts (_w)", "temperature": "Celsius (_c)", "efficiency": "J/TH (_j_th)",
                  "difficulty": "plain number", "time": "Unix seconds"},
        "mcp": {
            "streamable_http": f"{base}/mcp",
            "stdio": f"bsmm mcp --url {base} --token <token>",
            "tools": MCP_TOOLS,
        },
        "links": {"openapi": f"{base}/openapi.json", "interactive_docs": f"{base}/docs", "llms_txt": f"{base}/llms.txt", "source": REPO,
                  "issues": f"{REPO}/issues"},
    }


def _recipe_text(steps: list[dict[str, Any]]) -> str:
    return "\n".join(
        f"{s['step']}. {s['goal']}: `{s['request']['method']} {s['request']['path']}`"
        + (f" with body `{_j(s['request']['body'])}`" if "body" in s["request"] else "")
        + (f"\n   {s['notes']}" if s.get("notes") else "")
        for s in steps
    )


def llms_txt(base: str = "http://localhost:8420") -> str:
    g = agent_guide(base)
    recipe = _recipe_text(SETUP_RECIPE)
    data_feed = _recipe_text(DATA_FEED_RECIPE)
    data_feed_notes = "\n".join(f"- {s}" for s in DATA_FEED_NOTES)
    tasks = "\n".join(f"- {k} -> {v}" for k, v in TASKS.items())
    node_flow = "\n".join(f"{i}. {s}" for i, s in enumerate(NODE_REFUSAL_FLOW, 1))
    preflight = "\n".join(f"- {s}" for s in SETUP_PREFLIGHT)
    safety = "\n".join(f"- {s}" for s in SAFETY)
    return f"""# HashHurdr

> HashHurdr, the Bitcoin Solo Miner Monitor: a self-hosted dashboard, REST API and MCP server for compatible AxeOS and cgminer-API Bitcoin miners. Readings depend on firmware. It discovers miners on the LAN, monitors hashrate, temperature, power and shares, connects to the user's own Bitcoin node and solo pool (Public Pool, ckpool), estimates block odds and sends alerts. Version {__version__}.

This server: {base}
Everything below is also available as JSON at {base}/api/v1/agent/guide.

## Before setup or upgrade

{preflight}

## Set it up for a user

{recipe}

## When a found node refuses the app

{node_flow}

## Pull data into another app (read-only)

{data_feed}

{data_feed_notes}

## Authentication

- Read {base}/api/v1/meta first (no login). If `auth.mode` is `none`, no credentials are needed.
- Otherwise send the token in the `Authorization` header with the `Bearer` scheme. Scopes: `read` < `control` < `admin`.
- On the machine running the app: `bsmm token create --name agent --scope read` prints a token once. Protect that output. Setup may need admin access temporarily; routine monitoring uses read.

## Common tasks

{tasks}

## Safety rules for agents

{safety}

## Conventions

- Field names carry units: `hashrate_hs` (H/s), `power_w`, `temp_asic_c`, `efficiency_j_th`.
- Errors are always `{{"error": {{"code", "message", "hint", "status"}}}}`.
- Live updates: `GET {base}/api/v1/stream?topics=device,fleet,event` (Server-Sent Events).

## Docs

- [OpenAPI schema]({base}/openapi.json): every endpoint with descriptions and examples
- [Interactive API docs]({base}/docs)
- [MCP server]({base}/mcp): streamable HTTP; or run `bsmm mcp --url {base} --token <token>` for stdio
- [Source and issues]({REPO}): attach `GET {base}/api/v1/system/diagnostics` to bug reports

## Optional

- [Prometheus metrics]({base}/metrics)
- [Agent guide as JSON]({base}/api/v1/agent/guide) ({len(g['setup_recipe'])} setup steps)
"""


def _j(obj: Any) -> str:
    import json

    return json.dumps(obj, separators=(",", ":"))
