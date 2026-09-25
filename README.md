# WhoScored corpus

A local archive of WhoScored.com match data built on Opta event streams: every
fixture, the full event stream (every pass, shot, tackle… with pitch
coordinates), lineups, formations and per-player match statistics for 41
competitions, plus each stage's season tables. It is collected by the client in
this repository (`whoscored.py`) from WhoScored's undocumented web feeds and is
meant as a data source for the football-dashboard project.

This README describes the data and how to keep it up to date. `CLAUDE.md` is
the detailed working log (every batch run, its timings and anomalies, the
endpoint catalogue and the token rules the client relies on).

## At a glance (25 Sep 2026)

| | |
|---|---|
| Location on the server | `/home/benjamin/SSD-Projects/whoscored-python/data/` (also `~/Developer/whoscored-python/data/`, a symlink to the same project) |
| Size | 107 GB of JSON on the root disk (`/dev/sda3`), not in git (`/data` is ignored) |
| Competitions | 41 WhoScored tournaments: 22 leagues, European club competitions, internationals, women's competitions |
| Stage folders | 745 (a stage is one league season, one group, one knockout phase…) |
| Matches | 74,569 finished fixtures; 74,426 with a match centre and player stats; 143 with no data on WhoScored |
| Events | about 113 million |
| Seasons | 2015 (calendar-year leagues) and 2015/16 onwards, up to the seasons being played now, which are partial (see "Maintaining the corpus") |
| Upstream | Opta (Stats Perform) event data as published by WhoScored; private use only |

## Folder layout

```
data/<region code>/<tournament>/<season>/                  one folder per season …
data/<region code>/<tournament>/<season>/<stage>/          … or per stage when the season has several
```

Every name is a lowercase slug with accents stripped: `data/gb-eng/premier-league/2025-2026`,
`data/br/brasileirao/2024`, `data/ceu/champions-league/2019-2020/champions-league-grp-a`.
A season with a single league stage keeps its files at the season level, even
when WhoScored names that stage differently ("Primera Division" for LaLiga
2015/16, "Superliga" in Argentina, "WSL", "Tippeligaen"; the table is
`MAIN_STAGE_ALIASES` in `whoscored.py`). Seasons with several stages get one
subfolder per stage: Champions League / Europa League groups and the knockout
"final stage", international tournament groups, league play-offs and split
rounds (Belgium, Scotland), MLS play-offs.

