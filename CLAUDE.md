# whoscored-python — handoff notes

Python client for the undocumented WhoScored.com web API, reconstructed from an
HTTP Toolkit capture (`whoscored-web-filtered.har`, 789 entries, 19 Sep 2026).
Companion to the FootyStats and StatCloud clients; same shape (single module +
CLI + this file).

## Files

| file | purpose |
|---|---|
| `whoscored.py` | client (`WhoScored`), transports (`HttpTransport`, `HarReplay`), enumerations/column maps, CLI |
| `jsliteral.py` | tolerant parser for the JS object literals WhoScored embeds in its HTML (`require.config.params[...]`, `var allRegions`, `tables.push(...)`, `JSON.parse('...')`, elided array elements `[1,,2]`) |
| `test_offline.py` | replays the HAR through every client method — `python3 test_offline.py path/to.har` (all pass as of writing; the HAR lives at `~/Downloads/whoscored-web-filtered.har` on the Mac, 62 MB, not needed for live use) |
| `check_dump.py` | verifies dump output: `python3 check_dump.py data` (every season) or one season dir; exit 1 if anything is missing/corrupt |
| `run_batch.sh` / `verify_batch.sh` | sequential batch runner (`nohup ./run_batch.sh batches/<list>.txt > batches/<list>.log &`) and its companion that runs `check_dump.py` on each season as it finishes (`./verify_batch.sh batches/<list>.log <batch pid>`); list lines are `stage region tournament season label`, `#` comments allowed anywhere |
| `list_stages.py` | `python3 list_stages.py REGION TOURNAMENT --label x [--from 2015/2016 --to 2025/2026] [--no-cache]` prints one batch-list line per stage of every season with its Opta flag and date range — the way to build a new list (non-Opta stages come out commented). Without `--no-cache` it reads pages from `cache/`, whose entries never expire, so use `--no-cache` for seasons still being played |
| `start_batch.sh` | starts a batch list as two systemd user units (`run_batch.sh` + `verify_batch.sh`) with the pyenv interpreter pinned; refuses while another `whoscored-*` unit runs, on repeated labels, on a leftover `run-<label>.log` of the list, or without `curl_cffi`; rotates an older log of the same list; `--dry-run` only checks |
| `batch_status.py` | progress of a batch (`python3 batch_status.py batches/<list>.txt`): runs done, the run in progress, BAD checks and their cause (`transient` = 5xx after all back-offs or an empty fixtures response) |
| `wrapup_batch.py` | after a batch: writes `batches/<list>-rerun.txt` for every stage not OK, files each `run-<label>.log` into its stage folder (`run.log`, then `run2.log`, …), prints the runs-table rows; pass the list and its re-run list(s) together, later results win; dry run unless `--execute`. `batchlib.py` holds the shared parsing |
| `build_current_list.py` | writes the batch list of the seasons in progress for every competition in `data/` (`--from 2026 --to 2027 --out batches/current-2026.txt`), live pages only |
| `inventory.py` | coverage table per competition (Markdown, the one in `README.md`) or per stage folder (`--csv`); `--check-log` adds event counts |
| `scan_opta_coverage.py` | `sample` the daily livescores feed (three days a month) for `isOpta` flags, `report` what is flagged but not in `data/` |
| `README.md` | the corpus for consumers (the football-dashboard): layout, file schemas, identifiers, coverage, quirks, scripts and the maintenance routine |
| `reference/` | `satisfied-event-types.json` (219 `satisfiedEventsTypes` ids → names) and `formations.json` (`formationId` → name), from a match page's `args` block |
| `batches/` | the lists used so far and their logs |
| `cache/` | on-disk response cache for ad-hoc calls (created on first live run; `--no-cache` to bypass — always for bulk dumps) |
| `data/<region>/<tournament>/<season>/` | dump-stage output (see "Corpus-building recipe"); **not** part of the code, ~550 MB per 380-match season |

Dependencies: stdlib only for offline replay. Live: `pip install curl_cffi`
(preferred — Chrome TLS impersonation for Cloudflare) or `requests` (fallback).

## Status

* **Offline: verified.** Every endpoint and every embedded page block in the HAR
  parses through the client (`test_offline.py`, 50+ checks, 0 failures).
* **Live: verified 19 Sep 2026 from the Mac** (`curl_cffi` 0.10, Python 3.13).
  No Cloudflare challenge; `livescores`, `match`, and the whole `test_offline.py`
  call list run live (see "Token rule" below for the one thing that had to
  change). If Cloudflare ever does challenge: copy `__cf_bm`/`cf_clearance`
  cookies from a browser session into the transport, or route through a proxy
  (`HttpTransport(proxies=...)`).
* **VPN = 403.** With the Mac on Mullvad every page answered HTTP 403 (a flat
  block, not a challenge page) while the home server got 200 at the same
  moment (20 Sep 2026, confirmed by switching the VPN off). Cloudflare scores
  VPN/datacenter exit IPs badly, so on a 403 check the VPN before suspecting
  the client, the token or `curl_cffi`.
