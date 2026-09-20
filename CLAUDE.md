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
* **Corpus so far:** the five big leagues 2025/26 — Premier League and LaLiga
  (Mac, 19 Sep 2026), Bundesliga, Ligue 1 and Serie A (home server, 20 Sep
  2026) — plus **Premier League 2015/16–2024/25** (home server, 20 Sep 2026,
  ten seasons back to back in 5 h 40 min). 15 seasons, 5,548 matches, ~8.66 M
  events, 7.7 GB, all `check_dump.py` clean (4 matches have no data on the
  site, see "Matches with no data at all").
* **Home server verified 20 Sep 2026** (Debian, Python 3.14.5, `curl_cffi`
  0.16.3, residential IP): no Cloudflare challenge, three seasons back to back
  in 90 min with 2 × 502 in total. `run_batch.sh batches/<list>.txt` is the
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

`status` in livescores/tournaments JSON: `1` scheduled, `3` in play, `6` finished
(others unseen — postponed/abandoned likely 4/5/7). `status` in positional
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
(Apertura/Clausura, group vs knockout). Inside: `meta.json` (the stage's
`_tournament` block: ids, names, `isOpta`), `fixtures.json`, `teams_*.json`,
`players_summary_*.json`, `summary.json` (counts, `no_data` matches — see
below — and `errors`), `matches/{matchId}_matchcentre.json` and
`matches/{matchId}_{teamId}_players.json`. Rate limit is
1–2.5 s between requests; a 380-match season ≈ 3 × 380 feeds ≈ 40 min.
Non-Opta stages (`isOpta: false`, e.g. USL, French National) have scores and
incidents but no match centre / player stats.

**Matches with no data at all.** A few finished matches in Opta stages have no
match centre and no player stats on WhoScored: `matchcentre2` and both team
player-stat feeds answer a bare `null` (HTTP 200), and the `/live` and `/show`
pages embed `matchCentreData: null` — persistently, not a transient 502. Seen
3× in PL 2021/22 (1549586 Tottenham–Chelsea, 1549627 Southampton–Burnley,
1549733 Crystal Palace–Norwich), 0× in the six other seasons dumped so far.
Nothing in the fixture row predicts it (`matchIsOpta` is `false` on **every**
match in every season, so ignore that flag). `dump_stage` writes nothing for
such a match and lists it in `summary.json` `no_data`; `check_dump.py` reads
that list and treats those as expected gaps. A resumed run re-requests them
(one feed call each) and re-records them. Before this guard the dump wrote the
literal `null` to disk and `check_dump.py` crashed on it, so any 4-byte file
under `matches/` is a leftover from that and should be deleted.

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

Lessons: one token from `/statistics` lasted each whole run (no refresh ever
needed; on the home server three consecutive runs each minted their own and
none was refreshed). The only failure mode seen is **the origin answering 502 in bursts**
(~2–4% of requests on a Saturday evening; `/tournaments/24533/data/?d=202510`
did it on three separate occasions, so some month feeds are just slow) — not
Cloudflare, not a block; the client now backs off 5/10/15 s on any 5xx and
keeps the token. Zero matches were lost after that change.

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
Status). Do **not** run several dumps in parallel from one IP: keep one process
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

**Verify** when done: `python3 check_dump.py data` — one line per season,
exit 1 if anything is missing/corrupt (delete corrupt files, re-run
dump-stage). Move the nohup log into the season folder to keep runs together
(the Mac runs kept `run.log` / `run1.log` there).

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
   event stream may thin out at some point). Other leagues' back catalogues
   are untested but presumably the same.
6. `--gzip` output option for dump-stage (12× smaller, see "Running on the home
   server"); and eventually a reader that flattens `matches/*_matchcentre.json`
   into one events table (match, team, player, type, outcome, x, y, endX, endY,
   qualifiers, satisfiedEventsTypes) — the user's actual target.

## In-flight run (20 Sep 2026) — read this first if resuming

A 40-season batch (Bundesliga, LaLiga, Ligue 1, Serie A, 2015/16–2024/25)
is running detached on the home server; it needs nothing from anyone until
it finishes (~08:00 on 21 Sep at 34 min/season).

* **Batch process:** `run_batch.sh batches/big4-2015-2024.txt`, pid 1926492,
  started with nohup. Check it with `kill -0 1926492 && echo alive` or
  `pgrep -f run_batch.sh`. It runs `dump-stage` once per line of the list,
  in order; each season is a fresh `python3` child.
* **Verifier:** pid 1927060 (`verify_loop.sh`, in the session scratchpad),
  tails the batch log and runs `check_dump.py` on each season as it finishes.
  If it is gone, just run `python3 check_dump.py data` at the end instead.
* **Logs (all in the project dir):**
  * `batches/big4-2015-2024.log` — one `start`/`done <label>` line per season
    (`done seriea-2015` = the whole batch is finished)
  * `batches/big4-verify.log` — `OK`/`BAD` line per finished season; act only
    on `BAD` (delete the corrupt files it names, re-run that season's
    `dump-stage` command from the list, it resumes)
  * `run-<league>-<year>.log` — per-season stderr (`WARNING` backoffs are
    normal; `ERROR` = skipped match, re-run fills it). Moved into each
    season folder as `run.log` at wrap-up.
* **Known and expected:** `no match data … skipping` warnings (WhoScored has
  no data; recorded under `no_data` in that season's `summary.json`);
  Bundesliga 2024/25 match 1834391 has only 22 events (truncated on the
  site, player stats complete); Ligue 1 2019/20 has fewer than 380 matches
  (season abandoned March 2020).
* **Wrap-up when `done seriea-2015` appears:** move each `run-*.log` into
  its season folder as `run.log`; `python3 check_dump.py data` must report
  every season OK; add the 40 rows to "Runs so far"; commit and push
  (`whoscored.py` has an uncommitted `stage_dir` fix for the "1. Bundesliga"
  stage name — include it).
* Re-arm a watch with `tail -F batches/big4-verify.log` filtered to
  `BAD|ERROR`; do **not** start any other dump in parallel.