Region codes in use: `ar` Argentina, `be` Belgium, `br` Brazil, `ceu` Europe
(UEFA club competitions, EURO qualifying), `cint` international (World Cup,
EURO, Nations League, AFCON, Copa América, Club World Cup, women's tournaments),
`cn` China, `csa` South America (Libertadores), `de`, `es`, `fr`, `gb-eng`,
`gb-sct`, `it`, `nl`, `no`, `pt`, `ru`, `se`, `tr`, `us`.

The authoritative ids of a folder are in its `meta.json`; never derive them
from the path.

## Files in a stage folder

| File | Content | Source feed |
|---|---|---|
| `meta.json` | The stage: `regionId`, `regionCode`, `regionName`, `tournamentId`, `tournamentName`, `seasonId`, `seasonName`, `stageId`, `stageName`, `isOpta`, `sex` (1 men, 2 women) | tournament block of the fixtures feed |
| `fixtures.json` | Every fixture of the stage, finished or not (list) | `/tournaments/{stageId}/data/?d=YYYYMM`, month by month |
| `summary.json` | What the last dump did: `stageId`, `dir`, `matches` (fixture rows), `events` and `player_stats` (match files written), `no_data` (match ids WhoScored has no data for), `errors` | written by `dump-stage` |
| `teams_summaryteam_{all,offensive,defensive}.json`, `teams_xg-teamstats_summary.json` | Season team tables: `{teamTableStats: [...], paging, statColumns}` | `/statisticsfeed/1/getteamstatistics` |
| `players_summary_{all,offensive,defensive,passing}.json` | Season player tables, every page joined (list of rows) | `/statisticsfeed/1/getplayerstatistics` |
| `matches/<matchId>_matchcentre.json` | The match centre: full event stream, lineups, formations, per-minute team and player stats | `/matchesfeed/{matchId}/matchcentre2` |
| `matches/<matchId>_<teamId>_players.json` | One team's player statistics for the match: `{playerTableStats: [...], statColumns}`, 191 columns per player | `/statisticsfeed/1/getmatchcentreplayerstatistics` |
| `run.log`, `run2.log`, … | The download logs of the runs that wrote the folder (first pass, re-run, top-ups) | `run_batch.sh` |

There is one match-centre file and two player files per finished match, except
for the no-data matches listed in `summary.json`. Season tables are a snapshot
from the last run.

### `fixtures.json`

One object per fixture, as WhoScored's livescores feed serves it, plus a
`_tournament` copy of `meta.json`:

- `id` is the match id used in the `matches/` file names; `stageId`,
  `homeTeamId`/`homeTeamName`, `awayTeamId`/`awayTeamName`, `homeScore`,
  `awayScore`, `homeExtratimeScore`, `homePenaltyScore` (and the away versions),
  `home/awayYellowCards`, `home/awayRedCards`, `winnerField`, `elapsed`.
- Times: `startTimeUtc` (UTC, `Z`), `startTime` (UK local time), `startedAtUtc`,
  `firstHalfEndedAtUtc`, `secondHalfStartedAtUtc`.
- `status`: `6` finished (the only fixtures downloaded), `1` scheduled, `2`
  postponed, `3` in play, `5` abandoned (score at abandonment kept), `0` and `7`
  cancelled.
- `incidents`: goals and cards, `(type, subType)` `(1,1)` goal, `(1,2)` penalty
  goal, `(1,3)` own goal, `(2,2)` red card, `(2,3)` yellow card; `field` 0 home,
  1 away; `minute`, `period`, `playerId`/`playerName`, and for goals the
  assisting `participatingPlayerId`.
- `matchIsOpta` is `false` on every fixture; ignore it (the stage's `isOpta` is
  the meaningful flag).

### Match centre (`*_matchcentre.json`)

Top level: `score`, `htScore`, `ftScore`, `etScore`, `pkScore` (strings like
`"4 : 2"`), `statusCode`, `elapsed`, `startTime` (UK local), `venueName`,
`attendance`, `weatherCode`, `timeStamp` (when WhoScored last built the file),
`playerIdNameDictionary` (playerId → name for everyone involved),
`periodMinuteLimits`, `expandedMinutes` (period → minute → expanded minute),
`maxMinute`, `expandedMaxMinute`, `home`, `away`, `events`.

`home` / `away`: `teamId`, `name`, `managerName`, `averageAge`, `countryName`,
`scores`, `players` (every squad member: `playerId`, `name`, `shirtNo`,
`position`, `isFirstEleven`, `isManOfTheMatch`, `age`, `height`, `weight`, and
`stats` whose values are per-minute dicts, e.g. `ratings: {"0": 6.0, "1": 6.0,
…}`), `formations` (each with `formationId` → name in
`reference/formations.json`, `playerIds`, `formationSlots`,
`formationPositions`, `captainPlayerId`, `startMinuteExpanded`,
`endMinuteExpanded`), `stats` (team stats, again per-minute dicts: `possession`,
`shotsTotal`, `passesAccurate`, `cornersTotal`, `ratings`, …), `shotZones`,
`incidentEvents` (the goal/card/substitution events, same shape as `events`).

`events` (about 1,450–1,600 per match): one object per Opta event.

| Field | Meaning |
|---|---|
| `id` | WhoScored event id; a whole number stored as a float (`2835141023.0`); unique within a match |
| `eventId`, `teamId` | Opta's per-team event sequence; `(teamId, eventId)` is unique within a match |
| `minute`, `second`, `expandedMinute` | Clock; use `expandedMinute` for timelines (it keeps counting through stoppage time) |
| `period` | `{value, displayName}`: 1 FirstHalf, 2 SecondHalf, 3 and 4 the extra-time halves, 5 PenaltyShootout, 16 PreMatch, 14 PostGame |
| `type` | `{value, displayName}`: Pass, BallRecovery, Aerial, Clearance, TakeOn, Tackle, Foul, SavedShot, MissedShots, Goal, Card, SubstitutionOn, … |
| `outcomeType` | `{value, displayName}`: Successful / Unsuccessful |
| `playerId`, `relatedEventId`, `relatedPlayerId` | Actor and linked event/player where relevant |
| `x`, `y`, `endX`, `endY` | Pitch position 0–100 (below); `endX/endY` on passes, carries and the like |
| `qualifiers` | `[{type: {value, displayName}, value}]`: Length, Angle, Zone, PassEndX/Y, KeyPass, Cross, Head, BigChance, … |
| `satisfiedEventsTypes` | WhoScored's derived tags as ids; names in `reference/satisfied-event-types.json` (219, e.g. 0 `shotSixYardBox`) |
| `isTouch`, `isShot`, `isGoal`, `cardType` | Convenience flags |
| `goalMouthY`, `goalMouthZ`, `blockedX`, `blockedY` | Shot end position in the goal mouth, and where a shot was blocked |

Coordinates, verified on the corpus: the pitch is 0–100 on both axes and **both
teams attack towards x = 100** (an own goal is recorded at the scorer's own end,
x ≈ 3). `y = 100` is the attacking team's left and `y = 0` its right (Opta
convention; corners start at (100, 0) or (100, 100)). `goalMouthY` uses the same
axis (the posts are at about 45 and 55) and `goalMouthZ` is height.

