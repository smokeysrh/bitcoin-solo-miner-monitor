# Changelog

All notable changes to Bitcoin Solo Miner Monitor will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/0.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.7.0] - 2026-12-01

This minor release gives the Bitcoin page network hashrate and difficulty charts, gives the sidebar a bigger Hashling and wordmark, and adds a step-by-step recipe for showing your miner data in another app. It also carries a round of fixes and security hardening. Upgrading needs no database migration.

### Added
- **Network history charts on the Bitcoin page:**
  - The Bitcoin page has a new full-width card, "Network history", after "Next halving". It draws two charts, "Network hashrate" and "Network difficulty" (difficulty is drawn as steps, one per adjustment, carried forward to the current difficulty). A "History range" picker offers 90d, 180d, 1y and 2y. It starts on 1y and remembers your choice in this browser. The card loads when the page opens and when you change the range (PR #172).
  - The card's subtitle reads "Source: mempool.space, checked <date and time>." In demo mode it reads "Demo data." If outside lookups are off or the app is offline and you have no enabled mempool.space source of your own, the card says "Network history is not available", shows the app's message and offers an "Open data source settings" button. If loading fails, it says "Could not load network history" and offers a retry. If a refresh fails after a good load, the last charts stay on screen under a stale notice. A chart with fewer than 2 points says "No history for this range yet". Changing the range clears the old charts while the new range loads (PR #172).
  - If you customised the Bitcoin page layout, see the upgrade notes below to add the card (PR #172).
- **Read-only data feed for other apps:**
  - Another app can now read your miner data with a read token, and an AI agent can follow a new recipe, "Pull data into another app (read-only)". It has 12 steps, from checking `/api/v1/meta` and creating a read token to revoking or rotating it, and 9 notes on freshness, units, time format, errors, polling pace and reaching the server from another computer. You find it in `llms.txt` under that heading, in `GET /api/v1/agent/guide` as `data_feed_recipe` and `data_feed_notes`, and as the common task "Show my miner data in another app" (PR #173).
- **For developers and agents:**
  - New `GET /api/v1/network/history?range=` (operationId `getNetworkHistory`, read scope). `range` is one of `90d`, `180d`, `1y` or `2y`, default `1y`. Any other value is a 400 with the hint "Valid: 90d, 180d, 1y, 2y". The answer has `available`, `message`, `range`, `ranges`, `hashrate` (`t` in Unix seconds, `hashrate_hs`), `difficulty` (`t`, `difficulty`, one point per adjustment plus a last point that carries the current difficulty forward to the newest hashrate time), `source`, `fetched_at`, `stale` and `error`. Series run oldest first and are thinned to about 1500 points each (PR #172).
  - History comes from one request per range to mempool.space (`/api/v1/mining/hashrate/{3m|6m|1y|2y}`), through your own mempool.space source if you added one, otherwise the public one. The only thing sent is the range in the path. Good answers are kept for 30 minutes per range. In demo mode the answer is synthetic and makes no outside call. HashHurdr stores no network history of its own. There is no MCP tool for it (PR #172).
  - `available: false` with a plain `message` means no mempool.space source is in use: outside lookups are off or the app is offline and you have no enabled source of your own, or no mempool.space source exists. A mempool.space source you added yourself and left enabled is used even when outside lookups are off or the app is offline. It is a normal answer, and an empty history is something else. If nothing can be read, the answer is HTTP 502 with code `network_history_unavailable`. If a refresh fails after a good answer, the last answer comes back with `stale: true` and the reason in `error`. Rows that cannot be read are skipped, and a reply with rows but none readable is an error. A failed lookup with nothing kept is tried again on the next call. With public read on, a visitor can call the route (PR #172).
  - `GET /api/v1/pool`: each worker has `device_ids`, the ids of the miners whose last reading uses that payout address and worker name. It is `[]` when none match and lists several ids when miners share a worker name. An offline miner still counts, by its last reading. A pool with no address gives `[]` (PR #173).
  - `GET /api/v1/blocks/found`: `device_id` is filled when exactly one miner reported the paying address as its payout address at the moment the block was recorded. With none or several it stays null. This applies to blocks recorded after the upgrade, and old rows stay as they are. A `device_id` supplied by the caller is kept as before (PR #173).
  - `GET /api/v1/odds`: new `as_of` object with `computed_at` (Unix seconds of this answer), `difficulty_at` (Unix seconds the network source last saw the difficulty) and `difficulty_stale` (true or false). The last two are null for a what-if with your own `difficulty`. `as_of` is present when `available` is true. The odds block inside `GET /api/v1/overview` carries it too, and MCP `get_odds` calls `GET /api/v1/odds` (PR #173).
  - `GET /api/v1/node`: new top-level `synced`. It is true when the node answers without error, has finished its first download and is at most 2 blocks behind its headers. It is false during the first download or when more than 2 blocks behind. It is null when no node is set up, the node is silent, it reports an error (for example still starting), or it has not yet reported block and header counts (PR #173).
  - The OpenAPI descriptions of `/node`, `/pool`, `/blocks/found` and `/odds` now spell out these fields and their time units, and `/odds` also spells out the units of its fields (PR #173).

### Changed
- **Sidebar brand:**
  - The sidebar header is bigger: 80 px tall instead of 64, with Hashling drawn at 64 px instead of 32 and the "HashHurdr" wordmark at about 42 px high. The collapsed sidebar (76 px wide) shows the 64 px Hashling. The small line under the name that showed the instance name ("My solo mining fleet" by default) is gone from the sidebar. The instance name still shows as the Dashboard heading, on the sign-in page and in the page title (PR #171).
- **Hashling blinks more:**
  - The logo now blinks on every stats refresh, meaning whenever the live stats update after the first load. While idle it blinks every 4 to 6 seconds, where it used to blink once after the page loaded. It still blinks on hover and stays still with reduced motion on. The small logo in the top bar on narrow screens blinks on refresh too (PR #171).
- **Saving a setting:**
  - Saving a setting used to make everything poll again. Now miners wake up only when a `polling` or `alerts` setting changed. Data sources (node, pool, mempool.space) are rebuilt only when a `network` setting changed, and a change to `units.currency` refreshes the price and fee figures without rebuilding the sources. Saving theme, layout, energy or similar leaves miners and sources undisturbed. Deleting a source still makes the remaining ones refresh at once. If applying a network change fails, it is logged and the save still succeeds (PR #170).
- **Odds work count:**
  - The "work so far" count behind the odds figures now uses each miner's own check interval. Time credited between two readings is capped at 3 times the interval that miner is actually polled at: its own `poll_interval_s`, otherwise Settings > polling interval, with a floor of 5 s. Before, the cap used the global interval for every miner, so a miner checked every few minutes was under-counted. An outage gap is still capped at 3 intervals, and miners with no interval of their own are unchanged. The count feeds `total_hashes` and the expected-blocks-of-work number in `GET /api/v1/odds` and `GET /api/v1/overview` (PR #163).
- **History requests have a size limit:**
  - `GET /api/v1/fleet/history` and `GET /api/v1/devices/{id}/history` answer 400 `bad_request` "That time range is out of bounds." with the hint "Pick between a minute and five years." when an explicit `start` and `end` window is longer than five years. Before, only `range=` was checked. A tiny `step` over a long window is raised so one answer has at most about 5000 points, and the `step` in the answer shows the step actually used. Normal requests keep their step (a 24h range with `step=60` stays 60) (PR #169).
- **Notification channel details are for admins:**
  - `GET /api/v1/notifications/channels` leaves out `config` (a channel's saved settings, for example an ntfy topic or an email server, sender and recipient) unless the caller is an admin. Read tokens, control tokens and public-read visitors get `id`, `kind`, `name`, `enabled`, `min_severity`, `has_secret` and `created_at`. Admins see the same as before, and so does every caller without a token when no password is set, because those callers are admin then. Secrets were never in this list. The route summary now reads "...(secrets are never shown; channel details are for admins)" (PR #168).
- **Login limits behind a proxy:**
  - This applies when `BSMM_TRUSTED_PROXIES` is set. HashHurdr now reads `X-Forwarded-For` from the right, skips trusted proxies and uses the first other address. Before, it used the left-most entry, which the client can write, so a client could vary it to get a fresh login limit on each try. If the peer is not trusted, there is no header, every entry is trusted, or HashHurdr reaches an entry that is not an IP address before it finds an untrusted address, it uses the connecting peer's address, so users behind that proxy share one limit. A header sent as several lines is read as one list, and the same IPv6 address written differently counts as one client. A new sign-in session records the same address (PR #167).

### Fixed
- **Blocks found while the app was off:**
  - A block found while the app was off, or before the miners had reported, is now checked. Before, if no payout address was known at the first look after start-up, HashHurdr still moved its "blocks checked up to" marker forward, so blocks in that range were never compared with your address. Now it keeps the marker and makes no lookups until an address is known (a saved address in Settings or one a miner reports). Then it checks the held range, 60 blocks per look at most (PR #164).
- **Disabled miners and alerts:**
  - A disabled miner no longer raises alerts or sends reminders. Disabling a miner keeps its last reading for other views, so five alert rules kept treating that frozen reading as live: Temperature high, Fan failure, Hashrate drop, Reject rate and Pool fallback. An alert that was active when the miner was disabled stayed active and kept sending "Still a problem" reminders. These five rules now skip a disabled miner, the alert resolves the normal way and no reminder follows. Other rules are unchanged (PR #165).
- **Avalon identity check:**
  - An Avalon whose chip serial changed at the same address is now caught on every poll. Discovery saves the Avalon's serial, and polling compares it with the DNA in the same poll's `estats` reply, with no extra request. If they contradict, that poll fails with "miner identity changed at this address; remove the old miner and adopt the replacement separately", the same wording AxeOS miners already use. A missing saved serial, a missing DNA or a failed `estats` counts as compatible. Only the Avalon family is checked (PR #166).

### Upgrade notes
- **No removals or renames.** Every API change adds a field or a route, with one exception: `config` in the notification channel list (next item).
- **Notification channel list (PR #168):** a client that reads `channels[].config` from `GET /api/v1/notifications/channels` with a read token, a control token or public read now gets nothing there. Admin access is unchanged.
- **Customised Bitcoin page (PR #172):** a saved layout shows only the cards in it. If you used Customize on the Bitcoin page, add "Network history" in Customize or reset the layout to see it. Everyone else sees it in the default place.
- **Reverse proxy with `BSMM_TRUSTED_PROXIES` (PR #167):** a missing forwarded header, or an entry that is not an IP address and is reached before the first untrusted address, falls back to the proxy's own address, so everyone behind that proxy shares one login limit. Without the variable, login limits work as before.
- **History requests (PR #169):** a `start` and `end` window longer than five years is a 400, and a tiny `step` is raised. The `step` in the answer tells you what was used.
- **Alerts for disabled miners (PR #165):** alerts that are active for a miner that is disabled should resolve once after you upgrade, because the rules stop seeing that miner.
- **Look (PR #171):** the sidebar looks different, with a bigger brand, no instance name line and more blinking.

## [1.6.0] - 2026-11-16

This minor release puts Hashling to work on the dashboard and the wall display, with pop-ups for the good news and the bad. Upgrading needs no database migration.

### Added
- **Hashling pop-ups:**
  - Hashling, the HashHurdr mascot, now pops up on the dashboard and on the wall display when something happens, good or bad: a miner goes offline or comes back, a miner stops hashing, a fan stops, a miner runs hot, hashrate drops (one miner or the whole fleet), many rejected shares, the fallback pool is in use, the node or pool is not answering or is behind the network, a miner needs attention, a pool or payout setting changes, a new best share, and a miner is added (PR #146, PR #157).
  - Several miners going offline at once become one "Several miners offline". Different kinds of trouble arriving together become one "Several things need a look". Several miners added, or several coming back, at once become one pop-up with a count. New best share and found-block pop-ups are never grouped. Pop-ups show one at a time, with a line saying how many more are waiting (PR #146).
  - Alerts that are already active when the page loads do not pop up. Pop-ups are chosen by kind of event: only the events listed in the first bullet, plus the ones named elsewhere in this section, pop up. Other events do not, and neither do custom alert rules (PR #146).
  - "Every miner is hashing" shows once when an outage clears and every enabled miner is back online and hashing (PR #146).
  - On the dashboard only, a pop-up also shows when the setup checklist is completed (once), when notifications are turned on (a channel created switched on, or switched on later), when a test notification is sent, and when a pool change is accepted (PR #146, PR #157).
  - While pop-ups are on, they replace the small notices (toasts) for those events. One exception: adding a miner still shows its small "Added" notice when the pop-up cannot arrive, which is while the app's live connection is down or the app has not finished loading its data yet. With the switch off, the old notices and the old celebration dialog come back (PR #146, PR #157).
- **Found block:**
  - When a found block is confirmed on the chain, the dashboard celebration now shows Hashling with the line "The pool confirmed a real block. Somebody hold my hard hat!". A miner's own block counter on its own does not count, and that still gets the old dialog. On the wall display, a Hashling pop-up shows for 60 seconds instead of the dialog, and the confetti plays unless reduced motion is on (PR #146).
- **Hashling without a pop-up:**
  - Hashling appears on the setup wizard's first page ("Welcome to HashHurdr") and last page ("You are set"). He is also in the empty "No miners yet" state on the Miners page and the dashboard Miners widget: "Nothing here yet. Add a miner and I'll keep an eye on it." (PR #146).
  - The Odds page has one line from him: "Every hash is a fresh ticket. I'm a very busy optimist." (PR #146).
  - The logo blinks once a few seconds after the page loads and again when you hover over it. It never blinks with reduced motion on (PR #146).
- **Settings for pop-ups:**
  - New switch in Settings > Appearance > "Layout & motion": "Hashling pop-ups", on by default. When an admin changes it, it is saved on the server and a wall display follows it the next time it loads. Other sessions (read or control access) keep it on their own device. Turning it off clears any waiting pop-ups straight away on that screen. With the in-app "Reduce motion" switch or your device's reduced-motion setting on, pop-ups still appear but do not hop (PR #146).
- **Version in the sidebar:**
  - The sidebar shows the app version (for example "v1.6.0") to the right of the Collapse button. It is hidden when the sidebar is collapsed or the version is unknown (PR #149).
- **Update check switch:**
  - New switch in Settings > About: "Check for updates automatically", on by default. Only an admin can change it (PR #151).
  - With it off, HashHurdr stops its daily check and only checks when you press "Check for updates". The About page then says "Automatic checks are off. The Check for updates button still works." until you press the button (PR #151).
  - Each check is one anonymous request to GitHub, which sees your IP address and the app name and version. What comes back is the newest version number and a release link. Nothing installs by itself. `BSMM_NO_UPDATE_CHECK=1`, `BSMM_OFFLINE=1` and demo mode still block every check, the button included (PR #151).
- **For developers and agents:**
  - New settings `network.check_for_updates` (PR #151) and `ui.hashling_popups` (PR #146), both true by default. With `network.check_for_updates` off, `GET /api/v1/system/update` returns the last saved result and contacts no one (PR #151).
  - The update result is now checked before use: `latest` is a normal version number, `url` falls back to the releases page, and redirects are not followed. A normal GitHub answer that holds no usable release sets `error` to "GitHub's reply was not a usable release. Try again later", and a reply over 256 KiB sets it to "GitHub's reply was too big to read. Try again later". Other failures set their own error message (PR #151).

### Changed
- **Update check:**
  - The release notes text from GitHub is no longer stored or returned. The "See what is new" link only opens a page in the project's own GitHub repository, and otherwise falls back to its releases page. "You are up to date." only shows after a check has actually run. Read-only sessions now see the "Check for updates" button greyed out (PR #151).
- **Confetti:**
  - The celebration confetti now also stops when your device's reduced-motion setting is on. Before, only the in-app "Reduce motion" switch stopped it (PR #146).
- **Pool change guidance:**
  - In Settings > General, the "Mark offline after" hint now reads "Checks in a row before a miner counts as offline, or before a changed pool or payout setting raises an alert." (PR #145).
  - The agent guide and the bundled agent skill now tell agents to read `pool_change` on the miner (a waiting change can already be marked seen, so filtering for unseen alerts can miss it), tell the user, and accept only after the user says it was them, never on their own (PR #145).
  - The "not found" hint from `POST /api/v1/events/{event_id}/accept-pool-change` now says to read the miner again with `GET /api/v1/devices/{id}` and use the event id in its `pool_change` (PR #148).
- **Docs:**
  - The README and the security notes describe the anonymous update check and how to turn it off (Settings > About or `BSMM_NO_UPDATE_CHECK=1`) (PR #151).

### Fixed
- **Demo mode:**
  - "Find a block" works again after the first time on the same demo server. Before, it only worked once. After 1000 pretend blocks the demo says "The demo has run out of pretend blocks."; start the demo again for a fresh batch. For developers, `POST /api/v1/demo/scenario` with the block scenario now also returns the `height`, and running out answers HTTP 409 with code `demo_blocks_exhausted` (PR #146).

### Removed
- **Update notes (for developers and agents):**
  - The `notes` field is removed from `GET /api/v1/system/update` and `POST /api/v1/system/update/check`, so anything reading it will no longer find it. Results saved by older versions lose it on first start (PR #151).

## [1.5.0] - 2026-11-16

This minor release makes HashHurdr monitor-only: look, don't touch. The hurd gets a new alert for when a miner's pool or payout settings change.

### Added
- **Pool or payout change alert:**
  - New built-in alert rule "Pool or payout settings change", on by default and critical. It fires when a miner reports a pool address, port or payout address different from what HashHurdr has on record, for the primary or a fallback pool, including a fallback pool appearing or disappearing. The worker name and the pool password are ignored (PR #143).
  - The first reading of each miner, including the first one after upgrading to 1.5.0, is recorded quietly with no alert (PR #143).
  - A change has to show up on several polls in a row before it counts, the same number as the "offline after failures" setting (3 by default). A one-off odd reading, an empty pool list or a miner that drops off does not set it off (PR #143).
  - The alert goes out through your existing notification channels. Notifications shorten payout addresses (first 8 and last 6 characters) and the dashboard shows full values. Pool passwords never appear. Switching the rule off stops its notifications, while the badge and event still appear (PR #143).
- **On the miner:**
  - The miner shows a "Pool or payout changed" badge and a notice with Before and After. The notice says that if this was not you, fix it in the miner's own settings page. If it was you, "This was me: accept" makes HashHurdr record the settings it last confirmed as normal and clears the notice. Nothing is sent to the miner, and accepting needs control access. With no password set, everyone using the app has control access (PR #143).
  - A waiting change stays waiting if the miner goes back to the recorded settings, and cleanup of old events never deletes it. If a newer, different change is confirmed before you answer, it replaces the earlier one. The earlier alert is marked as seen and can no longer be accepted, a new alert compares the settings HashHurdr has on record with the newest settings, and the badge and notice show that newest change. Marking an alert as seen does not clear the badge; only accepting does (PR #143).
  - In demo mode, a "Change a miner's pool" button shows the alert (PR #143).
- **For developers and agents:**
  - New `POST /api/v1/events/{event_id}/accept-pool-change` (needs the `control` scope). Miner data gains a `pool_change` field, and there is a new event type `pool_settings_changed`. There is no MCP tool for accepting (PR #143).

### Removed
- **Monitor-only:**
  - HashHurdr now reads from your miners and never changes them. AxeOS miners only get read requests, and cgminer-API miners only get read commands (PR #141, PR #142).
  - Kept: every reading and view (including pool, fan and frequency), events, discovery, adding, editing and removing miners in HashHurdr's own list, alerts and notifications, the wall display, and export/import. Token access levels keep their names (`read`, `control`, `admin`) (PR #141, PR #142).
- **Buttons and screens:**
  - The Restart, Flash to identify, Pause mining and Resume mining buttons are gone, on the miner page and in the Miners list row menu. Select mode and bulk actions on the Miners page are gone too (PR #141).
  - The Tuning tab with its frequency, voltage and fan controls is gone. The read-only frequency and fan readings stay on the miner's Overview (PR #141).
  - The pool editor is gone. Pool settings are still shown, read-only (PR #141).
  - The Settings > Safety page, the per-miner "Allow control from this app" switch and the "Changes made from this app" card on the Activity tab are gone (PR #141).
- **Restarting status:**
  - The "Restarting" status (shown after a restart from the app) is gone. A miner that reboots goes through the normal missed-reading and offline handling, and the restart is still detected and recorded as a restart event, as before. The "A miner restarts" alert rule is off by default, and that did not change (PR #142).
- **API and MCP (for developers and agents):**
  - Removed `POST /api/v1/devices/{id}/actions/{action}`, `POST /api/v1/devices/actions` and `GET /api/v1/devices/{id}/tuning`. Callers now get 404 or 405 (PR #142).
  - Removed the MCP tools `restart_miner`, `identify_miner`, `run_miner_action` and `run_bulk_action` (PR #142).
  - A miner's `capabilities` list, in REST miner responses and in the MCP `list_miners` and `get_miner` results, now only contains `scoreboard` and `history`. The eight control values `restart`, `identify`, `pause`, `set_pool`, `set_fan`, `set_frequency`, `set_voltage` and `set_hostname` are removed. Saved miners and config imports that still list them keep loading, and those entries are skipped (PR #142).
  - Settings no longer have a `safety` section, and miner data no longer has `allow_control`. Anything reading these fields will no longer find them. Requests that still send them are accepted and the fields are ignored (PR #142).
  - Old saved settings and config exports that still contain `safety` or `allow_control` still load, and those values are ignored (PR #142).

### Changed
- **Upgrading:**
  - Upgrading keeps all your data. On its first start, 1.5.0 adds a new table to the database. After that, 1.4.x will refuse to open the database, with a plain message and nothing changed. To go back to 1.4.x, restore the backup you made before upgrading (PR #143).
- **Docs:**
  - The README, the security notes and the agent guide now describe HashHurdr as monitor-only, and the agent guide covers the pool and payout alert (PR #142, PR #143).

## [1.4.2] - 2026-11-14

This tiny patch release makes sure HashHurdr keeps its Night Shift fonts when the server cannot be reached, and retakes the README screenshots. Same hurd, same look.

### Fixed
- **Offline fonts:**
  - When the server cannot be reached, the bundled Night Shift fonts now load from a saved copy, in a normal browser tab as well as when HashHurdr is installed as an app on a phone or computer. Before, they were never saved for offline use, so the saved offline page could show your device's own fonts instead (PR #137).
  - The fonts are still fetched from the server first whenever it is reachable, and a fresh copy is saved each time (PR #137).

### Changed
- **Docs:**
  - The README screenshots are retaken on v1.4.1 with the HashHurdr name and the Night Shift look, in demo mode with a simulated fleet (PR #138).

## [1.4.1] - 2026-11-13

This patch release tidies up the Night Shift look from 1.4.0, with the light theme getting the most fixes, and points the install guide at the latest release. Easier on the eyes, same hurd.

### Changed
- **Charts:**
  - Charts where each line is a metric (the dashboard charts and the small hashrate chart on its top card, a single miner's detail charts, Analytics in whole-fleet mode and the wall display chart) now draw hashrate and best share in the brand kit's chart orange instead of your accent colour. In the light theme the chart orange is a darker orange that is easier to see on white (PR #135).
  - On those charts, with the default orange accent, hashrate and best share look the same as before in dark and Black. If you picked a custom accent colour, those two lines no longer follow it. The small trend lines on miner tiles and in the miners table still use your accent colour for miners that are running normally (PR #135).
  - Other lines on those charts changed colour too, in dark and Black as well. Fan speed and WiFi moved from bright cyan to the kit's teal. Board temperature and core voltage moved from pink to the kit's neutral stone colour, so they no longer look like the frequency and pool latency lines (PR #135).
  - Charts that draw one line per miner (Analytics in each-miner mode and the dashboard Hashrate chart with its Per miner switch on) now take their colours from the kit's chart colours, whatever the metric. The first miner's line uses the kit's chart orange instead of your accent colour. With the default orange accent it looks the same as before in dark and Black, it is a darker orange in the light theme, and it no longer follows a custom accent. Miners two to ten get different colours than before. The colour list has ten colours, so from the eleventh miner the colours repeat in the same order (PR #135).
  - The celebration confetti uses the kit colours (PR #135).
- **Form fields:**
  - Text boxes, dropdowns, text areas and tag fields now show a clearly visible border all the time, in every theme. Before, the stronger border only appeared on hover, and tag fields had the faint one (PR #135).
- **Fallback page:**
  - The page shown when the interface files are missing now uses the Night Shift colours (PR #134).
- **Docs:**
  - The install guide now points to the latest release for the Windows installer and the Python wheel, instead of old v1.1.2 download links (PR #133).
  - The README now says its screenshots were taken on v1.1.2, before the HashHurdr name and Night Shift look, and have not been retaken yet (PR #133).

### Removed
- **Developer tooling:**
  - An old icon generator script that could overwrite the new HashHurdr icons is gone (PR #132).

### Fixed
- **Light theme readability:**
  - The "on" track of a switch and the underline under the selected tab are darker, so they are readable on white (PR #135).
  - The large headline numbers and a few large headings drawn in the orange gradient are darker, so they are readable on white. Dark and Black are unchanged (PR #135).
- **Fonts:**
  - The app now always sends its bundled font files labelled as fonts. On some systems they were sent with the wrong file type (PR #134).

## [1.4.0] - 2026-11-12

This minor release gives the Bitcoin Solo Miner Monitor its new name, HashHurdr, and a Night Shift look, Built for Plebs, By Plebs, with every hash still a fresh ticket.

### Changed
- **Name, logo and icons:**
  - The name you see is now HashHurdr, with the tagline "Built for Plebs, By Plebs" (PR #122).
  - New logo and icons from the approved brand kit: the sidebar logo (dark and light), the top-bar symbol, browser tab icons, phone home-screen and app icons, the Windows installer and app icon, and the README banner. A brand note and the brand policy are in the docs (PR #122).
  - Notifications carry the new name. The email subject prefix is now `[HashHurdr]` (it was `[Solo Miner Monitor]`), and the email sign-off, the Discord webhook sender name and footer, and the ntfy fallback title say HashHurdr too. If you have an email filter on the old subject, update it (PR #122).
  - Nothing technical was renamed: the package `bitcoin-solo-miner-monitor`, the `bsmm` command and service, data and key folders, API paths and fields (apart from the removal below), the Docker image, the Umbrel app id, the Windows install folder and the Start Menu group all stay as they were. An upgrade installs over the existing app in the same place (PR #122).
- **Night Shift look:**
  - New HashHurdr Night Shift colours in all three themes: dark (the default), Black and light. The wall display uses whichever theme you have chosen. Your chosen theme and accent colour are kept (PR #128).
  - Fonts are bundled with the app, with their licences: Saira for headings, Inter for the interface and JetBrains Mono for numbers. The app does not download fonts from the internet (PR #128).
  - Status colours keep their shapes, icons and labels (PR #128).
- **Wording:**
  - The odds, money and glossary screens, the agent guide and the MCP instructions are rewritten as plain lottery talk: every hash is a fresh ticket and nobody is ever "due" (PR #120).

### Removed
- **Break-even Bitcoin price:**
  - The break-even Bitcoin price is gone from the Odds & costs page and the Electricity & value widget. Expected value and electricity cost figures are unchanged (PR #120).
  - The field `economics.break_even_btc_price` is removed from the `/api/v1/odds` response and from the `odds` section of the `/api/v1/overview` response, and so from the MCP tools. Anything reading that field must stop using it (PR #120).

### Fixed
- **Contrast:**
  - In the dark and Black themes, the alert badge had white text on red, which was hard to read. It now has dark text on red and meets the contrast standard (WCAG AA). The light theme badge keeps its white text, which already met the standard (PR #128).
  - In the light theme, the focus ring (the outline around the control you have selected with the keyboard) is darker so it is readable on white (PR #128).

## [1.3.0] - 2026-11-12

This minor release adds a Solo blocks list and guidance for a Bitcoin node that refuses the app, plus wall display, appearance and discovery fixes and security hardening since v1.2.0.

### Added
- **Solo blocks:**
  - A Solo blocks page lists the latest 20 blocks found by solo pools (Solo CK, Public Pool, Braiins Solo, FutureBit Apollo Solo and SoloPool.com), newest first, from mempool.space. A block found by one of your own miners is marked. If outside lookups are off, the page says so. If nothing can be read, it shows an error instead of an empty list. The wall display is unchanged (#98, PR #104).
- **Node refusal guidance:**
  - When discovery finds a Bitcoin node that refuses the app, the app now says why (the login is missing or wrong, this computer is not allowed, or the node did not answer) and what to change. The dashboard node card and the discovery panel show the next step in plain English. The same reason and next step reach agents through the API, the MCP tools and the agent guide. The node login is never shown or logged (#99, PR #103).

### Fixed
- **Wall display:**
  - The Overview panel now fits above the footer, so the page no longer overflows at 1280x720 (PR #100).
  - The wall display says when the Bitcoin price has stopped updating, and the chart's stale notice is larger and easier to read (PR #102).
  - The stale-price notice no longer appears for a price you typed in yourself while settings are still loading (PR #112).
  - On a square screen, the Overview panel now fits the same way as a portrait screen, matching how the page lays out its figures (PR #109).
- **Customize:**
  - Read-only viewers no longer see Customize and "Reset dashboard layout", because only an admin can save a layout. Appearance gives a short reason (PR #101).
  - Appearance changes made with a control token are now kept on this device. Before, the app tried to save them on the server, which refuses anyone but an admin (PR #108).
- **Discovery:**
  - A Bitcoin node you saved by its host name is now recognized as already added when a scan finds it by its IP address. A name that cannot be looked up in time is treated as no match and does not stop the scan (PR #113).
  - A scan now has one limit of 4096 different addresses and 16 ranges in total, and it refuses a larger request with a plain message. Addresses are checked a limited number at a time instead of all at once (PR #114).
- **Security hardening:**
  - Raw miner diagnostics now hide passwords, tokens, keys and logins inside web addresses at any depth. Model, hostname and MAC address are still shown (PR #110).
  - A source address can no longer contain a user name or password. A login saved that way earlier is hidden in the source list and in the config export (PR #111).
  - Replies from miners, pools, explorers and Bitcoin nodes are now read with a size limit. A reply over the limit is refused instead of being read in full (PR #115).

## [1.2.0] - 2026-11-12

This minor release adds wall display and Customize features since v1.1.3. They were developed as separate pull requests and merged together as one change (PR #95).

### Added
- **Wall display:**
  - A visible **Wall display** button in the top bar and in the phone navigation, so the wall display no longer hides in the three-dot menu (#76, PR #84).
  - Large, labelled panel buttons with previous and next controls, plus a lock button that keeps the display on the current panel (#77, PR #85).
  - You can choose the time frame of the big headline on the Odds panel. The 10-minute window is shown as "Next block". Only an admin can change this in Settings (#78, PR #86).
  - The network panel leads with the next halving, followed by the next difficulty change (#79, PR #87).
  - The chart is large and labelled, so it can be read from a distance (#80, PR #88).
  - Panels fill the screen at any size, including portrait. An incomplete last row of miners is centred, and the panels leave room for the controls (#81, PR #86, PR #87, PR #89).
- **Customize:**
  - The Bitcoin and Odds & costs pages have a Customize button, like the Dashboard (#82, PR #90).

## [1.1.3] - 2026-11-11

This patch release collects 32 bug fixes made since v1.1.2.

### Fixed
- **Alerts and blocks:**
  - A rule that fails to evaluate no longer clears its alert state (#18, PR #47).
  - A found block and its event are now saved in one transaction (#20, PR #48).
  - Old blocks are looked up through mempool.space, and found blocks replaced by a chain reorganization are marked as replaced (#38, PR #73).
- **Monitoring and metrics:**
  - A miner keeps being polled after a brief failure that follows a successful read (#19, PR #54).
  - Unknown, disabled and stale miners are reported as not up in metrics (#32, PR #62).
  - Electricity cost shows as unknown when a miner's power is missing (#33, PR #58).
  - Disabled source creation is honored, and healed miners are relocated under the fleet lock (#36, PR #70).
  - Unsaved samples are capped while storage is failing, and the storage problem is reported (#37, PR #65).
  - Miners whose firmware reports a group or all-zero MAC address (for example the Magic Miner BG02) stay online; such a MAC is treated as unknown, and control actions are refused until the miner's identity can be verified (#75, PR #83).
  - A single poll with a mismatched miner identity no longer flips a working miner offline; it counts as one failed poll, and a miner that has really been replaced still goes offline at the normal threshold (#92, PR #93).
- **Data safety and storage:**
  - A database written by a newer version is refused instead of opened (#30, PR #46).
  - Config import now applies fully or not at all (#31, PR #55).
- **Settings, forms and dashboard:**
  - Discovery status recovers after a polling failure (#12, PR #16).
  - The service worker registers even when startup finishes after the page has loaded (#15, PR #17).
  - Pool, tuning and fan forms check the result of the action before reporting success (#21, PR #49).
  - Settings saves run in order, so an older answer cannot overwrite a newer one (#22, PR #50).
  - A late full refresh no longer overwrites newer live updates (#23, PR #53).
  - Bulk Apply is tied to the exact preview that succeeded (#24, PR #52).
  - Superseded Analytics, what-if and Activity responses are ignored (#25, PR #72).
  - Failed loads show an error instead of an empty or all-clear state (#26, PR #71).
  - The service worker only cleans up its own caches and finishes its writes within the event (#39, PR #63).
- **Accessibility:**
  - Collapsed navigation links have names, palette arrow keys follow the order shown, and the range picker stays within its container (#42, PR #69).
  - Time-series charts include a text summary and a data table (#43, PR #66).
  - Dashboard customization has keyboard move controls and inert previews (#44, PR #68).
- **Security hardening:**
  - Passwords are hashed in a bounded worker thread (#35, PR #59).
  - The Bitcoin Core cookie file is tied to its own source's settings and validated (#45, PR #56).
  - CSV export headers stay literal when opened in spreadsheets (#34, PR #61).
  - The Vite development server keeps its Host check on when listening on the LAN (#41, PR #64).
- **Installer and Windows:**
  - The installer refuses an unresolved stop state, and autostart configuration is pinned (#40, PR #67). The hosted Windows check now also upgrades from the published v1.1.2 installer.
- **Release pipeline and CI:**
  - Publishing waits for the full test suite and the Windows smoke test (#27, PR #57).
  - The prerelease channel comes from one parsed tag (#28, PR #51).
  - Publishing workflow actions are pinned to commit SHAs (#29, PR #60).
  - These new gates have not yet run on a real tag.

## [1.1.2] - 2026-10-28

This targeted release repairs storage, miner controls, monitoring, alerts, authentication, dashboard behavior and platform tooling, and includes a rebuilt Windows installer.

### Added
- **Next 10 minutes** block odds: a fixed 600-second probability window (`ten_minutes`) alongside day, month and year estimates. The next network block can arrive at any time.
- A rebuilt native Windows installer for the v1.1.x app. Preserve v0.9.x data; `bsmm migrate-legacy` imports miner connection records while historical telemetry remains in the old installation.

### Fixed
The repair set covers 48 distinct audited defects, grouped below.
- **Storage and controls:** keep concurrent database writes in their own transactions. Reject conflicting miner identities and invalid edits without disturbing the saved device. Queue controls per miner, validate previews, finish pending samples at shutdown and keep removed history from reappearing.
- **Monitoring:** show zero when a miner stops hashing, use fresh fallback sources and refresh device-reported difficulty. Retry incomplete block reads. Calculate history averages from valid samples and use retained rollups for older ranges.
- **Alerts and delivery:** honor device/tag scope, retain critical events and reject invalid thresholds. Preserve notification secrets exactly, report partial email failures and keep credentials out of error logs.
- **Authentication and API:** preserve password protection when unrelated settings fail validation. Check request origins and hosts, segregate imported secrets, enforce streamed-body limits and close streams after token revocation. Correct address validation, capture redaction, credential rotation, null settings and discovery shutdown.
- **Existing notification data:** move recognized old plaintext channel credentials into encrypted storage before opening the store to consumers. Preserve exact values, existing encrypted credentials, keys and channel metadata; roll back and refuse startup if repair cannot safely proceed.
- **Dashboard:** restore sign-in from public viewing and return to login after logout or expiry. Preserve layouts and unsaved edits, show failed data loads honestly, test edited notification drafts and prevent duplicate setup channels. Save notes without reverting a rename and retain local appearance choices.
- **CLI and platform tools:** correct Windows liveness checks and stale PID handling. Change passwords on the intended server, report service-manager failures, escape launchd paths and emit one setup JSON result. Restrict screenshot tooling to demo backends and fix its Playwright project selection.
- **Windows acceptance:** produce old data with pinned v1.1.1 application code, then require installed v1.1.2 first-open migration, preservation and reopen. Cold setup must own its loopback discovery ports. Set isolated build paths at runtime so the workflow passes expression validation; native execution remains a separate release gate.

### Documentation
- A prominent agent setup prompt, mixed-fleet overview, official GitHub artifact installation, legacy-data preservation and firmware/API compatibility limits.
- Running agent guidance now requires confirmation before adoption, explains unattended setup and starts with least-scope monitoring. Public docs clarify outbound traffic, backups and fixed-window odds.

Optional performance work is outside this repair set.

## [1.1.1] - 2026-10-27

### Fixed
- Include the built web UI in the source distribution as well as the wheel, so the default `uv build` path and wheels rebuilt from the source archive retain the dashboard.
- The v1.1.0 release stopped at its missing-UI assertion before publication. Its tag is retained; this packaging fix uses v1.1.1.

## [1.1.0] - 2026-10-27
A ground-up rewrite. The 0.9 code base is gone; see [docs/AUDIT.md](docs/AUDIT.md) for why. (`1.0.0rc1` was the development build of this release and was never published.)

### Added
- **Fleet monitoring** for AxeOS miners (Bitaxe, NerdQAxe, and relatives) and cgminer-API miners (Avalon, Antminer, Braiins), with automatic discovery, fingerprinting and live updates over Server-Sent Events.
- **Sources**: Bitcoin Core (RPC), Public Pool, ckpool, mempool.space.
- **Odds and economics** in plain English: block probability per day/month/year, electricity cost, J/TH, break-even.
- **Control** with safety rails: restart, identify, pause/resume, pool change, fan, opt-in frequency/voltage. Bulk actions preview first; everything is audited.
- **Alerts**: 15 rule types, 8 channels (Discord, Telegram, ntfy, Slack, Pushover, email, webhook, Apprise), quiet hours, cooldowns, "Resolved" messages. Active alert state survives restarts.
- **New UI**: customizable dashboard (16 widgets, drag to arrange), miner pages, analytics, Bitcoin page, odds page, setup wizard, kiosk mode, command palette, PWA install, phone layout, dark / black / light themes with axe-checked contrast.
- **Agent support**: `/llms.txt`, MCP server (27 tools), scoped API tokens, OpenAPI with actionable error hints, unattended CLI (`bsmm setup --yes`, `bsmm status --json`, `bsmm doctor`), `AGENTS.md` and a skill.
- **Demo mode** (`bsmm demo`) with simulators of real miners.
- **History** stored as 1-minute, hourly and daily rollups.
- `bsmm migrate-legacy` imports miners from a 0.9 database.
- Docker image (amd64, arm64), compose file, Umbrel template (untested), CI and release workflows (not yet run on GitHub).

### Miner identification
Based on the `feature/home-miner-identification` work on the 0.9 code base, ported to the new drivers.
- Models are named from what the device reports, in a fixed order, with a confidence and the evidence: ESP-Miner's board-version table for stock Bitaxe boards (Max, Ultra, Hex, Supra, Gamma, Gamma Duo, Supra Hex, GT, Naja Duo, Gamma Hex), the firmware's own family name, forks (NerdQAxe, NerdAxe...) kept as they name themselves, Lucky Miner LV06/LV07/LV08 and Magic Miner BG02 by hostname or chip layout. Hashrate never decides a model.
- A chip layout shared by several families (2x BM1370) is reported as ambiguous instead of guessed. A Bitaxe Gamma on board 602 can no longer be taken for a Hex.
- Avalon Nano 3 / 3S, Mini 3, Q and full-size models are named from the cgminer reply; other cgminer devices are never labelled Avalon.
- The miner page shows why the app chose a model, and says "best guess" when it is not sure.
- New `bsmm capture <host> [--out FILE]`: read-only, shows how a miner was recognised and saves its raw replies with Wi-Fi name, MAC, serial, pool users and wallet addresses removed, for adding support for new models. See [docs/miner-identification.md](docs/miner-identification.md).

### Changed
- Python 3.11+, FastAPI, SQLite (WAL), Vue 3 + TypeScript + Tailwind v4.
- Secrets (RPC logins, webhook URLs, bot tokens) are encrypted at rest and write-only.
- The app is open on first start and offers to set a password in setup.

### Removed
- The Windows installer. Use `pipx` or Docker Desktop.
- The old REST API. The new one lives at `/api/v1`.
- The hard-coded `Bearer dev-key-12345` development key that the 0.9 frontend sent and the backend accepted.
- Roughly 1,000 tracked files of debug scripts, data dumps, a committed SQLite WAL, duplicated source copies and an unused easter-egg module.

### Fixed (found during the rewrite)
- A Bitcoin Core node that refuses this computer (`rpcallowip`, HTTP 403) was reported as "wrong user name or password". It now says the node refused the computer, names this computer's address and suggests the `rpcallowip` line to add.
- On phones the miners table view widened the whole page.
- Demo mode crashed on start when rollup rows had different columns; unknown columns are now rejected explicitly.
- A fresh demo showed a 40% reject rate off five shares.
- Fleet "performance" was misleading with a mixed fleet; it is now computed only over miners that report an expected hashrate.
- Loopback scans were silently skipped even when asked for.
- Telegram messages could break on `<`/`&`; HTML is escaped after trimming. A 3xx reply from a webhook now counts as a failure.
- `migrate-legacy` missed changes still sitting in the old database's WAL file.
- A missing `.js`/`.png` was answered with the app's HTML page instead of a 404.
- Light-theme status colours failed contrast; table sort state is announced to screen readers.

### Known gaps
- Only the NerdQAxe++ and Magic Miner BG02 were tested on real hardware. Other families are covered by recorded replies and simulators.
- No one-click Windows installer.
- The Umbrel template and release workflows have not been run.

## [0.9.2] - 2025-10-27

### 🚀 Major Improvements

#### Windows Installer Refactoring

- **Complete installer system overhaul** for simplicity, speed, and reliability
  - Consolidated 3 installer scripts into 1 unified `installer.nsi`
  - Eliminated 6 configuration files and complex macro dependencies
  - Reduced installation time from 5-10 minutes to under 60 seconds
  - Pre-bundled Python runtime for offline installation (no internet required)
  - Single source of truth for version management (`src/backend/version.py`)
  - Automated build process with `build.ps1` script
  - One-time bundle preparation with `prepare-bundle.ps1`
  - Inline launcher creation (prevents bugs from forgotten macro calls)
  - Error handling and verification
  - Improved uninstaller with user data preservation options

### 🐛 Bug Fixes

- **Critical**: Fixed Windows installer not launching app after installation
  - Resolved through complete installer refactoring
  - Improved launcher batch file with instance checking and browser auto-launch
  - Added 3-second startup delay for proper server initialization
  - Added helper scripts and documentation for installer fix
  - Updated .gitignore to exclude installer build staging directories

### 🧹 Code Cleanup

- **Installer System Cleanup**
  - Removed old installer scripts (`installer_enhanced.nsi`, `installer_final.nsi`)
  - Removed old build scripts (`build_installer.bat`, `build_final_installer.bat`)
  - Removed entire `config/` directory with legacy .nsh files
  - Removed entire `scripts/` directory with unused Python scripts
  - Removed test installer executables from repository
  - Cleaned up redundant and unused code
- **Project Organization**
  - Organized project documentation into proper folder structure
  - Moved bug reports to `docs/bug-reports/`
  - Moved investigations to `docs/investigations/`
  - Moved development docs to `docs/development/`
  - Moved implementation summaries to `docs/implementation-summaries/`
  - Moved all test files to `tests/` directory
  - Updated `.gitignore` to exclude development-only folders from releases
  - Cleaned up root directory for better project organization

### 📚 Documentation

- Created comprehensive installer documentation (`installer/windows/README.md`)
  - Architecture overview and component descriptions
  - Detailed build and preparation instructions
  - Testing procedures and troubleshooting guide
  - Version management documentation
  - Advanced topics (code signing, silent install, portable version)
- Updated `BUILD_INSTALLER_FOR_RELEASE.md` with new build process
- Created `INSTALLER_MIGRATION_GUIDE.md` explaining changes from old system
- Added cleanup summary documentation

### 📦 Release Preparation

- Updated version to 0.9.2 across all files
- Added backend version management system
- Prepared codebase for production release
- Streamlined build and release process

## [0.9.1] - 2025-10-25

### 🐛 Bug Fixes

- **Critical**: Fixed MinerDetail page refresh bug that caused blank screen on page reload
  - Replaced problematic VSkeletonLoader with simple loading indicator
  - Improved template structure for better null safety
  - Added proper loading state handling when store is empty
- Resolved Vue rendering errors on component initialization