* **Corpus so far: the five big leagues, every season 2015/16–2025/26** — 55
  seasons, 19,736 match centres (+26 matches with no data on the site),
  ~30.8 M events, 28G uncompressed, all `check_dump.py` clean. Premier League
  and LaLiga 2025/26 came from the Mac (19 Sep 2026); everything else from the
  home server on 20–21 Sep 2026 (PL back catalogue 5 h 40 min, then the other
  four leagues' 40 seasons in one 21-hour batch, `batches/big4-2015-2024.txt`).
* **Plus (21 Sep 2026, home server, `batches/nl-be-sct.txt`, 9.9 h):** Eredivisie
  2015/16–2025/26 and Belgian Pro League + Scottish Premiership 2020/21–2025/26,
  every post-season playoff/split stage included as its own run — 52 stage
  runs, 6,495 match centres (+27 no-data), ~10.0 M events, 10 GB. Belgium and
  Scotland have no event data on the site before 2020/21 (checked one match
  per season, all `null`).
* **Plus (21–22 Sep 2026, home server, `batches/eng2-por-tur.txt`, 19.2 h):**
  Championship 2015/16–2025/26 (each season's playoff as its own run), Liga
  Portugal 2016/17–2025/26 (2015/16 has no event data) and Süper Lig
  2015/16–2025/26 — 43 stage runs, 12,852 match centres (+35 no-data), ~19.2 M
  events, 18 GB, 18 backoffs, 0 errors, no re-runs.
* **Plus (22 Sep 2026, `batches/bundesliga2.txt`, 5.0 h):** 2. Bundesliga
  2015/16–2025/26 — 11 runs, 3,365 match centres (+1 no-data), ~5.1 M events,
  4.8 GB, 0 backoffs, 0 errors.
* **Plus (23 Sep 2026, `batches/bra-mls-rus.txt`, 17.5 h):** Brazil Série A
  2015–2025, MLS 2015–2025 (regular season + playoffs each year, plus the 2020
  MLS-is-Back groups and knockout) and Russia 2015/16–2025/26 — 51 stage runs,
  11,593 match centres (+23 no-data), ~17.5 M events, 17 GB, ~60 backoffs, one
  empty dump re-run (see Lessons). Grand total: 15 leagues, 212 season/stage
  folders, 54,041 match centres, ~82.6 M events, 79 GB, `check_dump.py data`
  212/212 OK (23 Sep 2026).
* **Plus (23–24 Sep 2026, `batches/eng34-euro-intl.txt`, 21.9 h):** League One
  and League Two 2019/20–2025/26 (each season's playoff as its own run),
  Champions League and Europa League 2015/16–2025/26 (one run per group and per
  final stage; the 2024/25 and 2025/26 league phases are one stage each), Euros
  2016/2020/2024, World Cups 2018/2022, Nations League A–D 2018/19–2024/25,
  AFCON 2015/2019/2021/2023/2025, Copa América 2015/2019/2024 and Club World Cup
  2025 — 393 stage runs, 12,337 match centres (+15 no-data), ~18.5 M events,
  18 GB. Stopped once for a model switch and resumed as a systemd user unit;
  three 502 bursts (516 backoffs) and one empty-fixtures glitch left ten stages
  incomplete, all re-run clean (`batches/eng34-euro-intl-rerun.txt`). Grand
  total: 17 leagues plus 8 cup and international competitions, 605 season/stage
  folders, 66,378 match centres, ~101 M events, ~96 GB, `check_dump.py data`
  605/605 OK (24 Sep 2026).
* **Plus (24 Sep 2026, `batches/wc2026.txt`, 13 min):** the 2026 World Cup —
  12 groups and the knockout stage, 104/104 match centres, ~164 K events,
  167 MB, clean. Grand total: 618 season/stage folders, 66,482 match centres,
  ~101 M events.
* **Plus (24–25 Sep 2026, `batches/arg-chn-wsl-nordic-intl.txt`, 9.8 h):**
  Argentina Liga Profesional 2016–2023, China Super League 2016–2020, Women's
  Super League 2022/23–2025/26, Eliteserien and Allsvenskan 2016–2017, Copa
  Libertadores 2024, Women's World Cup 2023, Women's EURO 2025, EURO 2024
  qualifying and the Nations League EURO play-off paths (2020, 2024), UEFA World
  Cup qualifying 2021/22 and 2025/26, the March 2025 Nations League promotion
  play-offs and the 2022–2024 Community Shields — 93 stage runs, 6,292 match
  centres (+16 no-data), ~9.3 M events, 8.8 GB; zero backoffs, zero errors, no
  re-runs. Grand total: 22 leagues plus 14 cup and international competitions,
  711 season/stage folders, 72,774 match centres, ~111 M events, ~105 GB,
  `check_dump.py data` 711/711 OK (25 Sep 2026).
* **Plus (25 Sep 2026, `batches/current-2026.txt`, 2.7 h):** the seasons in
  progress — 2026/27 of the 16 domestic leagues (with the WSL), the Champions
  League and Europa League league phases and the new Nations League A–D, and
  Brasileirão and MLS 2026 — 34 stage runs, 1,652 finished matches as of
  25 Sep 2026, ~2.5 M events, 2.4 GB, 8 backoffs, no re-runs. These seasons are
  partial; top them up by re-running the list (see "Current seasons" under
  "Running on the home server"). Grand total: 745 season/stage folders, 74,426
  match centres, ~113.5 M events, ~108 GB, `check_dump.py data` 745/745 OK
  (25 Sep 2026).
* **Home server verified 20 Sep 2026** (Debian, Python 3.14.5, `curl_cffi`
  0.16.3, residential IP): no Cloudflare challenge, three seasons back to back
  in 90 min with 2 × 502 in total; the 40-season batch then ran 21 h
  unattended with one lost match (502 × 4, filled by a re-run) and ~30 backoffs.
  `run_batch.sh batches/<list>.txt` is the
  sequential batch runner (one `stage region tournament season label` per
  line; `batches/` holds the lists used so far).

### Token rule (`Model-last-Mode`) — established live

* **A token is honoured only together with the `Referer` of the page that
  minted it.** Which page and which feed do not matter: a token from
  `/teams/26/show/x` sent with `Referer: /teams/26/show/x` unlocks
  `matchesfeed/1983575/matchcentre2`, `getmatchcentreplayerstatistics` for a
  different match, `getplayerstatistics` for a stage, etc. A token sent with a
  *different* page as Referer is rejected 100% of the time (≈20/20 tries);
  with `Referer: /` or no Referer it is accepted *most* of the time but not
  always (2 rejections in ~12) — don't rely on that.
* **Rejection looks like success:** HTTP 200, redirect to
  `/404.html?aspxerrorpath=<feed>`, body = BOM + small HTML "The page you
  requested does not exist" (`text/html`, 775 bytes). Never a 403. The client
  detects this by the `/404.html` final URL and the HTML body (after stripping
  `\ufeff`), refreshes the token and retries once.
* **The home page `/` is CDN-cached and hands out a stale token** (same token
  seen across separate sessions minutes apart). Feeds reject it when paired
  with any other Referer. All other pages are `cf-cache-status: DYNAMIC` and
  mint a fresh token per request.
* Tokens are not bound to cookies: a token minted in one session (fresh
  `__cf_bm`, no `ocfp`) works from another session.
* Token lifetime: one token served a 55-minute, ~1,200-request run without a
  refresh, so ≥ 50 min; the expiry is still unknown but `_feed` re-mints on
  rejection anyway. Two tokens from the same page share their first 16
  base64 chars, consistent with AES-CBC(page-id ‖ timestamp).
* Client implementation: `WhoScored.token_page` (default `TOKEN_PAGE =
  "/statistics"`, ~140 KB, dynamic) is fetched once with `use_cache=False`;
  `_get_page` records `(self._token, self._token_page)` only for pages served
  live (a cached page's token may be expired); `_feed` sends
  `Referer: self._token_page` on every XHR regardless of the caller's semantic
  referer. Any page method (`tournament_page`, `team_page`, …) also refreshes
  the pair, which is fine because the pair stays consistent. Non-XHR JSON
  (`/livescores/data`, `/tournaments/{stage}/data/`) needs neither.

## How the site works

* HTML pages embed data in `require.config.params['<block>'] = {...}` (JS
  literals, not JSON) plus a few `var` globals. `jsliteral.page_params(html)`
  returns all blocks; `page_var(html, name)` one global.
* Every page also embeds `gSiteHeaderName: 'Model-last-Mode', gSiteHeaderValue:
  '<token>'`. XHR feeds must send `Model-last-Mode: <token>` and
  `X-Requested-With: XMLHttpRequest`. All 377 XHRs in the capture used a token
  that appeared verbatim in a page loaded earlier — it is not computed
  client-side.
* Non-XHR JSON (`/livescores/data`, `/tournaments/{stage}/data/`) needs no token.
* Cookies: Cloudflare `__cf_bm`; `ocfp` from `POST /verify` (oddschecker
  fingerprint, `ws.verify()`), not seen to gate anything.
* Feeds respond `Content-Type: text/html` even though the body is JSON or a JS
  array literal (single quotes, `[1,,2]`); `WhoScored._parse` handles both.
* Trailing SEO slugs in page URLs are ignored by the server; the client uses `x`.
* `field` is `0|1|2` (home/away/overall) on the `*statfeed/` endpoints but
  `Home|Away|Overall` on `/statisticsfeed/...`; `fieldString` on `/refereesfeed/`.

## Endpoint catalogue

### Navigation / IDs
| endpoint | client | notes |
|---|---|---|
| `GET /` → `var allRegions` | `regions()` | 114 regions × 433 tournaments with `{id, url, name}` |
| `GET /regions/{r}/tournaments/{t}/{slug}` (+`/seasons/{s}`, +`/stages/{st}/show`) | `tournament_page()`, `seasons()`, `stages()` | args: `stageId, isOptaStage, tournamentTopPlayers, tournamentTopTeams, hasBestEleven`; `<select id=seasons>` / `<select id=stages>` option lists; `tables.push({standings, forms6, forms3, streaksCurrent, streaksSeasonal, performance})`; `var wsCalendar {min,max,fixtureDate,mask}` (season date range) |
| `.../stages/{st}/fixtures/{slug}` | (used by `stage_fixtures`) | only `stageId` + calendar |
| `.../stages/{st}/teamstatistics/{slug}` | `stage_team_statistics_page()` | `touchChannels, goalTypes, teamsPlayed` for every team |
| `.../stages/{st}/playerstatistics/{slug}` | `stage_player_statistics_page()` | `playerAssistData` (scorer/assister combos), `countries` |
| `.../stages/{st}/refereestatistics/{slug}` | — | ids only; data via `stage_referee_stats` |

### Fixtures & results
| endpoint | client | notes |
|---|---|---|
| `GET /livescores/data?d=YYYYMMDD` | `livescores(date)` | every match in the world that day: `{tournaments:[{tournamentId, stageId, seasonId, regionId, isOpta, matches:[...]}]}`. Match: `id, status, startTime, startTimeUtc, home/awayTeamId/Name, home/awayScore, home/awayYellow/RedCards, elapsed, winnerField, incidents[{minute,type,subType,playerId,playerName,field}], hasIncidentsSummary, hasPreview, isLineupConfirmed, matchIsOpta, ET/penalty scores, startedAtUtc, firstHalfEndedAtUtc, secondHalfStartedAtUtc` |
| `GET /tournaments/{stageId}/data/?d=YYYYMM&isAggregate=false` | `stage_fixtures_month()`, `stage_fixtures()` | same shape, one month of one stage. **This is the corpus backbone**: iterate months over `wsCalendar.min..max`. |
| `GET /teamsfeed/{teamId}/fixtures/?field=home|away&tournamentId=all&type=fixture` | `team_fixtures()` | positional rows → `FIXTURE_ROW` |
| `GET /matchesfeed/{matchId}/incidentssummary/` | `incidents_summary()` | goals/cards rows (columns partly unverified, see `INCIDENT_ROW`) |
| `GET /teams/{id}/fixtures/{slug}` args `fixtureMatches` | `team_fixtures_page()` | same rows as teamsfeed |

`status` in livescores/tournaments JSON: `0` cancelled and never rescheduled
(`elapsed: "?"`, Chapecoense–Atlético MG Dec 2016), `1` scheduled, `2` postponed
(`elapsed: "Post"`), `3` in play, `5` abandoned (`elapsed: "Abd"`, score kept), `6`
finished, `7` cancelled (`elapsed: "Can"`: the 247 COVID-cancelled MLS 2020
fixtures, Torpedo Moscow's 30 fixtures after expulsion from RPL 2025/26)
(4 unseen; 2 and 5 seen on Metz–Lyon / Bastia–Lyon in Ligue 1 2016/17,
5 again on Nice–Nantes 3 Oct 2015 in Ligue 1 2015/16 — abandoned matches keep
their score at abandonment and the season then lists 381 fixture rows).
`dump_stage` only pulls `status == 6`, so a postponed match that was later
replayed under a new id is picked up via the new id. `status` in positional
fixture rows: `1` finished, `2` in play, `4` scheduled. Incidents `(type,subType)`:
`(1,1)` goal, `(1,2)` penalty, `(1,3)` own goal, `(2,2)` red, `(2,3)` yellow.

### Match
| endpoint | client | notes |
|---|---|---|
| `GET /matchesfeed/{matchId}/matchcentre2` | `match_centre()` | **full Opta event stream** (~1,500 events/match with x,y, endX/endY, qualifiers, satisfiedEventsTypes, outcome), `home/away{players[{playerId, shirtNo, position, isFirstEleven, stats{ratings per minute, ...}}], formations[{formationName, playerIds, formationSlots, formationPositions, start/endMinuteExpanded}], stats{possession, shots..., by minute}, shotZones, incidentEvents, managerName}`, `playerIdNameDictionary, score/htScore/ftScore/etScore/pkScore, venueName, attendance, statusCode, periodMinuteLimits` |
| `GET /matches/{id}/live/{slug}` args `matchCentreData` | `match_page(id,'live')` | identical payload embedded in HTML **for finished matches too** (verified on FT 1983575) plus `matchCentreEventTypeJson` (219 named event-type ids) and `formationIdNameMappings` |
| `GET /matches/{id}/show/{slug}` | `match_page(id,'show')` | `matchHeaderJson` (102 fields), `homePlayers/awayPlayers`, `standings, forms6, forms3, streaksCurrent, streaksSeasonal` (positional → `STANDINGS_ROW`), `previousMeetings, homeMatches, awayMatches` (→ `FIXTURE_ROW`) |
| `.../preview/` | `match_page(id,'preview')` | h2h summary (`homeWin/draw/awayWin`), header, squads |
| `.../teamstatistics/` | `match_page(id,'teamstatistics')` | `home/awayF9StageStats` (season aggregates per team), `GoalTypeStat`, `TouchChannelsStat`, `Played` |
| `.../matchreport/` | `match_page(id,'matchreport')` | `matchStats`: per-player raw Opta counters (`accurate_pass`, `total_scoring_att`, …) + lineup with formation slots, `Live*GoalTypeStat/TouchChannelsStat` |
| `.../betting/` | `match_page(id,'betting')` | `home/awayMatchResultBettingStats`, `GoalBettingStats` (over/under counts by period) |
| `GET /statisticsfeed/1/getmatchcentreplayerstatistics?category=summary|offensive|defensive|passing&subcategory=all&teamIds=&matchId=` | `match_player_stats()` | 191 columns per player per match |
| `GET /optamatchstatfeed/?matchId&stageId&teamId&type=` | `opta_match_stat()` | `OPTA_MATCH_STAT_TYPES`: 3 touch zones, 5 average positions, 6 shot zones, 7 shot situations, 8 shots detail, 11 pass types, 14 cards/fouls by period |
| `GET /predictions/1/scoresummary|motmlist?matchId=` | `predictions()` | user votes |

### Season / stage statistics
| endpoint | client | notes |
|---|---|---|
| `GET /statisticsfeed/1/getteamstatistics` | `team_statistics()` | scope by `stageId` (league table of stats) or `teamIds` (one team across tournaments). `{teamTableStats, paging, statColumns}` |
| `GET /statisticsfeed/1/getplayerstatistics` | `player_statistics()`, `player_statistics_all_pages()` | scope by `stageId`, `teamIds`, `playerId`, `matchId`, `tournamentOptions`. `isCurrent=false` + `playerId` + `sortBy=seasonId` = career history (`player_history()`); `isCurrent=false` + `teamIds` + past `stageId` = archived season; `category=player-matches` = per-match rows (`player_matches()`) |
| `GET /stagestatfeed/?stageId&teamId&type&field&against` | `stage_stat()` | `STAGE_STAT_TYPES` (2,3,6,7,8,11,16,18,31) |
| `GET /stagestatfeed/{stageId}/stageteams/?teamId=-1&type&field&against` | `stage_teams_stat()` | same, every team in the stage |
| `GET /stageplayerstatfeed/?stageId&teamId&field=2&orderBy=Rating&isAscending=false&playerId=-1` | `stage_player_stat()` | squad table, named JSON |
| `GET /bettingstatfeed/?stageId&teamId&type&field[&period]` | `betting_stat()` | type 1 result by half `[W,D,L]`, type 21 HT/FT matrix |
| `GET /statisticsfeed/?statsType&filterType&field&period&order[&statsSubType]` | `form_tables()` | site-wide form (1), streaks (2: W/D/L/WD/DL/CS/FS), performance (3); positional rows incl. embedded JSON strings of matches |
| `GET /refereesfeed/{stageId}/tournamentstatsbyreferee?fieldString=` | `stage_referee_stats()` | |
| `GET /refereesfeed/{refId}/statsbyteam|statsbytournament?fieldString&timeInterval=Current|Alltime[&offencesCommitted=By|Against]` | `referee_stats_by_team()`, `referee_stats_by_tournament()` | |
| `GET /refereesfeed/{teamId}/teamstatsbyreferee?...&tournamentTemplateId=` | `team_referee_stats()` | note: path id is the **team** |

`getteamstatistics` category/subcategory pairs seen: `summaryteam/all|offensive|defensive`,
`xg-teamstats/summary`, `shots/zones|situations|accuracy|bodyparts`, `goals/zones|situations|bodyparts`,
`tackles/success`, `interception/success`, `fouls/type`, `cards/type`, `offsides/type`,
`clearances/success`, `blocks/type`, `saves/shotzone`, `dribbles/success`, `possession-loss/type`,
`aerial/success`, `passes/length`, `key-passes/length`, `assists/type`.
`getplayerstatistics`: `summary/all|offensive|defensive|passing`, `xg-stats/summary`, `shots/zones`,
`player-matches/summary|offensive|defensive|passing` (+ presumably the same detailed set as teams).
`statsAccumulationType`: 0, 1, 2, 4 observed on detailed tables (0 = totals; the
others are the per-game / per-90 toggles — mapping unverified). Detailed tables
send `timeOfTheGameStart=0&timeOfTheGameEnd=5` (six 15-minute buckets) and, for
players, `positionOptions='FW','AML',...` — the client fills these in.

### Team / player / referee pages
| endpoint | client | embedded data |
|---|---|---|
| `/teams/{id}/show/{slug}` | `team_page()` | `stageId, tournaments, fixtureMatches (next 3), formations (25 formation templates), bestElevenFormation, isOptaTeam` |
| `/teams/{id}/archive/{slug}?stageId=` | `team_archive()` | past-season formations / best XI (feeds then use `isCurrent=false&stageId=`) |
| `/teams/{id}/statistics/{slug}` | `team_statistics_page()` | `touchChannels[3], touchZones[6], matchesPlayed[3], teamStageGoals` |
| `/teams/{id}/refereestatistics/{slug}` | — | ids only → `team_referee_stats()` |
| `/players/{id}/show/{slug}` | `player_page()` | `tournaments, currentTeamId` + bio (name, team, shirt, age, DOB, height, nationality, positions) |
| `/players/{id}/history|matchstatistics|fixtures` | `player_history()`, `player_matches()` | HTML has no data; feeds do |
| `/referees/{id}/show/{slug}` | `referee_page()` | `refereeStats{latestMatches[20], ...}` |
| `/statistics/teams` | (`form_tables`) | `forms6, forms3, streaks, performances` |

Not data endpoints (ignore): `/accounts/info` (login iframe), `/api/v1/ingest`
(analytics), `/chatbot/...` (403), `/xtremepush/...`, `/js/templates/*.dust`,
`/Predictions/...` capitalised variants (301 → lowercase).

## Event coordinate conventions (verified on 60 PL 2025/26 matches)

* Pitch is 0–100 on both axes. **Both teams attack towards x = 100** (mean shot x
  ≈ 86 for home and away alike; goals cluster at x ≈ 87). An own goal is
  recorded at the scorer's own end (x ≈ 3), so filter on `isGoal` + team.
* **y = 100 is the attacker's left, y = 0 the attacker's right** (Opta
  convention): shots qualified `BoxLeft` have y ≈ 67 (100% above 50),
  `BoxRight` y ≈ 32 (0% above 50). Corners start at (100, 0) or (100, 100).
* `goalMouthY` uses the same 0–100 axis and orientation (`MissLeft` ≈ 69,
  `MissRight` ≈ 33; the posts are roughly 45–55). `goalMouthZ` is height, 0 at
  the ground.
* `endX/endY` exist on ~65% of events (passes, clearances, …); shots carry
  goal-mouth coordinates instead, plus `blockedX/blockedY` when blocked.
* Use `expandedMinute` (monotonic through stoppage time) rather than `minute`
  for timelines; `period.value` 1/2 = halves (3/4 extra time and 5 penalties unverified here),
  16 = `PreMatch`, 14 = `PostGame` (two marker events each).

## Positional row maps (see constants in whoscored.py)

* `FIXTURE_ROW` (33 cols) — verified by cross-referencing match 1982297 with
  the livescores JSON. Cols 25 and 27 unknown; `teamResult` `2`=win `1`=loss
  `0`=draw `-1`=n/a from the queried team's perspective.
* `STANDINGS_ROW` — overall / home / away blocks each `rank, P, W, D, L, GF, GA,
  GD, Pts`, then a match list (`STANDINGS_MATCH_ROW`, cols 2–4 unverified).
* `stagestatfeed` types 6/7 verified against shot totals (81 = 20+51+10 = 9+49+23
  for Sparta); 2/3 (touch channels/zones) match the `touchChannels`/`touchZones`
  page args but the left/centre/right order is unverified.
* `INCIDENT_ROW` and `form_tables` rows are unlabelled beyond the obvious ids.

## Corpus-building recipe

```
ws = WhoScored()
regions = ws.regions()                                  # pick tournaments (ids + urls)
tp = ws.tournament_page(url)                            # seasons[] with seasonId, stages[] with stageId
fixtures = ws.stage_fixtures(stage_id, region_id=.., tournament_id=.., season_id=..)   # all matches
for m in fixtures:                                      # status == 6
    ws.match_centre(m['id'])                            # events (only for isOpta stages — check tournament isOpta)
    ws.match_player_stats(m['id'], m['homeTeamId']); ...(awayTeamId)
ws.team_statistics(..., stage_id=stage_id); ws.player_statistics_all_pages(stage_id=stage_id)
```
`python3 whoscored.py dump-stage <stageId> --region R --tournament T --season S --dir data`
does the above (skips files already on disk, so it is resumable). Output layout
(`WhoScored.stage_dir`): `data/<regionCode>/<tournament>/<season>[/<stage>]/`,
all slugged lowercase, e.g. `data/gb-eng/premier-league/2025-2026/`; the stage
level is added only when the stage name differs from the tournament name
(Apertura/Clausura, group vs knockout). Some old seasons name their single
league stage differently ("1. Bundesliga" 2021/22, "Primera Division" LaLiga
2015/16): `stage_dir` strips a leading ordinal and consults
`MAIN_STAGE_ALIASES` so those still land at the season level — extend the
table if a new league shows the same quirk (a stray `<season>/<stage>/` folder
with `fixtures.json` in it is the symptom; move its contents up). Its values
are tuples, so one stage name can be the main stage of several tournaments
("Primera Division" is LaLiga's in 2015/16 and Argentina's in 2016 and 2016/17);
check a new alias against every existing `meta.json` (`stage_dir` must return
each folder unchanged — 618/618 did when Argentina, WSL and Norway were added). Inside: `meta.json` (the stage's
`_tournament` block: ids, names, `isOpta`), `fixtures.json`, `teams_*.json`,
`players_summary_*.json`, `summary.json` (counts, `no_data` matches — see
below — and `errors`), `matches/{matchId}_matchcentre.json` and
`matches/{matchId}_{teamId}_players.json`. Rate limit is
1–2.5 s between requests; a 380-match season ≈ 3 × 380 feeds ≈ 40 min.
Non-Opta stages (`isOpta: false`, e.g. USL, French National) have scores and
incidents but no match centre / player stats. Coverage starts at different
seasons per league (big five and Eredivisie: 2015/16 and earlier; Belgium and
Scotland: 2020/21), and the season page's `isOptaStage` is *usually* right but
not always — the Eredivisie 2022/23 ECL playoff (stage 22045) is flagged false
yet has full event streams, while every other false-flagged stage probed
(Belgium/Scotland ≤ 2019/20, all 2025/26 post-split stages) really is empty.
`list_stages.py` prints the flag per stage; spot-check one match of a
false-flagged stage with `match <id>` before excluding it. Note the season page
defaults to the *last* stage of the season (a playoff group), so read its
`stages` list for the main stage id.

**Matches with no data at all.** A few finished matches in Opta stages have no
match centre and no player stats on WhoScored: `matchcentre2` and both team
player-stat feeds answer a bare `null` (HTTP 200), and the `/live` and `/show`
pages embed `matchCentreData: null` — persistently, not a transient 502. 26
such matches across the 55 seasons, all in 2019/20–2023/24 and clustered in
2021/22 and 2022/23 (per-season ids live in each `summary.json`):
  bundesliga 2022-2023: [1643097, 1643214]
  laliga 2021-2022: [1559829]
  ligue-1 2021-2022: [1558343, 1558484, 1558514, 1558457, 1558548]
  ligue-1 2022-2023: [1643925]
  ligue-1 2023-2024: [1741059]
  premier-league 2019-2020: [1376255]
  premier-league 2021-2022: [1549586, 1549627, 1549733]
  serie-a 2021-2022: [1575817, 1575876, 1575881, 1575889, 1575891, 1575896]
  serie-a 2022-2023: [1651789, 1651493, 1651573, 1651673, 1651695, 1651772]
  eredivisie 2022-2023/eredivisie-ecl-playoff: [1727111]
  jupiler-pro-league 2024-2025: [1869120]; 2023-2024: [1735506]; 2021-2022: [1547045] (404 kind, below)
  jupiler-pro-league 2023-2024 playoffs: 23 of 72 matches, almost all rounds 1–3 (29 Mar–14 Apr 2024)
    in all three groups — ids in the three `summary.json` files
  championship 2022-2023: [1648129, 1648159]; 2018-2019: [1290211]
  2-bundesliga 2023-2024: [1743705]
  premier-league (ru) 2020-2021: [1474617, 1474615]
  major-league-soccer playoffs: 2025: 9 of 30, 2024: 11 of 29, 2023: 1 of 28 — almost all the
    first-round (best-of-three) games, and the site lists every one of them as **0-0**, a
    placeholder, not a result; the regular seasons are complete
  super-lig 2021-2022: [1574697, 1574774]
  super-lig 2022-2023: 30 — 29 are the post-earthquake walkovers (Hatayspor and Gaziantep FK
    withdrew in Feb 2023; every remaining fixture is listed as a finished 3-0 that was never
    played) plus Beşiktaş 3-3 Konyaspor on the last day (1693842)
  league-two 2023-2024: [1732997]; 2019-2020: [1382460]
  europa-league 2020-2021/europa-league-grp-i: [1509039] (Villarreal 0-0 Qarabağ)
  uefa-nations-league-a 2022-2023: 10 — the whole final group matchday (25–27 Sep 2022) and both
    Finals games of 18 Jun 2023 (third place, final); ids in the five `summary.json` files
  uefa-nations-league-a 2020-2021/grp-4: [1457157]; uefa-nations-league-b 2020-2021/grp-1: [1457166]
    — the Nov 2020 COVID walkovers (Switzerland 3-0 Ukraine, Romania 3-0 Norway), never played
  liga-profesional (ar) 2023: [1730736] (River Plate 1-0 Defensa y Justicia)
  copa-libertadores 2024: 15 — São Paulo 2-0 Cobresal (Grp. B, 1811519) and all 14 first legs from
    the round of 16 to the semi-finals, every one listed **0-0** (placeholders, as in the MLS
    play-offs); the second legs have data. The final (1871166, Atlético MG–Botafogo, 30 Nov
    2024) is still listed as scheduled (status 1, no score), so it is not downloaded, and its
    match centre answers `null` too
A second signature (Belgium 2021/22 1547045, OH Leuven–KV Mechelen 15 Jan 2022,
recorded 0-0 FT): the feeds redirect to `/404.html` even with a fresh token and
the `/live` page has no data blocks at all. `dump_stage` confirms via the page
(`matchCentreData` absent) and records it under `no_data` too.
Nothing in the fixture row predicts it (`matchIsOpta` is `false` on **every**
match in every season, so ignore that flag). `dump_stage` writes nothing for
such a match and lists it in `summary.json` `no_data`; `check_dump.py` reads
that list and treats those as expected gaps. A resumed run re-requests them
(one feed call each) and re-records them. Before this guard the dump wrote the
literal `null` to disk and `check_dump.py` crashed on it, so any 4-byte file
under `matches/` is a leftover from that and should be deleted.

Related but different: a handful of matches have a match centre whose event
stream is truncated (Bundesliga 2024/25 1834391 Holstein Kiel–Bochum: 22
events, all at minute 0, player stats complete; Ligue 1 2025/26 1911525: 410
events because the match was abandoned at 21'; Liga Portugal 2021/22 1570285
Belenenses SAD–Benfica: 633 events to minute 47, abandoned with Belenenses
down to six players, listed 0-0 FT; Süper Lig 2024/25 1843048
Galatasaray–Adana Demirspor: 460 events to minute 28, Adana walked off,
listed 3-0 FT; RPL 2023/24 1736945 Rostov 2-1 Krasnodar: 552 events with
`minute` running to 333 — a site glitch, the match was played in full; Europa
League 2021/22 1592276 West Ham 0-1 Dinamo Zagreb: 9 events with `minute` up to
1439, and AFCON 2023 1783957 Zambia 1-1 Tanzania: 854 events with minutes up to
1452 — the same kind of glitch). A different kind: League One and League Two
2019/20 have 51 matches, almost all between 11 Jan and 8 Feb 2020, whose
streams span the whole match but carry only ~280–380 events (median ~1,450):
thin collection, not truncation. Later finds: Argentina 2016/17 1122127
Belgrano 0-1 Defensa y Justicia stops at minute 5 (107 events); EURO 2024
qualifying 1691295 Belgium 1-1 Sweden stops at minute 47 because it was
abandoned at half-time after the Brussels shooting (result kept); the Aug 2023
Community Shield 1727102 Arsenal 1-1 Man City has 256 events over the whole
match. In the current seasons: 2. Bundesliga 2026/27 1995702 Karlsruher SC 2-1
Arminia Bielefeld stops at minute 49 (743 events), and Brasileirão 2026 1955886
Red Bull Bragantino 3-1 Internacional has 704 events with minutes up to 5258.
`check_dump.py` prints the
per-season minimum event count so these stand out; filter on event count or
`secondHalfStartedAtUtc` when analysing.

### Runs so far

| season | ids (`stage / season / region / tournament`) | dir | result | notes |
|---|---|---|---|---|
| Premier League 2025/26 | 24533 / 10743 / 252 / 2 | `data/gb-eng/premier-league/2025-2026` | 380/380, 577,884 events, 15,189 player rows, 542 MB, ~55 min | 24 × 502 in bursts before the 5xx backoff existed → 6 matches skipped, one restart, then clean |
| LaLiga 2025/26 | 24622 / 10803 / 206 / 4 | `data/es/laliga/2025-2026` | 380/380, 577,205 events, 16,939 player rows, 552 MB, ~42 min | 4 backoffs, 0 errors, no restart |
| Bundesliga 2025/26 | 24478 / 10720 / 81 / 3 | `data/de/bundesliga/2025-2026` | 306/306, 478,270 events, 12,219 player rows, 450 MB, 28 min | home server; 0 backoffs, 0 errors |
| Ligue 1 2025/26 | 24609 / 10792 / 74 / 22 | `data/fr/ligue-1/2025-2026` | 306/306, 467,318 events, 12,199 player rows, 440 MB, 28 min | home server; 0 backoffs, 0 errors. Match 1911525 (Nantes–Toulouse, 17 May 2026) has only 410 events: abandoned at 21', recorded as 0-0 FT with `secondHalfStartedAtUtc: null` — filter on that when analysing |
| Serie A 2025/26 | 24500 / 10732 / 108 / 5 | `data/it/serie-a/2025-2026` | 380/380, 562,672 events, 17,773 player rows, 546 MB, 35 min | home server; 2 backoffs (one 502 pair on `matchesfeed/1901345`), 0 errors |
| Premier League 2024/25 | 23400 / 10316 / 252 / 2 | `data/gb-eng/premier-league/2024-2025` | 380/380, 579,473 events, 15,188 player rows, 569 MB, 34 min | home server; clean |
| Premier League 2023/24 | 22076 / 9618 / 252 / 2 | `.../2023-2024` | 380/380, 606,065 events, 15,180 player rows, 589 MB, 34 min | clean |
| Premier League 2022/23 | 20934 / 9075 / 252 / 2 | `.../2022-2023` | 380/380, 593,560 events, 15,185 player rows, 574 MB, 34 min | clean |
| Premier League 2021/22 | 19793 / 8618 / 252 / 2 | `.../2021-2022` | 377/380 + 3 no-data, 589,026 events, 15,045 player rows, 565 MB, 34 min | the run that exposed the `null` feeds (see "Matches with no data at all"); re-run once on the fixed code (`run2.log`) to record `no_data` |
| Premier League 2020/21 | 18685 / 8228 / 252 / 2 | `.../2020-2021` | 380/380, 606,820 events, 14,643 player rows, 577 MB, 34 min | clean |
| Premier League 2019/20 | 17590 / 7811 / 252 / 2 | `.../2019-2020` | 379/380 + 1 no-data (1376255 Burnley–Sheffield Utd, 5 Jul 2020), 608,641 events, 13,995 player rows, 549 MB, 34 min | 3 backoffs on one match centre (recovered on the 4th try) |
| Premier League 2018/19 | 16368 / 7361 / 252 / 2 | `.../2018-2019` | 380/380, 611,586 events, 13,679 player rows, 549 MB, 34 min | 3 backoffs on the `?d=201903` month feed (recovered) |
| Premier League 2017/18 | 15151 / 6829 / 252 / 2 | `.../2017-2018` | 380/380, 607,856 events, 13,675 player rows, 547 MB, 34 min | clean |
| Premier League 2016/17 | 13796 / 6335 / 252 / 2 | `.../2016-2017` | 380/380, 597,970 events, 13,679 player rows, 541 MB, 34 min | clean |
| Premier League 2015/16 | 12496 / 5826 / 252 / 2 | `.../2015-2016` | 380/380, 599,445 events, 13,678 player rows, 540 MB, 34 min | clean |
| Bundesliga 2024/25 | 23471 / 10365 / 81 / 3 | `data/de/bundesliga/2024-2025` | 306/306, 479,962 events, 12,208 player rows, 469 MB, 27 min | clean |
| Bundesliga 2023/24 | 22128 / 9649 / 81 / 3 | `data/de/bundesliga/2023-2024` | 306/306, 492,738 events, 12,152 player rows, 479 MB, 27 min | clean |
| Bundesliga 2022/23 | 21026 / 9120 / 81 / 3 | `data/de/bundesliga/2022-2023` | 304/306 + 2 no-data, 476,937 events, 12,092 player rows, 461 MB, 26 min | no_data: [1643097, 1643214] |
| Bundesliga 2021/22 | 19862 / 8667 / 81 / 3 | `data/de/bundesliga/2021-2022` | 306/306, 486,860 events, 12,125 player rows, 467 MB, 27 min | 1 backoff(s) |
| Bundesliga 2020/21 | 18762 / 8279 / 81 / 3 | `data/de/bundesliga/2020-2021` | 306/306, 496,948 events, 12,152 player rows, 474 MB, 27 min | clean |
| Bundesliga 2019/20 | 17682 / 7872 / 81 / 3 | `data/de/bundesliga/2019-2020` | 306/306, 493,381 events, 12,102 player rows, 451 MB, 27 min | clean |
| Bundesliga 2018/19 | 16427 / 7405 / 81 / 3 | `data/de/bundesliga/2018-2019` | 306/306, 489,736 events, 11,012 player rows, 442 MB, 27 min | clean |
| Bundesliga 2017/18 | 15243 / 6902 / 81 / 3 | `data/de/bundesliga/2017-2018` | 306/306, 479,619 events, 11,007 player rows, 437 MB, 26 min | clean |
| Bundesliga 2016/17 | 13872 / 6392 / 81 / 3 | `data/de/bundesliga/2016-2017` | 306/306, 481,741 events, 11,012 player rows, 438 MB, 27 min | clean |
| Bundesliga 2015/16 | 12559 / 5870 / 81 / 3 | `data/de/bundesliga/2015-2016` | 306/306, 483,420 events, 10,987 player rows, 440 MB, 27 min | clean |
| LaLiga 2024/25 | 23401 / 10317 / 206 / 4 | `data/es/laliga/2024-2025` | 380/380, 572,998 events, 16,925 player rows, 571 MB, 34 min | clean |
| LaLiga 2023/24 | 22176 / 9682 / 206 / 4 | `data/es/laliga/2023-2024` | 380/380, 586,770 events, 16,688 player rows, 579 MB, 33 min | clean |
| LaLiga 2022/23 | 21073 / 9149 / 206 / 4 | `data/es/laliga/2022-2023` | 380/380, 575,428 events, 16,726 player rows, 568 MB, 33 min | clean |
| LaLiga 2021/22 | 19895 / 8681 / 206 / 4 | `data/es/laliga/2021-2022` | 379/380 + 1 no-data, 577,728 events, 16,717 player rows, 568 MB, 34 min | no_data: [1559829]; 4 backoff(s) |
| LaLiga 2020/21 | 18851 / 8321 / 206 / 4 | `data/es/laliga/2020-2021` | 380/380, 576,851 events, 16,572 player rows, 563 MB, 33 min | clean |
| LaLiga 2019/20 | 17702 / 7889 / 206 / 4 | `data/es/laliga/2019-2020` | 380/380, 577,880 events, 14,687 player rows, 536 MB, 33 min | clean |
| LaLiga 2018/19 | 16546 / 7466 / 206 / 4 | `data/es/laliga/2018-2019` | 380/380, 585,500 events, 13,680 player rows, 530 MB, 33 min | clean |
| LaLiga 2017/18 | 15375 / 6960 / 206 / 4 | `data/es/laliga/2017-2018` | 380/380, 590,695 events, 13,679 player rows, 535 MB, 33 min | clean |
| LaLiga 2016/17 | 13955 / 6436 / 206 / 4 | `data/es/laliga/2016-2017` | 380/380, 589,137 events, 13,676 player rows, 533 MB, 34 min | clean |
| LaLiga 2015/16 | 12647 / 5933 / 206 / 4 | `data/es/laliga/2015-2016` | 380/380, 587,098 events, 13,679 player rows, 531 MB, 33 min | clean |
| Ligue 1 2024/25 | 23414 / 10329 / 74 / 22 | `data/fr/ligue-1/2024-2025` | 306/306, 476,172 events, 12,215 player rows, 466 MB, 27 min | clean |
| Ligue 1 2023/24 | 22105 / 9635 / 74 / 22 | `data/fr/ligue-1/2023-2024` | 305/306 + 1 no-data, 479,246 events, 12,185 player rows, 466 MB, 27 min | no_data: [1741059] |
| Ligue 1 2022/23 | 21037 / 9129 / 74 / 22 | `data/fr/ligue-1/2022-2023` | 379/380 + 1 no-data, 596,859 events, 15,027 player rows, 575 MB, 34 min | no_data: [1643925] |
| Ligue 1 2021/22 | 19866 / 8671 / 74 / 22 | `data/fr/ligue-1/2021-2022` | 375/380 + 5 no-data, 591,347 events, 14,889 player rows, 570 MB, 33 min | no_data: [1558343, 1558484, 1558514, 1558457, 1558548] |
| Ligue 1 2020/21 | 18594 / 8185 / 74 / 22 | `data/fr/ligue-1/2020-2021` | 380/380, 608,465 events, 15,140 player rows, 583 MB, 34 min | 1 backoff(s) |
| Ligue 1 2019/20 | 17593 / 7814 / 74 / 22 | `data/fr/ligue-1/2019-2020` | 279/279, 444,564 events, 10,041 player rows, 399 MB, 26 min | 21 fixture(s) not finished (abandoned/postponed) |
| Ligue 1 2018/19 | 16348 / 7344 / 74 / 22 | `data/fr/ligue-1/2018-2019` | 380/380, 591,669 events, 13,658 player rows, 533 MB, 34 min | clean |
| Ligue 1 2017/18 | 15155 / 6833 / 74 / 22 | `data/fr/ligue-1/2017-2018` | 380/380, 600,665 events, 13,669 player rows, 541 MB, 33 min | clean |
| Ligue 1 2016/17 | 13768 / 6318 / 74 / 22 | `data/fr/ligue-1/2016-2017` | 379/379, 604,964 events, 13,617 player rows, 543 MB, 34 min | 2 fixture(s) not finished (abandoned/postponed); 3 backoff(s) |
| Ligue 1 2015/16 | 12501 / 5830 / 74 / 22 | `data/fr/ligue-1/2015-2016` | 380/380, 608,756 events, 13,670 player rows, 546 MB, 34 min | 1 fixture(s) not finished (abandoned/postponed) |
| Serie A 2024/25 | 23490 / 10375 / 108 / 5 | `data/it/serie-a/2024-2025` | 380/380, 556,652 events, 17,704 player rows, 563 MB, 34 min | clean |
| Serie A 2023/24 | 22143 / 9659 / 108 / 5 | `data/it/serie-a/2023-2024` | 380/380, 568,200 events, 17,698 player rows, 572 MB, 33 min | clean |
| Serie A 2022/23 | 21087 / 9159 / 108 / 5 | `data/it/serie-a/2022-2023` | 374/380 + 6 no-data, 573,355 events, 17,559 player rows, 570 MB, 33 min | no_data: [1651789, 1651493, 1651573, 1651673, 1651695, 1651772] |
| Serie A 2021/22 | 19982 / 8735 / 108 / 5 | `data/it/serie-a/2021-2022` | 374/380 + 6 no-data, 576,928 events, 16,666 player rows, 568 MB, 33 min | no_data: [1575817, 1575876, 1575881, 1575889, 1575891, 1575896] |
| Serie A 2020/21 | 18873 / 8330 / 108 / 5 | `data/it/serie-a/2020-2021` | 380/380, 601,138 events, 17,065 player rows, 589 MB, 33 min | clean |
| Serie A 2019/20 | 17835 / 7928 / 108 / 5 | `data/it/serie-a/2019-2020` | 380/380, 590,346 events, 16,804 player rows, 553 MB, 34 min | clean |
| Serie A 2018/19 | 16548 / 7468 / 108 / 5 | `data/it/serie-a/2018-2019` | 380/380, 595,755 events, 16,739 player rows, 554 MB, 33 min | clean |
| Serie A 2017/18 | 15404 / 6974 / 108 / 5 | `data/it/serie-a/2017-2018` | 380/380, 606,310 events, 16,899 player rows, 564 MB, 35 min | 7 backoff(s); 1 ERROR(s) in first pass, re-run filled them |
| Serie A 2016/17 | 14014 / 6461 / 108 / 5 | `data/it/serie-a/2016-2017` | 380/380, 605,581 events, 16,911 player rows, 564 MB, 34 min | clean |
| Serie A 2015/16 | 12770 / 5970 / 108 / 5 | `data/it/serie-a/2015-2016` | 380/380, 597,923 events, 16,746 player rows, 555 MB, 35 min | clean |

| Eredivisie 2025/26 | 24542 / 10752 / 155 / 13 | `data/nl/eredivisie/2025-2026` | 306/306, 457,615 events, 13,453 player rows, 438 MB, 27 min | clean |
| Eredivisie 2024/25 | 23405 / 10321 / 155 / 13 | `data/nl/eredivisie/2024-2025` | 306/306, 468,310 events, 13,463 player rows, 446 MB, 27 min | clean |
| Eredivisie 2023/24 | 22225 / 9705 / 155 / 13 | `data/nl/eredivisie/2023-2024` | 306/306, 471,953 events, 13,229 player rows, 465 MB, 28 min | clean |
| Eredivisie 2022/23 | 21021 / 9112 / 155 / 13 | `data/nl/eredivisie/2022-2023` | 306/306, 477,024 events, 13,264 player rows, 474 MB, 28 min | clean |
| Eredivisie 2022/23 — Eredivisie ECL Playoff | 22045 / 9112 / 155 / 13 | `data/nl/eredivisie/2022-2023/eredivisie-ecl-playoff` | 5/6 + 1 no-data, 8,333 events, 222 player rows, 8 MB, 1 min | no data: 1727111 |
| Eredivisie 2021/22 | 19802 / 8625 / 155 / 13 | `data/nl/eredivisie/2021-2022` | 306/306, 488,248 events, 13,165 player rows, 482 MB, 28 min | clean |
| Eredivisie 2021/22 — Eredivisie ECL Playoff | 20892 / 8625 / 155 / 13 | `data/nl/eredivisie/2021-2022/eredivisie-ecl-playoff` | 6/6, 9,900 events, 267 player rows, 12 MB, 1 min | clean |
| Eredivisie 2020/21 | 18596 / 8187 / 155 / 13 | `data/nl/eredivisie/2020-2021` | 306/306, 489,013 events, 13,069 player rows, 475 MB, 27 min | clean |
| Eredivisie 2020/21 — Eredivisie ECL Playoff | 19720 / 8187 / 155 / 13 | `data/nl/eredivisie/2020-2021/eredivisie-ecl-playoff` | 3/3, 4,769 events, 131 player rows, 7 MB, 1 min | clean |
| Eredivisie 2019/20 | 17594 / 7815 / 155 / 13 | `data/nl/eredivisie/2019-2020` | 232/232, 372,170 events, 9,595 player rows, 341 MB, 21 min | 250 fixture rows (18 abandoned/postponed) |
| Eredivisie 2018/19 — Europa League Playoff | 17382 / 7354 / 155 / 13 | `data/nl/eredivisie/2018-2019/europa-league-playoff` | 6/6, 9,280 events, 232 player rows, 10 MB, 1 min | clean |
| Eredivisie 2018/19 | 16360 / 7354 / 155 / 13 | `data/nl/eredivisie/2018-2019` | 306/306, 477,935 events, 12,521 player rows, 450 MB, 28 min | 5 backoffs; 307 fixture rows (1 abandoned/postponed) |
| Eredivisie 2017/18 — Europa League Playoff | 16192 / 6826 / 155 / 13 | `data/nl/eredivisie/2017-2018/europa-league-playoff` | 6/6, 8,736 events, 245 player rows, 10 MB, 1 min | clean |
| Eredivisie 2017/18 | 15148 / 6826 / 155 / 13 | `data/nl/eredivisie/2017-2018` | 306/306, 471,947 events, 12,452 player rows, 446 MB, 27 min | clean |
| Eredivisie 2016/17 | 13792 / 6331 / 155 / 13 | `data/nl/eredivisie/2016-2017` | 306/306, 468,508 events, 12,432 player rows, 444 MB, 27 min | clean |
| Eredivisie 2016/17 — Europa League Playoff | 15035 / 6331 / 155 / 13 | `data/nl/eredivisie/2016-2017/europa-league-playoff` | 6/6, 9,392 events, 247 player rows, 11 MB, 1 min | clean |
| Eredivisie 2015/16 | 12467 / 5810 / 155 / 13 | `data/nl/eredivisie/2015-2016` | 306/306, 463,292 events, 11,012 player rows, 432 MB, 27 min | clean |
| Eredivisie 2015/16 — Europa League Playoff | 13622 / 5810 / 155 / 13 | `data/nl/eredivisie/2015-2016/europa-league-playoff` | 6/6, 9,306 events, 216 player rows, 10 MB, 1 min | clean |
| Pro League 2025/26 | 24549 / 10759 / 22 / 18 | `data/be/jupiler-pro-league/2025-2026` | 240/240, 360,904 events, 9,591 player rows, 339 MB, 21 min | clean |
| Pro League 2024/25 | 23382 / 10304 / 22 / 18 | `data/be/jupiler-pro-league/2024-2025` | 239/240 + 1 no-data, 370,185 events, 9,523 player rows, 474 MB, 21 min | no data: 1869120; 241 fixture rows (1 abandoned/postponed) |
| Pro League 2024/25 — Playoff Championship | 24242 / 10304 / 22 / 18 | `data/be/jupiler-pro-league/2024-2025/playoff-championship` | 30/30, 45,330 events, 1,190 player rows, 47 MB, 3 min | clean |
| Pro League 2024/25 — Playoff ECL grp. A | 24241 / 10304 / 22 / 18 | `data/be/jupiler-pro-league/2024-2025/playoff-ecl-grp-a` | 30/30, 45,248 events, 1,186 player rows, 46 MB, 3 min | clean |
| Pro League 2024/25 — Belgian Pro League Playoff Relegation Group | 24207 / 10304 / 22 / 18 | `data/be/jupiler-pro-league/2024-2025/belgian-pro-league-playoff-relegation-group` | 12/12, 18,370 events, 478 player rows, 20 MB, 1 min | clean |
| Pro League 2023/24 | 22144 / 9660 / 22 / 18 | `data/be/jupiler-pro-league/2023-2024` | 239/240 + 1 no-data, 381,667 events, 8,897 player rows, 442 MB, 21 min | no data: 1735506 |
| Pro League 2023/24 — Playoff Championship | 23041 / 9660 / 22 / 18 | `data/be/jupiler-pro-league/2023-2024/playoff-championship` | 21/30 + 9 no-data, 32,702 events, 837 player rows, 34 MB, 2 min | no data: 1811301, 1811283, 1811288, 1811294, 1811293, 1811292, 1811291, 1811290, 1811289 |
| Pro League 2023/24 — Playoff ECL grp. A | 23042 / 9660 / 22 / 18 | `data/be/jupiler-pro-league/2023-2024/playoff-ecl-grp-a` | 21/30 + 9 no-data, 32,005 events, 832 player rows, 32 MB, 2 min | no data: 1811339, 1811337, 1811336, 1811334, 1811332, 1811342, 1811341, 1811340, 1811315 |
| Pro League 2023/24 — Belgian Pro League Playoff Relegation Group | 23040 / 9660 / 22 / 18 | `data/be/jupiler-pro-league/2023-2024/belgian-pro-league-playoff-relegation-group` | 7/12 + 5 no-data, 11,250 events, 280 player rows, 11 MB, 1 min | no data: 1811305, 1811306, 1811307, 1811308, 1811309 |
| Pro League 2022/23 | 21083 / 9156 / 22 / 18 | `data/be/jupiler-pro-league/2022-2023` | 305/305, 466,215 events, 10,982 player rows, 482 MB, 27 min | 1 backoff; 306 fixture rows (1 abandoned/postponed) |
| Pro League 2022/23 — Playoff Championship | 21942 / 9156 / 22 / 18 | `data/be/jupiler-pro-league/2022-2023/playoff-championship` | 12/12, 17,630 events, 432 player rows, 19 MB, 1 min | clean |
| Pro League 2022/23 — Playoff ECL grp. A | 21943 / 9156 / 22 / 18 | `data/be/jupiler-pro-league/2022-2023/playoff-ecl-grp-a` | 12/12, 18,882 events, 432 player rows, 18 MB, 1 min | clean |
| Pro League 2021/22 | 19808 / 8627 / 22 / 18 | `data/be/jupiler-pro-league/2021-2022` | 305/306 + 1 no-data, 469,258 events, 10,983 player rows, 487 MB, 28 min | 3 backoffs; 1 match answered the 404 page (see 'Matches with no data'), re-run recorded it as no-data; no data: 1547045 |
| Pro League 2021/22 — Playoff Championship | 20788 / 8627 / 22 / 18 | `data/be/jupiler-pro-league/2021-2022/playoff-championship` | 12/12, 17,926 events, 433 player rows, 19 MB, 1 min | clean |
| Pro League 2021/22 — Playoff ECL grp. A | 20789 / 8627 / 22 / 18 | `data/be/jupiler-pro-league/2021-2022/playoff-ecl-grp-a` | 12/12, 18,371 events, 432 player rows, 20 MB, 1 min | clean |
| Pro League 2020/21 — Playoff Championship | 19624 / 8197 / 22 / 18 | `data/be/jupiler-pro-league/2020-2021/playoff-championship` | 12/12, 18,874 events, 432 player rows, 20 MB, 1 min | clean |
| Pro League 2020/21 — Playoff ECL grp. A | 19625 / 8197 / 22 / 18 | `data/be/jupiler-pro-league/2020-2021/playoff-ecl-grp-a` | 12/12, 18,980 events, 432 player rows, 20 MB, 1 min | clean |
| Pro League 2020/21 | 18620 / 8197 / 22 / 18 | `data/be/jupiler-pro-league/2020-2021` | 306/306, 472,373 events, 11,015 player rows, 492 MB, 27 min | clean |
| Premiership 2025/26 | 24550 / 10760 / 253 / 20 | `data/gb-sct/premiership/2025-2026` | 198/198, 300,730 events, 7,912 player rows, 283 MB, 18 min | clean |
| Premiership 2024/25 | 23451 / 10351 / 253 / 20 | `data/gb-sct/premiership/2024-2025` | 198/198, 295,564 events, 7,900 player rows, 322 MB, 18 min | clean |
| Premiership 2024/25 — Premiership Championship Group | 24295 / 10351 / 253 / 20 | `data/gb-sct/premiership/2024-2025/premiership-championship-group` | 15/15, 22,032 events, 593 player rows, 22 MB, 2 min | clean |
| Premiership 2024/25 — Premiership Relegation Group | 24296 / 10351 / 253 / 20 | `data/gb-sct/premiership/2024-2025/premiership-relegation-group` | 15/15, 21,067 events, 597 player rows, 21 MB, 2 min | clean |
| Premiership 2023/24 — Premiership Championship Group | 23124 / 9713 / 253 / 20 | `data/gb-sct/premiership/2023-2024/premiership-championship-group` | 15/15, 22,163 events, 600 player rows, 23 MB, 2 min | clean |
| Premiership 2023/24 — Premiership Relegation Group | 23125 / 9713 / 253 / 20 | `data/gb-sct/premiership/2023-2024/premiership-relegation-group` | 15/15, 21,241 events, 592 player rows, 21 MB, 2 min | clean |
| Premiership 2023/24 | 22235 / 9713 / 253 / 20 | `data/gb-sct/premiership/2023-2024` | 198/198, 299,028 events, 7,879 player rows, 334 MB, 18 min | clean |
| Premiership 2022/23 — Premiership Championship Group | 21947 / 9125 / 253 / 20 | `data/gb-sct/premiership/2022-2023/premiership-championship-group` | 15/15, 22,117 events, 599 player rows, 23 MB, 2 min | clean |
| Premiership 2022/23 — Premiership Relegation Group | 21948 / 9125 / 253 / 20 | `data/gb-sct/premiership/2022-2023/premiership-relegation-group` | 15/15, 21,048 events, 584 player rows, 21 MB, 2 min | clean |
| Premiership 2022/23 | 21031 / 9125 / 253 / 20 | `data/gb-sct/premiership/2022-2023` | 198/198, 290,811 events, 7,875 player rows, 327 MB, 18 min | clean |
| Premiership 2021/22 | 19821 / 8636 / 253 / 20 | `data/gb-sct/premiership/2021-2022` | 198/198, 294,903 events, 7,377 player rows, 327 MB, 18 min | clean |
| Premiership 2021/22 — Premiership Championship Group | 20784 / 8636 / 253 / 20 | `data/gb-sct/premiership/2021-2022/premiership-championship-group` | 15/15, 22,651 events, 588 player rows, 23 MB, 2 min | clean |
| Premiership 2021/22 — Premiership Relegation Group | 20785 / 8636 / 253 / 20 | `data/gb-sct/premiership/2021-2022/premiership-relegation-group` | 15/15, 21,634 events, 583 player rows, 22 MB, 2 min | clean |
| Premiership 2020/21 — Premiership Championship Group | 19535 / 8191 / 253 / 20 | `data/gb-sct/premiership/2020-2021/premiership-championship-group` | 15/15, 23,171 events, 580 player rows, 23 MB, 2 min | clean |
| Premiership 2020/21 — Premiership Relegation Group | 19536 / 8191 / 253 / 20 | `data/gb-sct/premiership/2020-2021/premiership-relegation-group` | 15/15, 22,419 events, 587 player rows, 22 MB, 2 min | clean |
| Premiership 2020/21 | 18606 / 8191 / 253 / 20 | `data/gb-sct/premiership/2020-2021` | 198/198, 298,931 events, 7,830 player rows, 331 MB, 18 min | clean |

| Championship 2025/26 | 24580 / 10784 / 252 / 7 | `data/gb-eng/championship/2025-2026` | 552/552, 813,541 events, 22,073 player rows, 774 MB, 49 min | clean |
| Championship 2025/26 — Championship Playoff | 25405 / 10784 / 252 / 7 | `data/gb-eng/championship/2025-2026/championship-playoff` | 5/5, 7,581 events, 200 player rows, 7 MB, 1 min | clean |
| Championship 2024/25 — Championship Playoff | 24355 / 10343 / 252 / 7 | `data/gb-eng/championship/2024-2025/championship-playoff` | 5/5, 7,648 events, 199 player rows, 10 MB, 1 min | clean |
| Championship 2024/25 | 23427 / 10343 / 252 / 7 | `data/gb-eng/championship/2024-2025` | 552/552, 815,007 events, 22,070 player rows, 777 MB, 49 min | clean |
| Championship 2023/24 — Championship Playoff | 23160 / 9622 / 252 / 7 | `data/gb-eng/championship/2023-2024/championship-playoff` | 5/5, 7,113 events, 200 player rows, 10 MB, 1 min | clean |
| Championship 2023/24 | 22080 / 9622 / 252 / 7 | `data/gb-eng/championship/2023-2024` | 552/552, 861,912 events, 21,996 player rows, 847 MB, 49 min | clean |
| Championship 2022/23 — Championship Playoff | 21990 / 9141 / 252 / 7 | `data/gb-eng/championship/2022-2023/championship-playoff` | 5/5, 8,083 events, 180 player rows, 11 MB, 1 min | clean |
| Championship 2022/23 | 21050 / 9141 / 252 / 7 | `data/gb-eng/championship/2022-2023` | 550/552 + 2 no-data, 823,631 events, 19,800 player rows, 794 MB, 49 min | no data: 1648129, 1648159 |
| Championship 2021/22 | 19794 / 8619 / 252 / 7 | `data/gb-eng/championship/2021-2022` | 552/552, 828,534 events, 19,843 player rows, 793 MB, 49 min | clean |
| Championship 2021/22 — Championship Playoff | 20802 / 8619 / 252 / 7 | `data/gb-eng/championship/2021-2022/championship-playoff` | 5/5, 7,516 events, 180 player rows, 10 MB, 1 min | clean |
| Championship 2020/21 — Championship Playoff | 19661 / 8304 / 252 / 7 | `data/gb-eng/championship/2020-2021/championship-playoff` | 5/5, 6,872 events, 199 player rows, 10 MB, 1 min | clean |
| Championship 2020/21 | 18825 / 8304 / 252 / 7 | `data/gb-eng/championship/2020-2021` | 552/552, 819,598 events, 21,456 player rows, 792 MB, 49 min | 2 backoffs |
| Championship 2019/20 | 17629 / 7840 / 252 / 7 | `data/gb-eng/championship/2019-2020` | 552/552, 826,438 events, 20,279 player rows, 763 MB, 49 min | clean |
| Championship 2019/20 — Championship Playoff | 18673 / 7840 / 252 / 7 | `data/gb-eng/championship/2019-2020/championship-playoff` | 5/5, 8,021 events, 200 player rows, 10 MB, 1 min | clean |
| Championship 2018/19 | 16389 / 7379 / 252 / 7 | `data/gb-eng/championship/2018-2019` | 551/552 + 1 no-data, 840,155 events, 19,823 player rows, 771 MB, 49 min | no data: 1290211 |
| Championship 2018/19 — Championship Playoff | 17369 / 7379 / 252 / 7 | `data/gb-eng/championship/2018-2019/championship-playoff` | 5/5, 7,690 events, 180 player rows, 10 MB, 1 min | clean |
| Championship 2017/18 — Championship Playoff | 16231 / 6848 / 252 / 7 | `data/gb-eng/championship/2017-2018/championship-playoff` | 5/5, 7,732 events, 180 player rows, 10 MB, 1 min | clean |
| Championship 2017/18 | 15177 / 6848 / 252 / 7 | `data/gb-eng/championship/2017-2018` | 552/552, 852,580 events, 19,869 player rows, 780 MB, 48 min | clean |
| Championship 2016/17 | 13832 / 6365 / 252 / 7 | `data/gb-eng/championship/2016-2017` | 552/552, 842,563 events, 19,864 player rows, 775 MB, 49 min | 2 backoffs |
| Championship 2016/17 — Championship Playoff | 14976 / 6365 / 252 / 7 | `data/gb-eng/championship/2016-2017/championship-playoff` | 5/5, 8,218 events, 180 player rows, 10 MB, 1 min | clean |
| Championship 2015/16 | 12497 / 5827 / 252 / 7 | `data/gb-eng/championship/2015-2016` | 552/552, 845,293 events, 19,864 player rows, 776 MB, 50 min | 6 backoffs |
| Championship 2015/16 — Championship Playoff | 13644 / 5827 / 252 / 7 | `data/gb-eng/championship/2015-2016/championship-playoff` | 5/5, 7,408 events, 180 player rows, 10 MB, 1 min | clean |
| Liga Portugal 2025/26 | 24568 / 10774 / 177 / 21 | `data/pt/liga-portugal/2025-2026` | 306/306, 443,607 events, 12,221 player rows, 422 MB, 27 min | clean |
| Liga Portugal 2024/25 | 23494 / 10378 / 177 / 21 | `data/pt/liga-portugal/2024-2025` | 306/306, 447,579 events, 12,217 player rows, 424 MB, 27 min | clean |
| Liga Portugal 2023/24 | 22254 / 9730 / 177 / 21 | `data/pt/liga-portugal/2023-2024` | 306/306, 461,409 events, 12,224 player rows, 453 MB, 27 min | clean |
| Liga Portugal 2022/23 | 21149 / 9191 / 177 / 21 | `data/pt/liga-portugal/2022-2023` | 306/306, 467,939 events, 12,215 player rows, 455 MB, 28 min | 2 backoffs |
| Liga Portugal 2021/22 | 19947 / 8714 / 177 / 21 | `data/pt/liga-portugal/2021-2022` | 306/306, 457,548 events, 12,175 player rows, 446 MB, 27 min | clean |
| Liga Portugal 2020/21 | 18842 / 8315 / 177 / 21 | `data/pt/liga-portugal/2020-2021` | 306/306, 459,051 events, 12,200 player rows, 441 MB, 27 min | clean |
| Liga Portugal 2019/20 | 17710 / 7893 / 177 / 21 | `data/pt/liga-portugal/2019-2020` | 306/306, 447,221 events, 11,316 player rows, 416 MB, 27 min | clean |
| Liga Portugal 2018/19 | 16461 / 7429 / 177 / 21 | `data/pt/liga-portugal/2018-2019` | 306/306, 436,364 events, 11,010 player rows, 402 MB, 27 min | clean |
| Liga Portugal 2017/18 | 15323 / 6933 / 177 / 21 | `data/pt/liga-portugal/2017-2018` | 306/306, 436,163 events, 11,020 player rows, 402 MB, 28 min | 5 backoffs |
| Liga Portugal 2016/17 | 13957 / 6438 / 177 / 21 | `data/pt/liga-portugal/2016-2017` | 306/306, 439,147 events, 11,007 player rows, 403 MB, 28 min | clean |
| Süper Lig 2025/26 | 24627 / 10807 / 225 / 17 | `data/tr/super-lig/2025-2026` | 306/306, 432,786 events, 12,732 player rows, 416 MB, 28 min | 1 backoff |
| Süper Lig 2024/25 | 23530 / 10397 / 225 / 17 | `data/tr/super-lig/2024-2025` | 342/342, 491,556 events, 14,270 player rows, 471 MB, 31 min | clean |
| Süper Lig 2023/24 | 22331 / 9764 / 225 / 17 | `data/tr/super-lig/2023-2024` | 380/380, 559,428 events, 15,877 player rows, 530 MB, 34 min | clean |
| Süper Lig 2022/23 | 21137 / 9183 / 225 / 17 | `data/tr/super-lig/2022-2023` | 312/342 + 30 no-data, 481,570 events, 13,070 player rows, 452 MB, 29 min | no data: 30 matches |
| Süper Lig 2021/22 | 19975 / 8732 / 225 / 17 | `data/tr/super-lig/2021-2022` | 378/380 + 2 no-data, 577,492 events, 15,779 player rows, 540 MB, 34 min | no data: 1574697, 1574774 |
| Süper Lig 2020/21 | 18838 / 8313 / 225 / 17 | `data/tr/super-lig/2020-2021` | 420/420, 632,624 events, 17,453 player rows, 593 MB, 38 min | clean |
| Süper Lig 2019/20 | 17795 / 7912 / 225 / 17 | `data/tr/super-lig/2019-2020` | 306/306, 462,671 events, 12,694 player rows, 431 MB, 28 min | clean |
| Süper Lig 2018/19 | 16477 / 7437 / 225 / 17 | `data/tr/super-lig/2018-2019` | 306/306, 467,203 events, 12,472 player rows, 432 MB, 27 min | clean |
| Süper Lig 2017/18 | 15334 / 6936 / 225 / 17 | `data/tr/super-lig/2017-2018` | 306/306, 471,922 events, 12,570 player rows, 436 MB, 27 min | clean |
| Süper Lig 2016/17 | 13974 / 6447 / 225 / 17 | `data/tr/super-lig/2016-2017` | 306/306, 462,809 events, 10,998 player rows, 421 MB, 27 min | clean |
| Süper Lig 2015/16 | 12625 / 5915 / 225 / 17 | `data/tr/super-lig/2015-2016` | 306/306, 450,035 events, 10,999 player rows, 412 MB, 27 min | clean |

| 2. Bundesliga 2025/26 | 24479 / 10721 / 81 / 6 | `data/de/2-bundesliga/2025-2026` | 306/306, 460,190 events, 12,198 player rows, 435 MB, 27 min | clean |
| 2. Bundesliga 2024/25 | 23472 / 10366 / 81 / 6 | `data/de/2-bundesliga/2024-2025` | 306/306, 453,335 events, 12,165 player rows, 429 MB, 27 min | clean |
| 2. Bundesliga 2023/24 | 22129 / 9650 / 81 / 6 | `data/de/2-bundesliga/2023-2024` | 305/306 + 1 no-data, 467,509 events, 12,122 player rows, 457 MB, 28 min | no data: 1743705 |
| 2. Bundesliga 2022/23 | 21027 / 9121 / 81 / 6 | `data/de/2-bundesliga/2022-2023` | 306/306, 460,627 events, 12,173 player rows, 447 MB, 27 min | clean |
| 2. Bundesliga 2021/22 | 19863 / 8668 / 81 / 6 | `data/de/2-bundesliga/2021-2022` | 306/306, 470,681 events, 12,167 player rows, 454 MB, 28 min | clean |
| 2. Bundesliga 2020/21 | 18763 / 8280 / 81 / 6 | `data/de/2-bundesliga/2020-2021` | 306/306, 469,498 events, 12,179 player rows, 448 MB, 27 min | clean |
| 2. Bundesliga 2019/20 | 17683 / 7873 / 81 / 6 | `data/de/2-bundesliga/2019-2020` | 306/306, 473,605 events, 12,160 player rows, 437 MB, 28 min | clean |
| 2. Bundesliga 2018/19 | 16428 / 7406 / 81 / 6 | `data/de/2-bundesliga/2018-2019` | 306/306, 470,089 events, 11,007 player rows, 425 MB, 27 min | clean |
| 2. Bundesliga 2017/18 | 15244 / 6903 / 81 / 6 | `data/de/2-bundesliga/2017-2018` | 306/306, 461,103 events, 11,007 player rows, 422 MB, 27 min | clean |
| 2. Bundesliga 2016/17 | 13873 / 6393 / 81 / 6 | `data/de/2-bundesliga/2016-2017` | 306/306, 472,355 events, 10,998 player rows, 430 MB, 27 min | clean |
| 2. Bundesliga 2015/16 | 12560 / 5871 / 81 / 6 | `data/de/2-bundesliga/2015-2016` | 306/306, 471,493 events, 10,999 player rows, 430 MB, 27 min | clean |

| Série A 2025 | 24121 / 10621 / 31 / 95 | `data/br/brasileirao/2025` | 380/380, 557,493 events, 17,349 player rows, 541 MB, 34 min | clean |
| Série A 2024 | 22961 / 10003 / 31 / 95 | `data/br/brasileirao/2024` | 380/380, 565,889 events, 17,282 player rows, 551 MB, 34 min | 6 backoffs |
| Série A 2023 | 21743 / 9428 / 31 / 95 | `data/br/brasileirao/2023` | 380/380, 583,830 events, 17,407 player rows, 567 MB, 34 min | clean |
| Série A 2022 | 20566 / 8984 / 31 / 95 | `data/br/brasileirao/2022` | 380/380, 568,142 events, 17,234 player rows, 565 MB, 39 min | 38 backoffs |
| Série A 2021 | 19551 / 8555 / 31 / 95 | `data/br/brasileirao/2021` | 380/380, 575,129 events, 17,129 player rows, 564 MB, 34 min | 6 backoffs |
| Série A 2020 | 18472 / 8158 / 31 / 95 | `data/br/brasileirao/2020` | 380/380, 573,319 events, 17,016 player rows, 567 MB, 33 min | clean |
| Série A 2019 | 17175 / 7683 / 31 / 95 | `data/br/brasileirao/2019` | 380/380, 570,126 events, 16,977 player rows, 536 MB, 33 min | clean |
| Série A 2018 | 15996 / 7243 / 31 / 95 | `data/br/brasileirao/2018` | 380/380, 583,467 events, 16,802 player rows, 546 MB, 34 min | clean |
| Série A 2017 | 14746 / 6700 / 31 / 95 | `data/br/brasileirao/2017` | 380/380, 575,169 events, 16,666 player rows, 541 MB, 34 min | clean |
| Série A 2016 | 13492 / 6242 / 31 / 95 | `data/br/brasileirao/2016` | 379/379, 575,610 events, 16,462 player rows, 537 MB, 34 min | 380 fixture rows (1 not played) |
| Série A 2015 | 12121 / 5713 / 31 / 95 | `data/br/brasileirao/2015` | 380/380, 571,831 events, 16,138 player rows, 533 MB, 33 min | clean |
| MLS 2025 — Major League Soccer Playoff | 24891 / 10568 / 233 / 85 | `data/us/major-league-soccer/2025/major-league-soccer-playoff` | 21/30 + 9 no-data, 32,646 events, 840 player rows, 32 MB, 3 min | no data: 9 matches |
| MLS 2025 | 24001 / 10568 / 233 / 85 | `data/us/major-league-soccer/2025` | 510/510, 782,168 events, 20,253 player rows, 769 MB, 45 min | clean |
| MLS 2024 — Major League Soccer Playoff | 23794 / 9927 / 233 / 85 | `data/us/major-league-soccer/2024/major-league-soccer-playoff` | 18/29 + 11 no-data, 28,529 events, 720 player rows, 31 MB, 3 min | no data: 11 matches |
| MLS 2024 | 22796 / 9927 / 233 / 85 | `data/us/major-league-soccer/2024` | 493/493, 759,759 events, 19,448 player rows, 777 MB, 44 min | clean |
| MLS 2023 — Major League Soccer Playoff | 22666 / 9365 / 233 / 85 | `data/us/major-league-soccer/2023/major-league-soccer-playoff` | 27/28 + 1 no-data, 41,627 events, 1,077 player rows, 44 MB, 3 min | no data: 1784686 |
| MLS 2023 | 21622 / 9365 / 233 / 85 | `data/us/major-league-soccer/2023` | 493/493, 745,446 events, 19,552 player rows, 770 MB, 44 min | clean |
| MLS 2022 — Major League Soccer Playoff | 21419 / 8883 / 233 / 85 | `data/us/major-league-soccer/2022/major-league-soccer-playoff` | 13/13, 20,435 events, 520 player rows, 23 MB, 2 min | clean |
| MLS 2022 | 20434 / 8883 / 233 / 85 | `data/us/major-league-soccer/2022` | 476/476, 713,194 events, 18,774 player rows, 718 MB, 42 min | clean |
| MLS 2021 — Major League Soccer Playoff | 20272 / 8545 / 233 / 85 | `data/us/major-league-soccer/2021/major-league-soccer-playoff` | 13/13, 22,311 events, 518 player rows, 24 MB, 1 min | clean |
| MLS 2021 | 19513 / 8545 / 233 / 85 | `data/us/major-league-soccer/2021` | 459/459, 701,783 events, 18,097 player rows, 700 MB, 41 min | clean |
| MLS 2020 — Major League Soccer Playoff | 19087 / 8055 / 233 / 85 | `data/us/major-league-soccer/2020/major-league-soccer-playoff` | 17/17, 29,538 events, 677 player rows, 29 MB, 2 min | clean |
| MLS 2020 | 18171 / 8055 / 233 / 85 | `data/us/major-league-soccer/2020` | 255/255, 396,798 events, 9,983 player rows, 490 MB, 23 min | 502 fixture rows (247 not played) |
| MLS 2020 — Major League Soccer Grp. A | 18541 / 8055 / 233 / 85 | `data/us/major-league-soccer/2020/major-league-soccer-grp-a` | 6/6, 8,728 events, 273 player rows, 9 MB, 1 min | 11 fixture rows (5 not played) |
| MLS 2020 — Major League Soccer Grp. B | 18542 / 8055 / 233 / 85 | `data/us/major-league-soccer/2020/major-league-soccer-grp-b` | 6/6, 8,759 events, 264 player rows, 9 MB, 1 min | 9 fixture rows (3 not played) |
| MLS 2020 — Major League Soccer Grp. C | 18543 / 8055 / 233 / 85 | `data/us/major-league-soccer/2020/major-league-soccer-grp-c` | 6/6, 9,257 events, 274 player rows, 9 MB, 1 min | clean |
| MLS 2020 — Major League Soccer Grp. D | 18544 / 8055 / 233 / 85 | `data/us/major-league-soccer/2020/major-league-soccer-grp-d` | 6/6, 9,162 events, 265 player rows, 9 MB, 1 min | clean |
| MLS 2020 — Major League Soccer Grp. E | 18545 / 8055 / 233 / 85 | `data/us/major-league-soccer/2020/major-league-soccer-grp-e` | 6/6, 9,067 events, 269 player rows, 9 MB, 0 min | 1 backoff; first run wrote an empty dump (fixtures page served without calendar), re-run on fixed code (`run2.log`) |
| MLS 2020 — Major League Soccer Grp. F | 18546 / 8055 / 233 / 85 | `data/us/major-league-soccer/2020/major-league-soccer-grp-f` | 6/6, 8,957 events, 267 player rows, 9 MB, 1 min | clean |
| MLS 2020 — Major League Soccer Championship Playoff | 18547 / 8055 / 233 / 85 | `data/us/major-league-soccer/2020/major-league-soccer-championship-playoff` | 15/15, 22,412 events, 675 player rows, 24 MB, 2 min | clean |
| MLS 2019 — Major League Soccer Playoff | 18006 / 7609 / 233 / 85 | `data/us/major-league-soccer/2019/major-league-soccer-playoff` | 13/13, 22,015 events, 468 player rows, 22 MB, 1 min | clean |
| MLS 2019 | 17011 / 7609 / 233 / 85 | `data/us/major-league-soccer/2019` | 408/408, 635,196 events, 14,633 player rows, 598 MB, 37 min | 1 backoff |
| MLS 2018 — Major League Soccer Playoff | 16768 / 7172 / 233 / 85 | `data/us/major-league-soccer/2018/major-league-soccer-playoff` | 17/17, 27,054 events, 612 player rows, 27 MB, 2 min | clean |
| MLS 2018 | 15823 / 7172 / 233 / 85 | `data/us/major-league-soccer/2018` | 391/391, 604,503 events, 14,052 player rows, 577 MB, 35 min | clean |
| MLS 2017 | 14550 / 6620 / 233 / 85 | `data/us/major-league-soccer/2017` | 374/374, 556,409 events, 13,417 player rows, 537 MB, 33 min | clean |
| MLS 2017 — Major League Soccer Playoff | 15593 / 6620 / 233 / 85 | `data/us/major-league-soccer/2017/major-league-soccer-playoff` | 17/17, 26,943 events, 612 player rows, 27 MB, 2 min | clean |
| MLS 2016 | 13276 / 6137 / 233 / 85 | `data/us/major-league-soccer/2016` | 340/340, 500,642 events, 12,198 player rows, 484 MB, 30 min | clean |
| MLS 2016 — Major League Soccer Playoff | 14288 / 6137 / 233 / 85 | `data/us/major-league-soccer/2016/major-league-soccer-playoff` | 17/17, 26,807 events, 612 player rows, 26 MB, 2 min | clean |
| MLS 2015 | 11890 / 5607 / 233 / 85 | `data/us/major-league-soccer/2015` | 340/340, 502,977 events, 12,210 player rows, 483 MB, 30 min | 2 backoffs |
| MLS 2015 — Major League Soccer Playoff | 12994 / 5607 / 233 / 85 | `data/us/major-league-soccer/2015/major-league-soccer-playoff` | 17/17, 27,070 events, 610 player rows, 26 MB, 2 min | clean |
| Premier League (RU) 2025/26 | 24555 / 10764 / 182 / 77 | `data/ru/premier-league/2025-2026` | 240/240, 341,863 events, 10,675 player rows, 329 MB, 22 min | 270 fixture rows (30 not played) |
| Premier League (RU) 2024/25 | 23417 / 10332 / 182 / 77 | `data/ru/premier-league/2024-2025` | 240/240, 351,250 events, 10,651 player rows, 337 MB, 22 min | clean |
| Premier League (RU) 2023/24 | 22201 / 9693 / 182 / 77 | `data/ru/premier-league/2023-2024` | 240/240, 339,129 events, 10,632 player rows, 328 MB, 22 min | 3 backoffs |
| Premier League (RU) 2022/23 | 21079 / 9153 / 182 / 77 | `data/ru/premier-league/2022-2023` | 240/240, 348,300 events, 10,402 player rows, 333 MB, 22 min | 2 backoffs |
| Premier League (RU) 2021/22 | 19826 / 8639 / 182 / 77 | `data/ru/premier-league/2021-2022` | 240/240, 360,717 events, 10,036 player rows, 338 MB, 22 min | clean |
| Premier League (RU) 2020/21 | 18707 / 8242 / 182 / 77 | `data/ru/premier-league/2020-2021` | 238/240 + 2 no-data, 353,657 events, 9,928 player rows, 333 MB, 21 min | no data: 1474617, 1474615 |
| Premier League (RU) 2019/20 | 17565 / 7802 / 182 / 77 | `data/ru/premier-league/2019-2020` | 236/236, 357,675 events, 10,023 player rows, 335 MB, 21 min | 240 fixture rows (4 not played) |
| Premier League (RU) 2018/19 | 16400 / 7389 / 182 / 77 | `data/ru/premier-league/2018-2019` | 240/240, 357,776 events, 9,921 player rows, 334 MB, 22 min | clean |
| Premier League (RU) 2017/18 | 15139 / 6819 / 182 / 77 | `data/ru/premier-league/2017-2018` | 240/240, 355,690 events, 10,048 player rows, 333 MB, 23 min | clean |
| Premier League (RU) 2016/17 | 13823 / 6357 / 182 / 77 | `data/ru/premier-league/2016-2017` | 240/240, 352,400 events, 10,071 player rows, 330 MB, 22 min | clean |
| Premier League (RU) 2015/16 | 12537 / 5859 / 182 / 77 | `data/ru/premier-league/2015-2016` | 240/240, 357,833 events, 9,833 player rows, 332 MB, 22 min | clean |

Rows below are one per competition-season (`batches/eng34-euro-intl.txt`, 23–24 Sep 2026); ids are `stages / season / region / tournament`, time includes any re-run.

| competition-season | stages / season / region / tournament | dir | result | notes |
|---|---|---|---|---|
| League One 2025/26 | 24581 + 25406 / 10785 / 252 / 8 | `data/gb-eng/league-one/2025-2026` | 557/557, 811,683 events, 20,043 player rows, 755 MB, 51 min | resumed after the 20:36 stop with 402 of 552 already on disk; 2 backoffs |
| League One 2024/25 | 23428 + 24356 / 10342 / 252 / 8 | `data/gb-eng/league-one/2024-2025` | 557/557, 814,696 events, 20,013 player rows, 768 MB, 50 min | clean |
| League One 2023/24 | 22081 + 23161 / 9623 / 252 / 8 | `data/gb-eng/league-one/2023-2024` | 557/557, 838,192 events, 20,024 player rows, 818 MB, 50 min | clean |
| League One 2022/23 | 21051 + 21986 / 9142 / 252 / 8 | `data/gb-eng/league-one/2022-2023` | 557/557, 806,967 events, 19,990 player rows, 787 MB, 87 min | the 23:30–00:10 502 burst: 8 matches failed after all back-offs, stage re-run clean; 188 backoffs |
| League One 2021/22 | 19795 + 20803 / 8620 / 252 / 8 | `data/gb-eng/league-one/2021-2022` | 557/557, 786,689 events, 19,974 player rows, 763 MB, 49 min | clean |
| League One 2020/21 | 18826 + 19705 / 8305 / 252 / 8 | `data/gb-eng/league-one/2020-2021` | 557/557, 809,706 events, 20,011 player rows, 786 MB, 50 min | clean |
| League One 2019/20 | 17630 + 18549 / 7841 / 252 / 8 | `data/gb-eng/league-one/2019-2020` | 405/405, 576,848 events, 14,582 player rows, 530 MB, 37 min | curtailed (COVID): 400 of 552 fixture rows finished; 21 matches of 11 Jan–1 Feb 2020 have thin ~280–380-event streams that still span the full match |
| League Two 2025/26 | 24582 + 25407 / 10786 / 252 / 9 | `data/gb-eng/league-two/2025-2026` | 557/557, 801,368 events, 19,936 player rows, 744 MB, 50 min | clean |
| League Two 2024/25 | 23429 + 24357 / 10344 / 252 / 9 | `data/gb-eng/league-two/2024-2025` | 557/557, 801,806 events, 20,006 player rows, 756 MB, 50 min | clean |
| League Two 2023/24 | 22079 + 23162 / 9621 / 252 / 9 | `data/gb-eng/league-two/2023-2024` | 556/557 + 1 no-data, 848,253 events, 19,944 player rows, 824 MB, 51 min | no data: 1732997 (Newport 3-3 Walsall); 3 backoffs |
| League Two 2022/23 | 21052 + 21991 / 9143 / 252 / 9 | `data/gb-eng/league-two/2022-2023` | 557/557, 796,041 events, 19,940 player rows, 774 MB, 51 min | 6 backoffs |
| League Two 2021/22 | 19796 + 20804 / 8621 / 252 / 9 | `data/gb-eng/league-two/2021-2022` | 557/557, 804,960 events, 19,849 player rows, 772 MB, 49 min | clean |
| League Two 2020/21 | 18827 + 19704 / 8306 / 252 / 9 | `data/gb-eng/league-two/2020-2021` | 557/557, 804,720 events, 19,899 player rows, 779 MB, 50 min | clean |
| League Two 2019/20 | 17631 + 18538 / 7842 / 252 / 9 | `data/gb-eng/league-two/2019-2020` | 444/445 + 1 no-data, 605,256 events, 15,889 player rows, 563 MB, 39 min | curtailed (COVID): 440 of 493 fixture rows finished; no data: 1382460 (Northampton 0-1 Walsall); 30 matches, 28 of them in Jan 2020, have thin ~300–380-event streams |
| Champions League 2025/26 | 24796 + 24797 / 10903 / 250 / 12 | `data/ceu/champions-league/2025-2026` | 189/189, 294,667 events, 8,245 player rows, 355 MB, 38 min | league phase + final stage; the 08:35 502 burst cost one match in each, both re-run clean; 108 backoffs |
| Champions League 2024/25 | 23663 + 24083 / 10456 / 250 / 12 | `data/ceu/champions-league/2024-2025` | 189/189, 295,503 events, 8,223 player rows, 299 MB, 17 min | league phase + final stage |
| Champions League 2023/24 | 9 stages 22489–22686 / 9664 / 250 / 12 | `data/ceu/champions-league/2023-2024` | 125/125, 200,771 events, 5,412 player rows, 202 MB, 15 min | 2 backoffs |
| Champions League 2022/23 | 9 stages 20961–20969 / 9086 / 250 / 12 | `data/ceu/champions-league/2022-2023` | 125/125, 201,786 events, 5,424 player rows, 202 MB, 14 min | clean |
| Champions League 2021/22 | 9 stages 20088–20265 / 8623 / 250 / 12 | `data/ceu/champions-league/2021-2022` | 125/125, 201,999 events, 5,422 player rows, 201 MB, 18 min | Grp. H lost one match to 502s, re-run clean; 16 backoffs |
| Champions League 2020/21 | 9 stages 18972–19130 / 8177 / 250 / 12 | `data/ceu/champions-league/2020-2021` | 117/117, 196,943 events, 5,086 player rows, 194 MB, 44 min | the ~10:00 502 burst: Grp. B and D crashed on a fixtures month, Grp. G and the final stage lost 3 and 1 matches; all four re-run clean; 182 backoffs |
| Champions League 2019/20 | 9 stages 17937–18065 / 7804 / 250 / 12 | `data/ceu/champions-league/2019-2020` | 119/119, 199,871 events, 4,390 player rows, 184 MB, 14 min | clean |
| Champions League 2018/19 | 9 stages 16651–16659 / 7352 / 250 / 12 | `data/ceu/champions-league/2018-2019` | 125/125, 205,631 events, 4,510 player rows, 191 MB, 14 min | clean |
| Champions League 2017/18 | 9 stages 15482–15619 / 6842 / 250 / 12 | `data/ceu/champions-league/2017-2018` | 125/125, 209,799 events, 4,497 player rows, 193 MB, 14 min | clean |
| Champions League 2016/17 | 9 stages 14167–14361 / 6349 / 250 / 12 | `data/ceu/champions-league/2016-2017` | 125/125, 208,085 events, 4,491 player rows, 192 MB, 14 min | clean |
| Champions League 2015/16 | 9 stages 12857–13185 / 5848 / 250 / 12 | `data/ceu/champions-league/2015-2016` | 125/125, 206,552 events, 4,490 player rows, 190 MB, 14 min | clean |
| Europa League 2025/26 | 24798 + 24799 / 10904 / 250 / 30 | `data/ceu/europa-league/2025-2026` | 189/189, 289,078 events, 8,336 player rows, 283 MB, 17 min | league phase + final stage |
| Europa League 2024/25 | 23665 + 24084 / 10458 / 250 / 30 | `data/ceu/europa-league/2024-2025` | 189/189, 297,885 events, 8,290 player rows, 361 MB, 18 min | league phase + final stage |
| Europa League 2023/24 | 9 stages 22510–22687 / 9778 / 250 / 30 | `data/ceu/europa-league/2023-2024` | 141/141, 219,883 events, 6,150 player rows, 222 MB, 16 min | clean |
| Europa League 2022/23 | 9 stages 20971–20979 / 9087 / 250 / 30 | `data/ceu/europa-league/2022-2023` | 141/141, 220,421 events, 6,209 player rows, 222 MB, 15 min | clean |
| Europa League 2021/22 | 9 stages 20106–20266 / 8741 / 250 / 30 | `data/ceu/europa-league/2021-2022` | 139/139, 223,381 events, 6,072 player rows, 222 MB, 16 min | West Ham 0-1 Dinamo Zagreb (1592276, Grp. H) has a glitched 9-event stream; 4 backoffs |
| Europa League 2020/21 | 13 stages 18981–19164 / 8178 / 250 / 30 | `data/ceu/europa-league/2020-2021` | 204/205 + 1 no-data, 325,101 events, 8,648 player rows, 322 MB, 22 min | no data: 1509039 (Villarreal 0-0 Qarabağ, Grp. I) |
| Europa League 2019/20 | 13 stages 17956–18066 / 7805 / 250 / 30 | `data/ceu/europa-league/2019-2020` | 197/197, 313,163 events, 7,213 player rows, 289 MB, 22 min | clean |
| Europa League 2018/19 | 13 stages 16677–16786 / 7353 / 250 / 30 | `data/ceu/europa-league/2018-2019` | 205/205, 327,122 events, 7,377 player rows, 302 MB, 24 min | 5 backoffs |
| Europa League 2017/18 | 13 stages 15490–15617 / 6843 / 250 / 30 | `data/ceu/europa-league/2017-2018` | 205/205, 329,604 events, 7,364 player rows, 306 MB, 23 min | Grp. A and B crashed on an empty fixtures list (HTTP 200, no 502); re-run clean |
| Europa League 2016/17 | 13 stages 14177–14368 / 6275 / 250 / 30 | `data/ceu/europa-league/2016-2017` | 205/205, 327,099 events, 7,363 player rows, 301 MB, 23 min | clean |
| Europa League 2015/16 | 13 stages 12869–13186 / 5849 / 250 / 30 | `data/ceu/europa-league/2015-2016` | 205/205, 326,058 events, 7,368 player rows, 301 MB, 23 min | clean |
| European Championship 2024 | 7 stages 21399–21415 / 9299 / 247 / 124 | `data/cint/european-championship/2024` | 51/51, 79,992 events, 2,590 player rows, 85 MB, 6 min | clean |
| European Championship 2020 | 7 stages 16297–16306 / 7329 / 247 / 124 | `data/cint/european-championship/2020` | 51/51, 83,839 events, 2,345 player rows, 87 MB, 6 min | played in 2021 |
| European Championship 2016 | 10 stages 8987–8996 / 4246 / 247 / 124 | `data/cint/european-championship/2016` | 51/51, 79,709 events, 2,326 player rows, 85 MB, 7 min | clean |
| FIFA World Cup 2022 | 9 stages 18649–18657 / 8213 / 247 / 36 | `data/cint/fifa-world-cup/2022` | 64/64, 104,665 events, 3,230 player rows, 110 MB, 8 min | clean |
| FIFA World Cup 2018 | 13 stages 12751–12763 / 5967 / 247 / 36 | `data/cint/fifa-world-cup/2018` | 64/64, 100,650 events, 2,885 player rows, 110 MB, 9 min | clean |
| UEFA Nations League A 2024/25 | 5 stages 22905–23839 / 9980 / 247 / 683 | `data/cint/uefa-nations-league-a/2024-2025` | 60/60, 94,241 events, 2,718 player rows, 94 MB, 7 min | clean |
| UEFA Nations League A 2022/23 | 5 stages 20389–21378 / 8869 / 247 / 683 | `data/cint/uefa-nations-league-a/2022-2023` | 42/52 + 10 no-data, 67,828 events, 1,917 player rows, 69 MB, 6 min | no data: 10 — the whole final group matchday (25–27 Sep 2022) and both Finals games of 18 Jun 2023; ids in `summary.json` |
| UEFA Nations League A 2020/21 | 5 stages 18457–19105 / 8154 / 247 / 683 | `data/cint/uefa-nations-league-a/2020-2021` | 51/52 + 1 no-data, 83,793 events, 2,301 player rows, 83 MB, 6 min | no data: 1457157 (Switzerland 3-0 Ukraine, a Nov 2020 walkover) |
| UEFA Nations League A 2018/19 | 5 stages 15939–16804 / 7213 / 247 / 683 | `data/cint/uefa-nations-league-a/2018-2019` | 28/28, 46,470 events, 1,263 player rows, 45 MB, 4 min | clean |
| UEFA Nations League B 2024/25 | 4 stages 22909–22912 / 9981 / 247 / 684 | `data/cint/uefa-nations-league-b/2024-2025` | 48/48, 72,879 events, 2,186 player rows, 72 MB, 5 min | clean |
| UEFA Nations League B 2022/23 | 4 stages 20399–20402 / 8873 / 247 / 684 | `data/cint/uefa-nations-league-b/2022-2023` | 42/42, 63,603 events, 1,922 player rows, 65 MB, 5 min | clean |
| UEFA Nations League B 2020/21 | 4 stages 18461–18464 / 8155 / 247 / 684 | `data/cint/uefa-nations-league-b/2020-2021` | 47/48 + 1 no-data, 74,342 events, 2,095 player rows, 74 MB, 5 min | no data: 1457166 (Romania 3-0 Norway, a Nov 2020 walkover) |
| UEFA Nations League B 2018/19 | 4 stages 15943–15946 / 7214 / 247 / 684 | `data/cint/uefa-nations-league-b/2018-2019` | 24/24, 37,285 events, 1,089 player rows, 36 MB, 3 min | clean |
| UEFA Nations League C 2024/25 | 4 stages 22913–22916 / 9982 / 247 / 685 | `data/cint/uefa-nations-league-c/2024-2025` | 48/48, 71,241 events, 2,188 player rows, 70 MB, 5 min | clean |
| UEFA Nations League C 2022/23 | 4 stages 20395–20403 / 8872 / 247 / 685 | `data/cint/uefa-nations-league-c/2022-2023` | 48/48, 71,393 events, 2,183 player rows, 72 MB, 6 min | clean |
| UEFA Nations League C 2020/21 | 5 stages 18466–19111 / 8156 / 247 / 685 | `data/cint/uefa-nations-league-c/2020-2021` | 52/52, 81,923 events, 2,293 player rows, 81 MB, 6 min | clean |
| UEFA Nations League C 2018/19 | 4 stages 15947–15950 / 7215 / 247 / 685 | `data/cint/uefa-nations-league-c/2018-2019` | 42/42, 64,044 events, 1,885 player rows, 60 MB, 5 min | clean |
| UEFA Nations League D 2024/25 | 22917 + 22918 / 9983 / 247 / 686 | `data/cint/uefa-nations-league-d/2024-2025` | 12/12, 17,279 events, 546 player rows, 17 MB, 2 min | clean |
| UEFA Nations League D 2022/23 | 20394 + 20396 / 8871 / 247 / 686 | `data/cint/uefa-nations-league-d/2022-2023` | 18/18, 25,539 events, 807 player rows, 26 MB, 2 min | clean |
| UEFA Nations League D 2020/21 | 18470 + 18471 / 8157 / 247 / 686 | `data/cint/uefa-nations-league-d/2020-2021` | 18/18, 25,300 events, 809 player rows, 26 MB, 2 min | clean |
| UEFA Nations League D 2018/19 | 4 stages 15951–15955 / 7216 / 247 / 686 | `data/cint/uefa-nations-league-d/2018-2019` | 48/48, 72,192 events, 2,101 player rows, 69 MB, 5 min | clean |
| Africa Cup of Nations 2025 | 7 stages 23785–23791 / 10508 / 247 / 104 | `data/cint/africa-cup-of-nations/2025` | 52/52, 76,043 events, 2,671 player rows, 80 MB, 7 min | clean |
| Africa Cup of Nations 2023 | 7 stages 22637–22672 / 9869 / 247 / 104 | `data/cint/africa-cup-of-nations/2023` | 52/52, 72,253 events, 2,374 player rows, 77 MB, 7 min | Zambia 1-1 Tanzania (1783957, Grp. F): 854 events with glitched minutes up to 1452 |
| Africa Cup of Nations 2021 | 7 stages 20076–20082 / 8778 / 247 / 104 | `data/cint/africa-cup-of-nations/2021` | 52/52, 71,908 events, 2,320 player rows, 76 MB, 7 min | clean |
| Africa Cup of Nations 2019 | 11 stages 17331–17351 / 7707 / 247 / 104 | `data/cint/africa-cup-of-nations/2019` | 52/52, 73,975 events, 2,327 player rows, 80 MB, 8 min | clean |
| Africa Cup of Nations 2015 | 8 stages 11736–11889 / 5578 / 247 / 104 | `data/cint/africa-cup-of-nations/2015` | 32/32, 43,132 events, 1,440 player rows, 44 MB, 5 min | clean |
| Copa America 2024 | 5 stages 22767–22868 / 9910 / 247 / 94 | `data/cint/copa-america/2024` | 32/32, 45,933 events, 1,617 player rows, 83 MB, 4 min | clean |
| Copa America 2019 | 4 stages 17102–17105 / 7656 / 247 / 94 | `data/cint/copa-america/2019` | 26/26, 39,144 events, 1,168 player rows, 65 MB, 3 min | clean |
| Copa America 2015 | 4 stages 11703–11706 / 5572 / 247 / 94 | `data/cint/copa-america/2015` | 26/26, 39,011 events, 1,173 player rows, 65 MB, 4 min | clean |
| FIFA Club World Cup 2025 | 9 stages 23861–23869 / 10539 / 247 / 67 | `data/cint/fifa-club-world-cup/2025` | 63/63, 96,924 events, 3,188 player rows, 100 MB, 8 min | clean |
| FIFA World Cup 2026 | 13 stages 23752–23764 / 10498 / 247 / 36 | `data/cint/fifa-world-cup/2026` | 104/104, 163,707 events, 5,323 player rows, 167 MB, 13 min | `batches/wc2026.txt`, 24 Sep 2026; clean |
| Argentina Liga Profesional 2023 | 21480 / 9326 / 11 / 68 | `data/ar/liga-profesional/2023` | 378/379 + 1 no-data, 565,222 events, 17,278 player rows, 554 MB, 34 min | no data: 1730736 (River Plate 1-0 Defensa y Justicia) |
| Argentina Liga Profesional 2022 | 20951 / 9081 / 11 / 68 | `data/ar/liga-profesional/2022` | 378/378, 565,604 events, 17,081 player rows, 553 MB, 34 min | clean |
| Argentina Liga Profesional 2021 | 19893 / 8679 / 11 / 68 | `data/ar/liga-profesional/2021` | 325/325, 498,829 events, 14,549 player rows, 486 MB, 29 min | clean |
| Argentina Liga Profesional 2019/20 | 17737 / 7905 / 11 / 68 | `data/ar/liga-profesional/2019-2020` | 276/276, 418,843 events, 9,936 player rows, 379 MB, 24 min | clean |
| Argentina Liga Profesional 2018/19 | 16537 / 7460 / 11 / 68 | `data/ar/liga-profesional/2018-2019` | 325/325, 488,382 events, 11,708 player rows, 442 MB, 29 min | clean |
| Argentina Liga Profesional 2017/18 | 15436 / 6995 / 11 / 68 | `data/ar/liga-profesional/2017-2018` | 378/378, 566,074 events, 13,608 player rows, 515 MB, 33 min | clean |
| Argentina Liga Profesional 2016/17 | 14066 / 6484 / 11 / 68 | `data/ar/liga-profesional/2016-2017` | 450/450, 653,609 events, 16,207 player rows, 598 MB, 40 min | Belgrano 0-1 Defensa y Justicia (1122127): 107 events, stream stops at minute 5 |
| Argentina Liga Profesional 2016 | 13288 / 6144 / 11 / 68 | `data/ar/liga-profesional/2016` | 240/240, 351,840 events, 8,640 player rows, 321 MB, 21 min | the 2016 transition tournament (30 teams, two zones), stage "Primera Division" |
| China Super League 2020 | 4 stages 18518–18964 / 8122 / 45 / 162 | `data/cn/super-league/2020` | 160/160, 227,024 events, 7,282 player rows, 224 MB, 15 min | COVID format: 2 groups + championship play-off + placement matches |
| China Super League 2019 | 17135 / 7667 / 45 / 162 | `data/cn/super-league/2019` | 240/240, 335,120 events, 8,635 player rows, 312 MB, 22 min | clean |
| China Super League 2018 | 15995 / 7242 / 45 / 162 | `data/cn/super-league/2018` | 240/240, 324,101 events, 8,631 player rows, 304 MB, 22 min | clean |
| China Super League 2017 | 14726 / 6685 / 45 / 162 | `data/cn/super-league/2017` | 240/240, 331,355 events, 8,639 player rows, 309 MB, 22 min | clean |
| China Super League 2016 | 13418 / 6213 / 45 / 162 | `data/cn/super-league/2016` | 240/240, 327,492 events, 8,637 player rows, 306 MB, 21 min | clean |
| Women's Super League 2025/26 | 24715 / 10859 / 252 / 739 | `data/gb-eng/women-s-super-league/2025-2026` | 132/132, 201,120 events, 5,159 player rows, 187 MB, 12 min | clean |
| Women's Super League 2024/25 | 23583 / 10423 / 252 / 739 | `data/gb-eng/women-s-super-league/2024-2025` | 132/132, 202,581 events, 5,166 player rows, 188 MB, 12 min | clean |
| Women's Super League 2023/24 | 22348 / 9772 / 252 / 739 | `data/gb-eng/women-s-super-league/2023-2024` | 132/132, 205,335 events, 5,102 player rows, 191 MB, 12 min | clean |
| Women's Super League 2022/23 | 22334 / 9767 / 252 / 739 | `data/gb-eng/women-s-super-league/2022-2023` | 132/132, 189,173 events, 4,940 player rows, 177 MB, 12 min | clean |
| Eliteserien 2017 | 14501 / 6609 / 165 / 41 | `data/no/eliteserien/2017` | 240/240, 346,654 events, 8,560 player rows, 319 MB, 22 min | clean |
| Eliteserien 2016 | 13179 / 6115 / 165 / 41 | `data/no/eliteserien/2016` | 240/240, 352,184 events, 8,555 player rows, 324 MB, 22 min | clean |
| Allsvenskan 2017 | 14410 / 6594 / 212 / 40 | `data/se/allsvenskan/2017` | 240/240, 374,592 events, 8,603 player rows, 342 MB, 22 min | clean |
| Allsvenskan 2016 | 13224 / 6127 / 212 / 40 | `data/se/allsvenskan/2016` | 238/238, 370,764 events, 8,536 player rows, 339 MB, 21 min | 240 fixture rows, 2 abandoned (status 5, not dumped): IFK Göteborg–Malmö, Jönköpings Södra–Östersund |
| Copa Libertadores 2024 | 9 stages 23024–23361 / 9923 / 265 / 105 | `data/csa/copa-libertadores/2024` | 109/124 + 15 no-data, 156,362 events, 4,979 player rows, 155 MB, 13 min | 8 groups + final stage (umbrella left out); no data: 15 — São Paulo 2-0 Cobresal (Grp. B) and every first leg from the round of 16 to the semi-finals, listed 0-0 (placeholders, as in the MLS play-offs); the final (1871166) is still listed as scheduled and its match centre is `null` |
| Nations League A/B promotion play-off 2024/25 | 24238 / 10654 / 247 / 768 | `data/cint/uefa-nations-league-a-qualification/2024-2025` | 8/8, 12,240 events, 365 player rows, 12 MB, 1 min | Mar 2025 |
| Nations League B/C promotion play-off 2024/25 | 24239 / 10655 / 247 / 769 | `data/cint/uefa-nations-league-b-qualification/2024-2025` | 8/8, 12,524 events, 366 player rows, 13 MB, 1 min | Mar 2025 |
| FIFA Women's World Cup 2023 | 9 stages 22278–22286 / 9745 / 247 / 738 | `data/cint/fifa-women-s-world-cup/2023` | 64/64, 104,015 events, 2,905 player rows, 100 MB, 8 min | clean |
| UEFA Women's EURO 2025 | 5 stages 24604–24608 / 10791 / 247 / 775 | `data/cint/uefa-women-s-euro/2025` | 31/31, 47,358 events, 1,413 player rows, 49 MB, 4 min | clean |
| EURO qualifying 2023 | 10 stages 21405–21414 / 10118 / 250 / 751 | `data/ceu/european-championship-qualification/2023` | 230/230, 352,308 events, 10,514 player rows, 355 MB, 25 min | EURO 2024 qualifying, 10 groups; Belgium 1-1 Sweden (1691295) stops at minute 47: abandoned at half-time after the Brussels shooting, result kept |
| EURO qualifying 2022/23 | 3 stages 22712–22715 / 10295 / 250 / 751 | `data/ceu/european-championship-qualification/2022-2023` | 9/9, 14,172 events, 414 player rows, 15 MB, 2 min | Nations League A–C play-off paths for EURO 2024 (Mar 2024) |
| EURO qualifying 2018/19 | 4 stages 16805–18101 / 10296 / 250 / 751 | `data/ceu/european-championship-qualification/2018-2019` | 12/12, 21,430 events, 540 player rows, 22 MB, 2 min | Nations League A–D play-off paths for EURO 2020 (Oct–Nov 2020) |
| World Cup qualifying UEFA 2025/26 | 13 stages 23968–24949 / 10555 / 247 / 721 | `data/cint/world-cup-qualification-uefa/2025-2026` | 204/204, 305,101 events, 9,332 player rows, 303 MB, 23 min | 12 groups + 2nd round (umbrella left out) |
| World Cup qualifying UEFA 2021/22 | 11 stages 19177–20312 / 8943 / 247 / 721 | `data/cint/world-cup-qualification-uefa/2021-2022` | 258/258, 406,817 events, 11,679 player rows, 403 MB, 28 min | 10 groups + 2nd round |
| Community Shield 2023/24 | 23318 / 10275 / 252 / 96 | `data/gb-eng/community-shield/2023-2024` | 1/1, 1,427 events, 40 player rows, 2 MB, <1 min | the Aug 2024 match |
| Community Shield 2022/23 | 22096 / 9631 / 252 / 96 | `data/gb-eng/community-shield/2022-2023` | 1/1, 256 events, 40 player rows, 1 MB, <1 min | the Aug 2023 match: Arsenal 1-1 Man City (1727102), a thin 256-event stream over the full match |
| Community Shield 2021/22 | 20923 / 9068 / 252 / 96 | `data/gb-eng/community-shield/2021-2022` | 1/1, 1,507 events, 40 player rows, 2 MB, <1 min | the Jul 2022 match |
| Premier League 2026/27 (in progress) | 25544 / 11141 / 252 / 2 | `data/gb-eng/premier-league/2026-2027` | 50/50 finished of 380 fixtures on 25 Sep 2026, 76,538 events, 2,000 player rows, 74 MB, 5 min | clean |
| Championship 2026/27 (in progress) | 25588 / 11184 / 252 / 7 | `data/gb-eng/championship/2026-2027` | 95/95 finished of 552 fixtures on 25 Sep 2026, 140,862 events, 3,798 player rows, 136 MB, 9 min | clean |
| League One 2026/27 (in progress) | 25589 / 11185 / 252 / 8 | `data/gb-eng/league-one/2026-2027` | 83/83 finished of 552 fixtures on 25 Sep 2026, 122,522 events, 2,987 player rows, 116 MB, 8 min | clean |
| League Two 2026/27 (in progress) | 25590 / 11186 / 252 / 9 | `data/gb-eng/league-two/2026-2027` | 84/84 finished of 552 fixtures on 25 Sep 2026, 122,315 events, 3,022 player rows, 116 MB, 8 min | clean |
| Women's Super League 2026/27 (in progress) | 25567 / 11163 / 252 / 739 | `data/gb-eng/women-s-super-league/2026-2027` | 21/21 finished of 182 fixtures on 25 Sep 2026, 32,743 events, 831 player rows, 32 MB, 2 min | 14 teams from 2026/27 (182 fixtures) |
| Bundesliga 2026/27 (in progress) | 25666 / 11217 / 81 / 3 | `data/de/bundesliga/2026-2027` | 36/36 finished of 306 fixtures on 25 Sep 2026, 57,133 events, 1,440 player rows, 55 MB, 4 min | clean |
| 2. Bundesliga 2026/27 (in progress) | 25667 / 11218 / 81 / 6 | `data/de/2-bundesliga/2026-2027` | 54/54 finished of 306 fixtures on 25 Sep 2026, 82,525 events, 2,159 player rows, 80 MB, 5 min | Karlsruher SC 2-1 Arminia Bielefeld (1995702, 8 Aug 2026) stops at minute 49 (743 events) |
| LaLiga 2026/27 (in progress) | 25662 / 11213 / 206 / 4 | `data/es/laliga/2026-2027` | 69/69 finished of 380 fixtures on 25 Sep 2026, 107,027 events, 3,147 player rows, 105 MB, 7 min | clean |
| Serie A 2026/27 (in progress) | 25518 / 11126 / 108 / 5 | `data/it/serie-a/2026-2027` | 50/50 finished of 380 fixtures on 25 Sep 2026, 76,833 events, 2,399 player rows, 77 MB, 5 min | clean |
| Ligue 1 2026/27 (in progress) | 25554 / 11150 / 74 / 22 | `data/fr/ligue-1/2026-2027` | 45/45 finished of 306 fixtures on 25 Sep 2026, 71,770 events, 1,800 player rows, 69 MB, 5 min | clean |
| Eredivisie 2026/27 (in progress) | 25537 / 11135 / 155 / 13 | `data/nl/eredivisie/2026-2027` | 63/63 finished of 306 fixtures on 25 Sep 2026, 96,319 events, 2,796 player rows, 94 MB, 6 min | clean |
| Jupiler Pro League 2026/27 (in progress) | 25564 / 11160 / 22 / 18 | `data/be/jupiler-pro-league/2026-2027` | 63/63 finished of 306 fixtures on 25 Sep 2026, 100,181 events, 2,518 player rows, 95 MB, 6 min | clean |
| Premiership 2026/27 (in progress) | 25545 / 11142 / 253 / 20 | `data/gb-sct/premiership/2026-2027` | 42/42 finished of 198 fixtures on 25 Sep 2026, 66,289 events, 1,680 player rows, 63 MB, 4 min | clean |
| Liga Portugal 2026/27 (in progress) | 25672 / 11222 / 177 / 21 | `data/pt/liga-portugal/2026-2027` | 62/62 finished of 306 fixtures on 25 Sep 2026, 92,100 events, 2,801 player rows, 91 MB, 6 min | clean |
| Premier League (RU) 2026/27 (in progress) | 25631 / 11195 / 182 / 77 | `data/ru/premier-league/2026-2027` | 72/72 finished of 240 fixtures on 25 Sep 2026, 105,965 events, 3,209 player rows, 103 MB, 7 min | clean |
| Super Lig 2026/27 (in progress) | 25681 / 11231 / 225 / 17 | `data/tr/super-lig/2026-2027` | 54/54 finished of 306 fixtures on 25 Sep 2026, 79,175 events, 2,243 player rows, 78 MB, 5 min | clean |
| Champions League 2026/27 (in progress) | 25800 / 11295 / 250 / 12 | `data/ceu/champions-league/2026-2027` | 18/18 finished of 144 fixtures on 25 Sep 2026, 28,481 events, 798 player rows, 30 MB, 2 min | clean |
| Europa League 2026/27 (in progress) | 25801 / 11294 / 250 / 30 | `data/ceu/europa-league/2026-2027` | 18/18 finished of 144 fixtures on 25 Sep 2026, 28,303 events, 795 player rows, 29 MB, 2 min | clean |
| UEFA Nations League A 2026/27 (in progress) | 4 stages 25163–25166 / 11033 / 247 / 683 | `data/cint/uefa-nations-league-a/2026-2027` | 4/4 finished of 48 fixtures on 25 Sep 2026, 6,217 events, 183 player rows, 6 MB, 2 min | clean |
| UEFA Nations League B 2026/27 (in progress) | 4 stages 25167–25170 / 11034 / 247 / 684 | `data/cint/uefa-nations-league-b/2026-2027` | 2/2 finished of 48 fixtures on 25 Sep 2026, 3,038 events, 92 player rows, 3 MB, 3 min | 6 backoffs |
| UEFA Nations League C 2026/27 (in progress) | 4 stages 25171–25174 / 11035 / 247 / 685 | `data/cint/uefa-nations-league-c/2026-2027` | 0/0 finished of 48 fixtures on 25 Sep 2026, 0 events, 0 player rows, 0 MB, 1 min | no group had played yet: folders hold fixtures and tables only |
| UEFA Nations League D 2026/27 (in progress) | 25175 + 25176 / 11036 / 247 / 686 | `data/cint/uefa-nations-league-d/2026-2027` | 2/2 finished of 12 fixtures on 25 Sep 2026, 3,088 events, 92 player rows, 4 MB, 1 min | clean |
| Brasileirão 2026 (in progress) | 25039 / 10980 / 31 / 95 | `data/br/brasileirao/2026` | 277/277 finished of 380 fixtures on 25 Sep 2026, 405,937 events, 12,691 player rows, 396 MB, 25 min | Red Bull Bragantino 3-1 Internacional (1955886, 31 May 2026): 704 events with minutes up to 5258 |
| Major League Soccer 2026 (in progress) | 24960 / 10957 / 233 / 85 | `data/us/major-league-soccer/2026` | 388/388 finished of 510 fixtures on 25 Sep 2026, 598,402 events, 15,452 player rows, 566 MB, 35 min | 2 backoffs |

Lessons: one token from `/statistics` lasted each whole run (no refresh ever
needed; on the home server three consecutive runs each minted their own and
none was refreshed). The only failure mode seen is **the origin answering 502 in bursts**
(~2–4% of requests on a Saturday evening; `/tournaments/24533/data/?d=202510`
did it on three separate occasions, so some month feeds are just slow) — not
Cloudflare, not a block; the client now backs off 5/10/15 s on any 5xx and
keeps the token. Zero matches were lost after that change. The nl-be-sct batch
(52 runs, 9.9 h) had 9 backoffs and one skipped match, which turned out to be
the 404-page no-data kind (now handled). The eng2-por-tur batch (43 runs,
19.2 h, 12,852 matches) had 18 backoffs and nothing else. The bra-mls-rus batch
(51 runs, 17.5 h) exposed one silent failure: the fixtures page for MLS 2020
Grp. E was served without its calendar once, `stage_fixtures` fell back to the
current-season window, found nothing, and `dump_stage` wrote an empty season
into `data/none/none/none` that `check_dump.py` passed. Both now fail loudly
(no calendar / no fixtures → `WhoScoredError` before anything is written;
`check_dump.py` → BAD on zero fixtures); the re-run was fine.
**`run_batch.sh` logged `exit=0` for every run until 24 Sep 2026**: the done
line was `echo "=== $(date -Is) done $label exit=$?"`, and the `$(date -Is)`
substitution runs first and resets `$?`. So every batch log before
`eng34-euro-intl-resume` reports 0 even for a crashed run, and the verifier's
`check_dump` lines were the only real signal. Fixed by capturing `rc=$?`
straight after the `python3` call (tested with a stand-in `python3` that exits
3). The fix was swapped in by rename while the eng34 batch was running, so that
batch kept executing its already-open old copy (its log says `exit=0`
throughout); the re-run list used the fixed runner.
The eng34-euro-intl batch (393 runs, 21.9 h, 23–24 Sep) met the 502 bursts
three times: 23:30–00:10 (League One 2022/23: 188 backoffs, 8 matches lost),
from 08:35 (Champions League 2025/26) and about 10:00–10:45 (Champions League
2020/21, where two stages crashed because a fixtures month kept answering
502); between bursts whole hours passed without one backoff. It also met a new
transient: Europa League 2017/18 Grp. A and B got an **empty fixtures list with
HTTP 200** (no 502), so the no-fixtures guard stopped them before anything was
written, while Grp. C 80 s later was fine. All ten incomplete stages were re-run
afterwards and came back clean with zero backoffs. The next batch
(arg-chn-wsl-nordic-intl, 93 runs, 9.8 h overnight 24–25 Sep) had no backoff at
all, so the bursts come and go rather than being a steady rate.
**Season-table failures were invisible until 25 Sep 2026.** `dump-stage` records a
failed team/player season-table request only in `summary.json` `errors`, and
`check_dump.py` did not look at those files, so Champions League 2023/24 Grp. D
passed every check without `teams_xg-teamstats_summary.json` (a 30 s timeout).
`check_dump.py` now requires all eight season tables; that folder was the only
one affected and was repaired by re-running its stage
(`batches/fix-ucl-2023-grp-d.txt`, the first batch run through `start_batch.sh`
and `wrapup_batch.py`).

## Running on the home server

Everything below was worked out on the Mac and then confirmed on the home
server (20 Sep 2026, see "Runs so far"). Note the shell there is zsh: unquoted
`$var` does **not** word-split, so `for r t in 81 3 74 22` style loops or a
`while read` (as in `run_batch_2025.sh`) are the safe way to iterate id tuples.

**Install.** Copy `whoscored.py`, `jsliteral.py`, `check_dump.py` (and
`test_offline.py` + the HAR if you want the offline tests). Python 3.9+
(developed on 3.13), then `pip install curl_cffi` (Linux x86_64/aarch64 wheels
exist; it is what makes Cloudflare happy). Smoke test:
`python3 whoscored.py --no-cache match 1983575 | head -c 300`.

**IP.** A residential home connection behaves like the Mac did (no challenge
at all). If the server sits behind a VPS/datacenter IP, Cloudflare may score it
worse — watch the first run; the fallback is proxies or browser cookies (see
Status). A VPN (Mullvad) gets a flat 403 on every page — see "VPN = 403" under
Status. Do **not** run several dumps in parallel from one IP: keep one process
and the built-in 1–2.5 s spacing.

**Disk budget** (uncompressed JSON, per 380-match season):

| what | size |
|---|---|
| `matches/*_matchcentre.json` | ~1.2 MB each → ~465 MB |
| `matches/*_players.json` | ~110 KB each ×2 per match → ~85 MB |
| fixtures + season tables | ~3 MB |
| **total** | **~550 MB**; 5 big leagues × 1 season ≈ 2.8 GB; × 10 seasons ≈ 28 GB |

The JSON gzips ~12× (1.37 MB → 0.11 MB per match centre), so a season is
~45 MB compressed. Nothing in the pipeline reads the dumps back yet, so
`gzip -r data/<season>/matches` after a run is safe, or add a `--gzip` flag to
`dump_stage` (write `.json.gz`, check for either name when skipping) — the
obvious next tweak if space matters.

**Finding the ids for a season.**
```
python3 whoscored.py --no-cache regions | less                    # regionId, tournamentId, url per competition
python3 whoscored.py --no-cache tournament 206 4                  # seasons[] → seasonId
python3 whoscored.py --no-cache tournament 206 4 --season 10803   # stageId, isOptaStage, calendar min/max
```
Only `isOptaStage: true` competitions have match centres / player stats. Some
tournaments have several stages per season (cups, Apertura/Clausura): each
stage is its own `dump-stage` run and lands in its own `<season>/<stage>/`
folder.

**Unattended run.** One season ≈ 1,150 requests ≈ 40–55 min. Resumable: it
skips any match file already on disk, so a killed run is just re-run.
```
cd whoscored-python
nohup python3 whoscored.py -v --no-cache dump-stage 24622 --region 206 --tournament 4 --season 10803 --dir data \
      > laliga-2025.log 2>&1 &
```
or a sequential batch (tmux/screen or systemd-run; never parallel):
```
while read stage region tourn season; do
  python3 whoscored.py -v --no-cache dump-stage $stage --region $region --tournament $tourn --season $season --dir data
done <<'LIST'
24533 252 2 10743
24622 206 4 10803
LIST
```
Progress: `ls data/<season>/matches | grep -c _matchcentre` (target = finished
fixtures); `grep -c "backing off" *.log` is normal noise; `grep ^ERROR *.log`
lists skipped matches (re-run the same command to fill them). The run's own
`summary.json` has `errors: []` when it was clean. `-v` logs every request to
stderr (~1 line per request); drop it for quieter logs — warnings and errors
still print.

**Long batches: run them as systemd user units** — `./start_batch.sh batches/<list>.txt`
does all of the following. A batch started with nohup
from a Claude Code session can die when that session restarts (seen in the
FotMob project on this server); a transient user unit survives that and logout
(`Linger=yes`). A unit's default `PATH` resolves `python3` to Debian's
`/usr/bin/python3`, which has no `curl_cffi`, so pin the pyenv interpreter:
```
P=/home/benjamin/.pyenv/versions/3.14.5/bin:/usr/local/bin:/usr/bin:/bin
systemd-run --user --unit=whoscored-<list> --collect -p WorkingDirectory=$PWD -E PATH=$P \
  -p StandardOutput=append:$PWD/batches/<list>.log -p StandardError=append:$PWD/batches/<list>.log \
  /bin/bash ./run_batch.sh batches/<list>.txt
BP=$(systemctl --user show -p MainPID --value whoscored-<list>)
systemd-run --user --unit=whoscored-<list>-verify --collect -p WorkingDirectory=$PWD -E PATH=$P \
  -p StandardOutput=append:$PWD/batches/<list>-verify.log -p StandardError=append:$PWD/batches/<list>-verify.log \
  /bin/bash ./verify_batch.sh batches/<list>.log $BP
```
Every run log's first line should read `DEBUG transport: curl_cffi`. With
`--collect` a unit disappears when it ends, so `systemctl --user is-active`
answering `inactive` means finished *or* dead; the batch log's last line tells
which. The verifier normally exits by itself after the last check ("batch
process gone"); if it is still active a minute after the batch, stop it with
`systemctl --user stop whoscored-<list>-verify`. Inside a run, progress is only
visible as file counts: a run log holds the transport line, warnings/errors and
the closing summary. The verifier is the signal to watch: `BAD` means files are
missing, and `BAD  no season dir found for stage N (label)` means the run
crashed before writing anything (its run log ends in a traceback).

**Verify** when done: `python3 check_dump.py data` — one line per season,
exit 1 if anything is missing/corrupt (delete corrupt files, re-run
dump-stage). Move the nohup log into the season folder to keep runs together
(the Mac runs kept `run.log` / `run1.log` there).

**Labels must be unique.** Run logs are named `run-<label>.log`, and
`list_stages.py` cuts a label's stage suffix to 30 characters, so long stage
names collide (all twelve "World Cup Qualification UEFA 1st Round Grp. X"
stages got one label). Check a list with
`awk '!/^#/ && NF {print $5}' LIST | sort | uniq -d` (must print nothing).

**Wrap-up after a batch** — `python3 wrapup_batch.py batches/<list>.txt [--execute]`
does steps 1–2 and prints the rows for step 4. (1) Every label with a `BAD` line in the verify log
needs a re-run: copy its list lines into `batches/<list>-rerun.txt` with
`-rerun` appended to each label and run that list the same way (`dump-stage`
skips what is on disk, so it fetches only the gaps, or the whole stage if the
first pass crashed). Never start it while another batch is running. (2) Move
each `run-<label>.log` into the folder whose `meta.json` has that stageId, as
`run.log` for the first pass and `run2.log` for the re-run. (3)
`python3 check_dump.py data` must be all OK. (4) Add the rows to "Runs so far",
update the totals and the candidates table, commit and push.

**Current seasons** (rebuild the list with `build_current_list.py` when knockout
rounds or next seasons appear). `batches/current-2026.txt` lists the seasons in progress
(2026/27, and calendar 2026 for Brazil and MLS) of every corpus competition
that is Opta this season. `dump-stage` only takes finished matches and skips
files on disk, so a top-up is re-running that list as a batch (recipe above):
each stage costs its fixture months and season tables (~10–15 requests) plus
the newly finished matches, and `fixtures.json` and the season tables are
replaced by fresh snapshots. `check_dump.py` compares against the saved
`fixtures.json`, so it stays OK between top-ups. Move the new run logs to the
next free `runN.log`. A match on disk is never re-fetched: matches fetched ~15 h
after full time were complete (Nations League 24 Sep, ~1,550 events each), but
one fetched minutes after the final whistle is untested, so delete its files if
in doubt. Drop a season from the list when it ends; knockout stages (Champions
League / Europa League final stage, MLS play-offs) and next seasons (2027/28,
Brazil and MLS 2027) appear only later and need `list_stages.py` again.

## Open questions / next steps
1. ~~Live smoke test from the Mac~~ done (19 Sep 2026).
2. ~~Token scope/lifetime~~ settled enough: see "Token rule" (≥ 50 min, self-heals).
3. Label the remaining positional columns (`form_tables`, `INCIDENT_ROW`,
   `stagestatfeed` 11/16/18/31) — easiest by opening the page in a browser and
   comparing to the rendered table.
4. Half-time team stats: `matchcentre2` `home.stats.*` are per-minute dicts, so
   first/second-half totals can be derived by summing minutes ≤ 45 / > 45
   (`periodMinuteLimits`, `expandedMinutes`); the shot/pass event stream gives
   the same by `period.value`. This is the route to period-level data that
   FootyStats/AiScore don't give cleanly.
5. ~~Historical depth~~: Premier League 2015/16–2024/25 dumped in full; every
   season has complete match centres (median ~1,550–1,610 events/match, x/y and
   endX/endY present) and player stats. The dropdown goes back 28 seasons, so
   2014/15 and earlier are the next test (check one match by hand first — the
   event stream may thin out at some point). Bundesliga, LaLiga, Ligue 1 and
   Serie A 2015/16–2024/25 are done too (21 Sep 2026) — same completeness.
   Eredivisie 2015/16–2025/26 and Belgium/Scotland 2020/21–2025/26 (their
   whole Opta era) followed the same day, then Championship, Liga Portugal,
   Süper Lig and 2. Bundesliga on 22 Sep, Brazil, MLS and Russia on 23 Sep,
   and League One/Two, the Champions League, the Europa League and the
   international tournaments on 23–24 Sep.
6. `--gzip` output option for dump-stage (12× smaller, see "Running on the home
   server"); and eventually a reader that flattens `matches/*_matchcentre.json`
   into one events table (match, team, player, type, outcome, x, y, endX, endY,
   qualifiers, satisfiedEventsTypes) — the user's actual target.
7. **Next batch candidates** (scouted 21 Sep 2026: every one of the 358
   senior tournaments in `regions()` probed for `isOptaStage` on its current and
   previous season, then every season 2015–2025 of the 31 that have it; raw
   result in `batches/opta-coverage-2026-09-21.jsonl`, per-stage ids included).
   Only these have Opta event data on the site — everything else (Argentina,
   Mexico, Saudi, Japan, Greece, Switzerland, Austria, the Nordics, Serie B,
   Segunda, Ligue 2, all domestic cups bar the League Cup, Conference League,
   Libertadores) is scores-and-incidents only.

   | competition | ids `r / t` | Opta seasons | ≈ matches | notes |
   |---|---|---|---|---|
   | ~~England Championship~~ | 252 / 7 | 2015/16– (all 11) | 6,200 | **done 22 Sep 2026** |
   | ~~Portugal Liga Portugal~~ | 177 / 21 | 2016/17– (10) | 3,060 | **done 22 Sep 2026**; 2015/16 empty |
   | ~~Turkey Süper Lig~~ | 225 / 17 | 2015/16– (11) | 3,600 | **done 22 Sep 2026** |
   | ~~Germany 2. Bundesliga~~ | 81 / 6 | 2015/16– (11) | 3,370 | **done 22 Sep 2026** |
   | ~~Brazil Brasileirão~~ | 31 / 95 | 2015– (11, calendar years) | 4,180 | **done 23 Sep 2026** |
   | ~~Russia Premier League~~ | 182 / 77 | 2015/16– (11) | 2,640 | **done 23 Sep 2026** |
   | ~~USA MLS~~ | 233 / 85 | 2015– (11) | ~5,000 | **done 23 Sep 2026**; 2 stages/season (regular + playoffs), 2020 has 9 (MLS is Back) |
   | ~~England League One / League Two~~ | 252 / 8, 252 / 9 | 2019/20– (7 each) | 3,900 each | **done 24 Sep 2026** |
   | ~~Champions League~~ | 250 / 12 | 2015/16– (11) | 1,500 | **done 24 Sep 2026**; 9 stages/season to 2023/24 (each group is a stage), 2 since |
   | ~~Europa League~~ | 250 / 30 | 2015/16– (11) | 2,000 | **done 24 Sep 2026**; 13 stages/season to 2020/21, 9 to 2023/24, 2 since |
   | ~~Euros / World Cup~~ | 247 / 124, 247 / 36 | 2016, 2020, 2024 / 2018, 2022 | 150 / 130 | **done 24 Sep 2026**; groups are stages |
   | ~~UEFA Nations League A–D~~ | 247 / 683–686 | 2018/19– (4 editions) | ~640 | **done 24 Sep 2026** |
   | ~~AFCON, Copa América, Club World Cup~~ | 247 / 104, 94, 67 | 2015–2025 (5), 2015/2019/2024, 2025 only | small | **done 24 Sep 2026**; Copa 2016 & 2021 and CWC before 2025 empty |
   | England League Cup, UEFA Super Cup | 252 / 29, 250 / 62 | 2021/22– (5), 2021–2024 | 450, 4 | marginal |

   Sizes: ≈ 1.45 MB and 5.4 s per match (34 min per 380). Build each list with
   `list_stages.py`, and for the multi-stage competitions expect one
   sub-folder per group stage.

   **Coverage beyond that scan (24 Sep 2026).** The 21 Sep scan only checked
   each tournament's current and previous season and skipped women's
   competitions. A sample of `/livescores/data` on three days a month from Jan
   2015 to Sep 2026 (423 requests; every tournament block carries `isOpta`)
   saw 370 tournaments, 41 of them flagged Opta on some day; raw result
   `batches/opta-livescores-sample-2026-09-24.jsonl.gz`, tournament catalogue
   `batches/regions-2026-09-24.json`. `list_stages.py` then checked 14
   competitions the sample could miss (Thursday fixtures, short tournaments),
   and one finished match of every new find was fetched: all had full event
   streams (1,358–1,950 events, every one with x/y).

   | competition | ids `r / t` | Opta seasons | ≈ matches | status |
   |---|---|---|---|---|
   | ~~World Cup 2026~~ | 247 / 36 | 2026 | 104 | **done 24 Sep 2026** |
   | ~~Argentina Liga Profesional~~ | 11 / 68 | 2016, 2016/17–2019/20, 2021–2023 | 2,750 | **done 25 Sep 2026** |
   | ~~China Super League~~ | 45 / 162 | 2016–2020 (2020: 2 groups + 2 play-off stages) | 1,100 | **done 25 Sep 2026** |
   | ~~England Women's Super League~~ | 252 / 739 | 2022/23– | 530 + current | **done 25 Sep 2026** (WSL to 2025/26) |
   | ~~Norway Eliteserien, Sweden Allsvenskan~~ | 165 / 41, 212 / 40 | 2016, 2017 | 480 each | **done 25 Sep 2026** |
   | ~~Copa Libertadores~~ | 265 / 105 | 2024 only | 125 | **done 25 Sep 2026** |
   | ~~EURO qualifying~~ | 250 / 751 | 2023 groups + Nations League EURO play-off paths of 2020 and 2024 | 250 | **done 25 Sep 2026** |
   | ~~World Cup qualifying UEFA~~ | 247 / 721 | 2021/22, 2025/26 | 460 | **done 25 Sep 2026** |
   | ~~Women's World Cup, Women's EURO~~ | 247 / 738, 247 / 775 | 2023; 2025 | 64; 31 | **done 25 Sep 2026** |
   | ~~Nations League A/B promotion play-offs~~ | 247 / 768, 769 | Mar 2025 | 16 | **done 25 Sep 2026** |
   | ~~Community Shield~~ | 252 / 96 | the 2022, 2023 and 2024 matches | 3 | **done 25 Sep 2026** |
   | Seasons before 2015/16 | — | big five from 2009/10; Championship, Eredivisie from 2013/14; MLS from 2013; RPL, Süper Lig, UCL 2014/15 at least | ≈ 14,000 | not queued (owner: 2015 on first); 2008/09 and earlier have no events |

   No Opta stage in any season 2015–2026: Conference League, Copa
   Sudamericana, Women's Champions League, Gold Cup, Asian Cup, Olympics,
   Recopa, and none of the leagues listed above as scores-only was flagged on
   any sampled day. Seasons still being played (2026/27, calendar 2026) are not
   in the corpus. First seasons before 2015/16 come from nine sampled March
   Saturdays; confirm per league with `list_stages.py` before a batch.