### Player statistics (`*_<teamId>_players.json`)

`playerTableStats` has one row per player who took part: identity fields
(`playerId`, `name`, `firstName`, `lastName`, `knownName`, `teamId`,
`teamName`, `positionText`, `playedPositions`, `age`, `height`, `weight`,
`tournamentId`, `seasonId`, `incidents`) and 191 statistic columns
(`minsPlayed`, `rating`, `shotsTotal`, `passSuccess`, `tackleWonTotal`,
`duelAerialWon`, `keyPassTotal`, `dribbleWon`, `touches`, …). `statColumns` lists
the columns WhoScored shows.

### Season tables

`teams_*.json` rows are keyed by `teamId` (`rating`, `goal`, `shotsPerGame`,
`possession`, `passSuccess`, `aerialWonPerGame`, `apps`, …, and the xG table's
`xG`, `xGDiff`, `xGPerShot`, `goalExcOwn`, `totalShots`). `players_summary_*.json` rows are
keyed by `playerId` (`apps`, `minsPlayed`, `goal`, `assistTotal`, `rating`,
per-game rates, …). Both describe the stage only, as of the last run.

## Identifiers and provenance

- All ids are **WhoScored ids**: `regionId`, `tournamentId`, `seasonId`,
  `stageId`, match `id`, `teamId`, `playerId`. They are not Opta, FotMob,
  SofaScore or AiScore ids; link them to other sources through a crosswalk
  (the dashboard's entity registry), never by assuming they coincide.
- Upstream: WhoScored publishes Opta data, so agreement with another Opta-based
  source (FotMob exposes Opta event ids) is not independent corroboration.
- Capture time: the file modification time (UTC) of each match file, and the
  `run.log` next to it. A finished match is downloaded once and never rewritten.
- Missing is unknown, not zero: a no-data match has no files at all, and a
  statistic absent from a file is absent, not 0.

## Coverage

Produced by `python3 inventory.py --check-log batches/check-dump-20260925b.log`
(re-run it after any update; `--csv FILE` writes one row per stage folder).
"In progress" means the season still has fixtures to come, "stale scheduled"
counts old fixtures WhoScored never updated (see below).

| competition | ids `r / t` | folder | seasons | stage folders | finished | match centres | no-data | events | in progress | stale scheduled | GB |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Liga Profesional | 11 / 68 | `data/ar/liga-profesional` | 2016 – 2023 (8) | 8 | 2,751 | 2,750 | 1 | 4.11 M | — | — | 3.8 |
| Jupiler Pro League | 22 / 18 | `data/be/jupiler-pro-league` | 2020/2021 – 2026/2027 (7) | 19 | 1,916 | 1,890 | 26 | 2.92 M | 2026/2027 | — | 2.8 |
| Brasileirão | 31 / 95 | `data/br/brasileirao` | 2015 – 2026 (12) | 12 | 4,456 | 4,456 | 0 | 6.71 M | 2026 | — | 6.4 |
| Champions League | 250 / 12 | `data/ceu/champions-league` | 2015/2016 – 2026/2027 (12) | 86 | 1,507 | 1,507 | 0 | 2.45 M | 2026/2027 | — | 2.4 |
| Europa League | 250 / 30 | `data/ceu/europa-league` | 2015/2016 – 2026/2027 (12) | 110 | 2,039 | 2,038 | 1 | 3.23 M | 2026/2027 | — | 3.1 |
| European Championship Qualification | 250 / 751 | `data/ceu/european-championship-qualification` | 2018/2019 – 2023 (3) | 17 | 251 | 251 | 0 | 0.39 M | — | — | 0.4 |
| Africa Cup of Nations | 247 / 104 | `data/cint/africa-cup-of-nations` | 2015 – 2025 (5) | 40 | 240 | 240 | 0 | 0.34 M | — | — | 0.4 |
| Copa America | 247 / 94 | `data/cint/copa-america` | 2015 – 2024 (3) | 13 | 84 | 84 | 0 | 0.12 M | — | — | 0.1 |
| European Championship | 247 / 124 | `data/cint/european-championship` | 2016 – 2024 (3) | 24 | 153 | 153 | 0 | 0.24 M | — | — | 0.3 |
| FIFA Club World Cup | 247 / 67 | `data/cint/fifa-club-world-cup` | 2025 | 9 | 63 | 63 | 0 | 0.10 M | — | — | 0.1 |
| FIFA Women's World Cup | 247 / 738 | `data/cint/fifa-women-s-world-cup` | 2023 | 9 | 64 | 64 | 0 | 0.10 M | — | — | 0.1 |
| FIFA World Cup | 247 / 36 | `data/cint/fifa-world-cup` | 2018 – 2026 (3) | 35 | 232 | 232 | 0 | 0.37 M | — | — | 0.4 |
| UEFA Nations League A | 247 / 683 | `data/cint/uefa-nations-league-a` | 2018/2019 – 2026/2027 (5) | 24 | 196 | 185 | 11 | 0.30 M | 2026/2027 | — | 0.3 |
| UEFA Nations League A Qualification | 247 / 768 | `data/cint/uefa-nations-league-a-qualification` | 2024/2025 | 1 | 8 | 8 | 0 | 0.01 M | — | — | 0.0 |
| UEFA Nations League B | 247 / 684 | `data/cint/uefa-nations-league-b` | 2018/2019 – 2026/2027 (5) | 20 | 164 | 163 | 1 | 0.25 M | 2026/2027 | — | 0.2 |
| UEFA Nations League B Qualification | 247 / 769 | `data/cint/uefa-nations-league-b-qualification` | 2024/2025 | 1 | 8 | 8 | 0 | 0.01 M | — | — | 0.0 |
| UEFA Nations League C | 247 / 685 | `data/cint/uefa-nations-league-c` | 2018/2019 – 2026/2027 (5) | 21 | 190 | 190 | 0 | 0.29 M | 2026/2027 | — | 0.3 |
| UEFA Nations League D | 247 / 686 | `data/cint/uefa-nations-league-d` | 2018/2019 – 2026/2027 (5) | 12 | 98 | 98 | 0 | 0.14 M | 2026/2027 | — | 0.1 |
| UEFA Women's EURO | 247 / 775 | `data/cint/uefa-women-s-euro` | 2025 | 5 | 31 | 31 | 0 | 0.05 M | — | — | 0.0 |
| World Cup Qualification UEFA | 247 / 721 | `data/cint/world-cup-qualification-uefa` | 2021/2022 – 2025/2026 (2) | 24 | 462 | 462 | 0 | 0.71 M | — | — | 0.7 |
| Super League | 45 / 162 | `data/cn/super-league` | 2016 – 2020 (5) | 8 | 1,120 | 1,120 | 0 | 1.55 M | — | — | 1.5 |
| Copa Libertadores | 265 / 105 | `data/csa/copa-libertadores` | 2024 | 9 | 124 | 109 | 15 | 0.16 M | — | 1 | 0.2 |
| 2. Bundesliga | 81 / 6 | `data/de/2-bundesliga` | 2015/2016 – 2026/2027 (12) | 12 | 3,420 | 3,419 | 1 | 5.21 M | 2026/2027 | — | 4.9 |
| Bundesliga | 81 / 3 | `data/de/bundesliga` | 2015/2016 – 2026/2027 (12) | 12 | 3,402 | 3,400 | 2 | 5.40 M | 2026/2027 | — | 5.1 |
| LaLiga | 206 / 4 | `data/es/laliga` | 2015/2016 – 2026/2027 (12) | 12 | 4,249 | 4,248 | 1 | 6.50 M | 2026/2027 | — | 6.2 |
| Ligue 1 | 74 / 22 | `data/fr/ligue-1` | 2015/2016 – 2026/2027 (12) | 12 | 3,901 | 3,894 | 7 | 6.14 M | 2026/2027 | — | 5.7 |
| Championship | 252 / 7 | `data/gb-eng/championship` | 2015/2016 – 2026/2027 (12) | 23 | 6,222 | 6,219 | 3 | 9.39 M | 2026/2027 | — | 8.8 |
| Community Shield | 252 / 96 | `data/gb-eng/community-shield` | 2021/2022 – 2023/2024 (3) | 3 | 3 | 3 | 0 | 0.00 M | — | — | 0.0 |
| League One | 252 / 8 | `data/gb-eng/league-one` | 2019/2020 – 2026/2027 (8) | 15 | 3,830 | 3,830 | 0 | 5.57 M | 2026/2027 | — | 5.3 |
| League Two | 252 / 9 | `data/gb-eng/league-two` | 2019/2020 – 2026/2027 (8) | 15 | 3,871 | 3,869 | 2 | 5.58 M | 2026/2027 | — | 5.3 |
| Premier League | 252 / 2 | `data/gb-eng/premier-league` | 2015/2016 – 2026/2027 (12) | 12 | 4,230 | 4,226 | 4 | 6.65 M | 2026/2027 | — | 6.2 |
| Women's Super League | 252 / 739 | `data/gb-eng/women-s-super-league` | 2022/2023 – 2026/2027 (5) | 5 | 549 | 549 | 0 | 0.83 M | 2026/2027 | — | 0.8 |
| Premiership | 253 / 20 | `data/gb-sct/premiership` | 2020/2021 – 2026/2027 (7) | 17 | 1,380 | 1,380 | 0 | 2.07 M | 2026/2027 | — | 2.0 |
| Serie A | 108 / 5 | `data/it/serie-a` | 2015/2016 – 2026/2027 (12) | 12 | 4,230 | 4,218 | 12 | 6.51 M | 2026/2027 | — | 6.3 |
| Eredivisie | 155 / 13 | `data/nl/eredivisie` | 2015/2016 – 2026/2027 (12) | 19 | 3,394 | 3,393 | 1 | 5.26 M | 2026/2027 | — | 5.0 |
| Eliteserien | 165 / 41 | `data/no/eliteserien` | 2016 – 2017 (2) | 2 | 480 | 480 | 0 | 0.70 M | — | — | 0.6 |
| Liga Portugal | 177 / 21 | `data/pt/liga-portugal` | 2016/2017 – 2026/2027 (11) | 11 | 3,122 | 3,122 | 0 | 4.59 M | 2026/2027 | — | 4.4 |
| Premier League (ru) | 182 / 77 | `data/ru/premier-league` | 2015/2016 – 2026/2027 (12) | 12 | 2,708 | 2,706 | 2 | 3.98 M | 2026/2027 | — | 3.8 |
| Allsvenskan | 212 / 40 | `data/se/allsvenskan` | 2016 – 2017 (2) | 2 | 478 | 478 | 0 | 0.75 M | — | — | 0.7 |
| Super Lig | 225 / 17 | `data/tr/super-lig` | 2015/2016 – 2026/2027 (12) | 12 | 3,754 | 3,722 | 32 | 5.57 M | 2026/2027 | — | 5.2 |
| Major League Soccer | 233 / 85 | `data/us/major-league-soccer` | 2015 – 2026 (12) | 30 | 5,189 | 5,168 | 21 | 7.88 M | 2026 | 5 | 7.5 |

41 competitions, 745 stage folders, 74,569 finished matches, 74,426 match centres, 143 no-data, 113.1 M events, 107.2 GB

## Known gaps and quirks

- **No data on WhoScored (143 matches).** The feeds answer `null` (or a 404
  page), persistently. Each stage lists them in `summary.json` `no_data`;
  `check_dump.py` treats them as expected. Clusters: MLS play-off first-round
  games and every 2024 Libertadores knockout first leg (listed 0-0, which is a
  placeholder, not a result), 23 Belgian play-off matches of spring 2024, the
  Süper Lig 2022/23 post-earthquake walkovers, the Nations League A 2022/23 final
  group matchday and its 2023 Finals, the Nov 2020 Nations League walkovers.
- **Stale scheduled fixtures.** A few fixtures stay `status 1` long after their
  date: the 2024 Libertadores final (1871166; its match centre is also `null`)
  and five postponed MLS 2020 matches. They are not downloaded.
- **Truncated or glitched streams.** The match was played but the stream is
  short or its clock is wrong: e.g. Holstein Kiel–Bochum 2024/25 (22 events),
  Belgium–Sweden Oct 2023 (abandoned at half-time), Rostov–Krasnodar 2023/24
  (minutes to 333), West Ham–Dinamo Zagreb 2021/22 (9 events). League One and
  League Two 2019/20 have 51 thin streams (~300 events over a full match), mostly
  January 2020. `check_dump.py` prints each folder's minimum event count;
  `CLAUDE.md` ("Related but different…") lists every known case with its match id.
- **Abandoned matches** with status 5 are not downloaded; abandoned matches that
  WhoScored lists as finished (status 6) have short streams.
- **Coverage starts** where Opta coverage on WhoScored starts: 2015/16 for most
  leagues, 2016/17 Portugal, 2019/20 League One/Two, 2020/21 Belgium and
  Scotland, 2022/23 WSL. Earlier seasons exist for some leagues (back to 2009/10
  for the big five) but are not downloaded; see `CLAUDE.md`, "Coverage beyond
  that scan".
- **Not on WhoScored with Opta data** (scores and incidents only, not collected):
  Serie B, Segunda, Ligue 2, the domestic cups except the League Cup, the
  Conference League, Copa Sudamericana, Mexico, Japan, Saudi Arabia, the Nordic
  leagues after 2017 and Argentina after 2023, among others. The League Cup
  (2021/22–) and UEFA Super Cup (2021–2024) are Opta but not collected.

## Scripts

| Script | What it does |
|---|---|
| `whoscored.py` | The client (Cloudflare-friendly HTTP via `curl_cffi`, page-token handling, 1–2.5 s pacing, back-off on 5xx) and a CLI. `dump-stage` downloads one stage into `data/`, skipping files already on disk. `python3 whoscored.py --help` lists the other commands (`regions`, `tournament`, `match`, `livescores`, …). |
| `jsliteral.py` | Parser for the JavaScript literals WhoScored embeds in its pages (used by the client). |
| `list_stages.py` | Every stage of a tournament over a season range, with its Opta flag and dates, printed as batch-list lines. Use `--no-cache` for seasons still being played. |
| `build_current_list.py` | Writes the batch list of the seasons in progress for every competition in `data/` (only started, non-umbrella Opta stages). |
| `run_batch.sh` | Runs a batch list sequentially: one `dump-stage` per line, logging `start`/`done … exit=N` to stdout and each run to `run-<label>.log`. |
| `verify_batch.sh` | Follows a batch log and runs `check_dump.py` on each stage as it finishes. |
| `start_batch.sh` | Starts `run_batch.sh` and `verify_batch.sh` for a list as systemd user units, after safety checks. The normal way to run a batch. |
| `batch_status.py` | Progress of a batch: runs done, the run in progress, failed checks and their cause. |
| `wrapup_batch.py` | After a batch: writes the re-run list for failed stages, files the run logs into the stage folders, prints the rows for `CLAUDE.md`. Dry run unless `--execute`. |
| `check_dump.py` | Verifies folders: every finished fixture has its three files, every JSON parses, the season tables are there. `python3 check_dump.py data` (all, about an hour) or a single folder or subtree. |
| `inventory.py` | The coverage table above, or a per-stage CSV. |
| `scan_opta_coverage.py` | Finds competitions and seasons with Opta data that are not in `data/` yet (samples WhoScored's daily match lists). |
| `test_offline.py` | Replays the original HAR capture through every client method (needs the HAR from the Mac). |
| `reference/*.json` | Name tables for `satisfiedEventsTypes` ids and `formationId`s. |

A batch list (`batches/<name>.txt`) has one line per stage:
`stageId regionId tournamentId seasonId label`, `#` comments allowed. Labels
must be unique within a list, because run logs are named after them.
`batches/` also keeps every list used so far and the scan results.

## Maintaining the corpus

Ground rules, learned the hard way (details in `CLAUDE.md`):

- Run on the home server (residential IP) with the pyenv Python 3.14.5, which
  has `curl_cffi`. **No VPN**: Cloudflare answers every page with 403 through
  Mullvad.
- **One process per IP**: never run two batches, or a batch and a scan, at the
  same time. `start_batch.sh`, `build_current_list.py` and
  `scan_opta_coverage.py` refuse to start while a batch unit is running.
- WhoScored's origin answers 502 in bursts (sometimes for 40 minutes); the
  client backs off 5/10/15/20 s and then gives up on that match. That is
  normal: the check marks the stage BAD and the wrap-up writes a re-run list.
- Run batches with `start_batch.sh` (systemd user units), not `nohup`: a batch
  started from a terminal or Claude Code session can die when the session ends.

### Routine: top up the seasons in progress

`dump-stage` only downloads finished matches and skips files on disk, so
re-running the current list fetches whatever has finished since (plus a fresh
fixtures list and season tables per stage, 10–15 requests). Weekly is plenty.

```
cd /home/benjamin/SSD-Projects/whoscored-python
./start_batch.sh batches/current-2026.txt           # starts the units and returns
python3 batch_status.py batches/current-2026.txt    # any time: progress, failures
# when batch_status says the batch unit is inactive:
python3 wrapup_batch.py batches/current-2026.txt             # dry run: what it will do
python3 wrapup_batch.py batches/current-2026.txt --execute   # file logs; write a re-run list if needed
# if it wrote batches/current-2026-rerun.txt:
./start_batch.sh batches/current-2026-rerun.txt
python3 wrapup_batch.py batches/current-2026.txt batches/current-2026-rerun.txt --execute
python3 check_dump.py data                          # must end "N/N seasons complete" (about an hour)
python3 inventory.py                                # updated coverage
```

`start_batch.sh` moves the previous logs of the same list aside
(`batches/current-2026.<timestamp>.log`), so each top-up starts clean.
`check_dump.py` compares against the `fixtures.json` saved by the last run, so
it stays OK between top-ups. A match fetched minutes after the final whistle is
never re-fetched; matches fetched ~15 hours after the end were complete, so a
top-up the day after a matchday is safe.

### New seasons and knockout rounds

Stages appear on WhoScored when they are scheduled: next season's leagues in
summer, Champions/Europa League knockout rounds after the league phase, MLS
play-offs when its regular season ends. Rebuild the current list when they do (and once a year at
the rollover):

```
python3 build_current_list.py --from 2026 --to 2027 --out batches/current-2026.txt   # knockouts added
python3 build_current_list.py --from 2027 --to 2028 --out batches/current-2027.txt   # next seasons
./start_batch.sh batches/current-2027.txt
```

When a season has ended, top it up once more so its last matches are in, then
leave it out of the next list.

### Adding a competition or older seasons

```
python3 scan_opta_coverage.py sample --from 2015-01 --to 2026-09 --out batches/opta-livescores-sample-$(date +%F).jsonl
python3 scan_opta_coverage.py report batches/opta-livescores-sample-$(date +%F).jsonl   # what is missing
python3 whoscored.py --no-cache regions | less                       # region and tournament ids
python3 list_stages.py REGION TOURNAMENT --from 2015/2016 --to 2025/2026 --label short-name --no-cache
```

Paste the Opta lines into a new list under `batches/`, make every label unique,
and leave out stages named "… Grp. Stages" (an umbrella that repeats every group
match). Spot-check one match of any stage flagged non-Opta before dropping it
(`python3 whoscored.py --no-cache match MATCH_ID | head -c 300`); the flag was
wrong once. Then `./start_batch.sh` and `wrapup_batch.py` as above. If a new
league names its single stage differently from the tournament, add the alias to
`MAIN_STAGE_ALIASES` in `whoscored.py` first, and check that every existing
folder still maps to itself (`CLAUDE.md` has the one-liner).

### When something goes wrong

- **A stage is BAD after a batch**: `wrapup_batch.py` writes the re-run list.
  Causes marked `transient` (502 after all back-offs, an empty fixtures
  response) always cleared on re-run so far. Anything else, check the run log.
- **Every request fails with 403**: check for a VPN before suspecting the code.
- **To stop a batch**: `systemctl --user stop whoscored-<name>`. To resume, copy
  the list from the run in progress onward into a new list (files on disk are
  skipped) and start that.
- **A corrupt file**: delete it and re-run its stage.

### Backups

`data/` is not in git and not in the dashboard's backup bundles. It
compresses about 12× with gzip (107 GB → about 9 GB), which is the obvious form
for an off-site copy.

## Using the corpus from the football-dashboard

Read it in place and treat it as read-only; the downloader owns `data/`. A
minimal reader:

```python
import json
from pathlib import Path

ROOT = Path("/home/benjamin/SSD-Projects/whoscored-python/data")
for meta_path in ROOT.glob("*/*/*/meta.json"):                     # plus ROOT.glob("*/*/*/*/meta.json") for stage subfolders
    stage = meta_path.parent
    meta = json.loads(meta_path.read_text())
    no_data = set(json.loads((stage / "summary.json").read_text()).get("no_data", []))
    for fx in json.loads((stage / "fixtures.json").read_text()):
        if fx["status"] != 6 or fx["id"] in no_data:
            continue
        mc = json.loads((stage / "matches" / f"{fx['id']}_matchcentre.json").read_text())
        for ev in mc["events"]:
            ...   # ev["type"]["displayName"], ev["x"], ev["y"], ev.get("endX"), ev["qualifiers"], …
        for side in ("homeTeamId", "awayTeamId"):
            players = json.loads((stage / "matches" / f"{fx['id']}_{fx[side]}_players.json").read_text())
```

Suggestions for ingestion:

- Keep the JSON as the raw layer and build flat tables from it (fixtures, events
  with one row per event keyed by match id and `id`, qualifiers in long form,
  lineups, player match stats), tagged with the source file and its mtime.
- Re-ingest incrementally: a stage changed when its `summary.json` or any file in
  `matches/` is newer than the last ingest. Finished matches never change after
  download; `fixtures.json` and the season tables of in-progress seasons do.
- Carry `no_data`, stale scheduled fixtures and short streams through as flags,
  not zeros.
