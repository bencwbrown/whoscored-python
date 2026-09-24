#!/usr/bin/env python3
"""whoscored.py - Python client for the undocumented WhoScored.com web API.

Reconstructed from an HTTP Toolkit HAR capture of a browser session
(``whoscored-web-filtered.har``, 19 Sep 2026).  Every endpoint the browser
touched is covered, plus the data blocks that WhoScored embeds inside its
HTML pages (``require.config.params[...]``, ``var allRegions``, ``tables.push``).

How the site protects its feeds
-------------------------------
* Every XHR feed request must carry the header ``Model-last-Mode: <token>``
  plus ``X-Requested-With: XMLHttpRequest``.  The token is NOT computed in the
  browser: each HTML page embeds it as ``gSiteHeaderValue`` (inside the
  ``require`` config) and the page's XHRs simply echo it.  The server honours
  a token only together with the ``Referer`` of the page that minted it (any
  page, any feed - verified live); a mismatched pair gets an HTTP 200 soft
  404 (BOM + "page does not exist" HTML), never a 403.  The client mints one
  token from ``TOKEN_PAGE`` (``/statistics``; the home page is CDN-cached and
  serves a stale token), always sends that page as Referer, re-mints and
  retries on a soft 404, and backs off on 5xx.  One token lasted 55-minute
  runs without refresh.
* The site sits behind Cloudflare (``__cf_bm`` cookie).  Plain ``requests``
  may get challenged; the client prefers ``curl_cffi`` (``pip install
  curl_cffi``) which impersonates Chrome's TLS fingerprint, and falls back to
  ``requests`` if it is missing.
* ``/verify`` (oddschecker fingerprint) sets an ``ocfp`` cookie.  It was not
  observed to gate any feed, but ``verify()`` is available if needed.

Usage
-----
    from whoscored import WhoScored
    ws = WhoScored()                                  # live
    ws = WhoScored(transport=HarReplay("x.har"))      # offline replay of a HAR
    ws.livescores("2026-09-19")
    ws.match_centre(1983575)                          # full Opta event stream
    ws.stage_fixtures(25544)                          # every match of a stage

See ``python3 whoscored.py --help`` for the CLI and CLAUDE.md for the
endpoint catalogue and column maps.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import logging
import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Optional
from urllib.parse import parse_qsl, urlencode, urlparse

from jsliteral import JSParseError, page_params, page_var, parse as js_parse

log = logging.getLogger("whoscored")

BASE = "https://www.whoscored.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36")

# --------------------------------------------------------------------------
# Enumerations (as observed in the HAR; see CLAUDE.md for provenance)
# --------------------------------------------------------------------------
FIELD_NUM = {"home": 0, "away": 1, "overall": 2}          # stagestatfeed etc.
FIELD_STR = {"home": "Home", "away": "Away", "overall": "Overall"}  # statisticsfeed
MATCH_PAGES = ("show", "live", "livestatistics", "preview", "teamstatistics",
               "playerstatistics", "matchreport", "betting")

#: stagestatfeed / stageteams `type` values seen, with best-effort meaning
STAGE_STAT_TYPES = {
    2: "touch_channels (3 values, left/centre/right - order unverified)",
    3: "touch_zones (6 values - order unverified)",
    6: "shot_zones [six_yard_box, penalty_area, out_of_box]",
    7: "shot_situations [fast_break, open_play, set_piece]",
    8: "shots_detail [[goal|miss, situation, body_part, [count]], ...]",
    11: "pass_types [leading_number, [[assist|normal, cross|longball|short|throughball, [count]], ...]]",
    16: "formations_used [[formation, avg_rating, played, ?, ?, [[result_code, n]...], [players...]], ...]",
    18: "cards_by_period [[period, n]..., [['fk_foul_lost',[n]],['total_red_card',[n]],['total_yel_card',[n]]]]",
    31: "best_lineup [[formation, rating, ?, ?, ?, [[result,n]...], [players], [match_names]]]",
}
#: optamatchstatfeed `type` values seen
OPTA_MATCH_STAT_TYPES = {
    3: "touch_zones (6 values)",
    5: "player_average_positions [[playerId, x, y, [name, shirtNo, position, rating]], ...]",
    6: "shot_zones [six_yard_box, penalty_area, out_of_box]",
    7: "shot_situations [fast_break, open_play, set_piece]",
    8: "shots_detail [teamId, field, [[goal|miss, situation, body_part, [n]]...]]",
    11: "pass_types [teamId, field, ?, [[assist|normal, type, [n]]...]]",
    14: "cards/fouls by period [[[period, n]...]], [[[?, ?, 'fk_foul_lost',[n]], [?, ?, 'total_yel_card',[n]]]]",
}
BETTING_STAT_TYPES = {
    1: "result_by_period [win, draw, loss] (requires period=1|2)",
    21: "half_time_full_time [[period, [['WinWin',n],['WinDraw',n],...]], ...]",
}
#: statisticsfeed (site-wide team form tables)
STATISTICS_FEED = {
    "statsType": {1: "form (period=three|six)", 2: "streaks (statsSubType=W|D|L|WD|DL|CS|FS, period=current|season)",
                  3: "performance / over-under"},
    "filterType": {1: "?", 2: "?", 3: "?  (three list filters on /statistics/teams - unverified)"},
}

#: Column names for the positional fixture rows returned by
#: /teamsfeed/{id}/fixtures/, teams/{id}/fixtures (fixtureMatches), and
#: matches/{id}/show (previousMeetings, homeMatches, awayMatches).
FIXTURE_ROW = [
    "matchId", "status", "date", "time", "homeTeamId", "homeTeamName", "homeRedCards",
    "awayTeamId", "awayTeamName", "awayRedCards", "ftScore", "htScore",
    "hasIncidentsSummary", "hasPreview", "elapsed", "seasonName", "tournamentName",
    "teamResult", "tournamentId", "regionId", "seasonId", "stageId", "tournamentShortCode",
    "homeCountryCode", "awayCountryCode", "unknown25", "isOpta", "unknown27",
    "regionName", "homeCountryName", "awayCountryName", "homeScore", "awayScore",
]
FIXTURE_STATUS = {1: "finished", 2: "in_play", 4: "scheduled"}   # column "status"
TEAM_RESULT = {"2": "win", "1": "loss", "0": "draw", "-1": "n/a"}
#: livescores/data & tournaments/{stage}/data match.status
LIVESCORE_STATUS = {1: "scheduled", 3: "in_play", 6: "finished"}
#: livescores incidents: (type, subType)
INCIDENT_TYPES = {(1, 1): "goal", (1, 2): "penalty_goal", (1, 3): "own_goal",
                  (2, 2): "red_card", (2, 3): "yellow_card"}

#: Standings row (tables.push(...).standings / forms6 / forms3 and matches/show args.standings)
STANDINGS_ROW = [
    "stageId", "teamId", "teamName", "rank", "played", "won", "drawn", "lost", "goalsFor",
    "goalsAgainst", "goalDiff", "points",
    "homeRank", "homePlayed", "homeWon", "homeDrawn", "homeLost", "homeGoalsFor",
    "homeGoalsAgainst", "homeGoalDiff", "homePoints",
    "awayRank", "awayPlayed", "awayWon", "awayDrawn", "awayLost", "awayGoalsFor",
    "awayGoalsAgainst", "awayGoalDiff", "awayPoints", "matches",
]
STANDINGS_MATCH_ROW = ["field", "matchId", "goalsFor?", "goalsAgainst?", "?", "regionId", "regionName",
                       "tournamentId", "tournamentName", "seasonName", "teamId", "opponentId",
                       "teamName", "opponentName", "homeTeamName", "awayTeamName",
                       "homeScore", "awayScore", "result"]
#: incidentssummary rows
INCIDENT_ROW = ["field?", "minute", "?", "playerName", "?", "?", "playerId", "type(1=goal,3=card?)"]


# --------------------------------------------------------------------------
# Transports
# --------------------------------------------------------------------------
class Response:
    __slots__ = ("status", "text", "url", "headers")

    def __init__(self, status: int, text: str, url: str, headers: Optional[dict] = None):
        self.status, self.text, self.url, self.headers = status, text, url, headers or {}

    @property
    def ok(self):
        return 200 <= self.status < 300


class HttpTransport:
    """Live HTTP.  Prefers curl_cffi (Chrome TLS impersonation) over requests."""

    def __init__(self, proxies: Optional[dict] = None, timeout: int = 30, impersonate: str = "chrome"):
        self.timeout = timeout
        self.proxies = proxies
        try:
            from curl_cffi import requests as cffi_requests  # type: ignore
            self.sess = cffi_requests.Session(impersonate=impersonate)
            self.kind = "curl_cffi"
        except Exception:  # pragma: no cover - depends on env
            import requests
            self.sess = requests.Session()
            self.kind = "requests"
        log.debug("transport: %s", self.kind)

    def request(self, method: str, url: str, headers: dict, data: Optional[str] = None) -> Response:
        kw = dict(headers=headers, timeout=self.timeout, allow_redirects=True)
        if self.proxies:
            kw["proxies"] = self.proxies
        if data is not None:
            kw["data"] = data
        r = self.sess.request(method, url, **kw)
        return Response(r.status_code, r.text, str(r.url), dict(r.headers))

    @property
    def cookies(self):
        try:
            return {c.name: c.value for c in self.sess.cookies.jar}  # requests
        except AttributeError:
            return dict(self.sess.cookies)  # curl_cffi


class HarReplay:
    """Serve responses recorded in a HAR file (for offline tests). Matching is
    on method + path + sorted query; the first 200 hit wins."""

    def __init__(self, har_path: str):
        har = json.load(open(har_path, encoding="utf-8"))
        self.entries: dict[tuple, Response] = {}
        for e in har["log"]["entries"]:
            req, resp = e["request"], e["response"]
            c = resp.get("content", {})
            text = c.get("text") or ""
            if c.get("encoding") == "base64":
                try:
                    text = base64.b64decode(text).decode("utf-8", "replace")
                except Exception:
                    continue
            key = self._key(req["method"], req["url"])
            if key not in self.entries or (not self.entries[key].ok and resp["status"] == 200):
                self.entries[key] = Response(resp["status"], text, req["url"])

    @staticmethod
    def _key(method, url):
        u = urlparse(url)
        q = tuple(sorted((k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if v != "" and not (k == "page" and v == "1")))
        p = u.path.lower()
        # the trailing SEO slug of page URLs is irrelevant to the server
        p = re.sub(r"^(/(?:matches|teams|players|referees)/\d+/[a-z]+)/[^/]+$", r"\1/x", p)
        p = re.sub(r"^(/regions/\d+/tournaments/\d+(?:/seasons/\d+(?:/stages/\d+/[a-z]+)?)?)/[^/]+$", r"\1/x", p)
        return (method.upper(), p, q)

    def request(self, method, url, headers, data=None) -> Response:
        r = self.entries.get(self._key(method, url))
        if r is None:
            raise LookupError(f"not in HAR: {method} {url}")
        return r

    cookies: dict = {}


# --------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------
# stage-name slug -> tournament slug, for seasons whose only stage is named differently
MAIN_STAGE_ALIASES = {"primera-division": ("laliga", "liga-profesional"), "primera-divisi-n": ("laliga",),
                      "1-bundesliga": ("bundesliga",),
                      # Belgium: tournament "Jupiler Pro League", main stage named per era
                      "jupiler-league": ("jupiler-pro-league",), "first-division-a": ("jupiler-pro-league",),
                      "pro-league": ("jupiler-pro-league",),
                      # Portugal: tournament "Liga Portugal", stage "Primeira Liga" up to 2020/21
                      "primeira-liga": ("liga-portugal",), "liga-nos": ("liga-portugal",),
                      # Brazil: tournament "Brasileirão", stage "Serie A"
                      "serie-a": ("brasileirao",),
                      # Argentina: tournament "Liga Profesional", stage "Primera Division" (2016, 2016/17)
                      # and "Superliga" (2017/18-2019/20)
                      "superliga": ("liga-profesional",),
                      # England: tournament "Women's Super League", stage "WSL"
                      "wsl": ("women-s-super-league",),
                      # Norway: tournament "Eliteserien", stage "Tippeligaen" up to 2016
                      "tippeligaen": ("eliteserien",)}
# stage slug -> the tournament slugs for which that stage is the single main (league) stage


class WhoScoredError(RuntimeError):
    pass


# Page used to mint the ``Model-last-Mode`` token.  Any real page works (the
# server only checks that the token was issued by the page named in the Referer
# header, whatever feed is requested), so pick a small one that is not served
# from the CDN cache: ``/`` is CDN-cached and hands out a stale token that feeds
# reject; ``/statistics`` is ~140 KB and always dynamic.
TOKEN_PAGE = "/statistics"


class WhoScored:
    def __init__(self, transport=None, cache_dir: Optional[str] = "cache", cache_ttl: Optional[int] = None,
                 min_delay: float = 1.0, max_delay: float = 2.5, verify_fingerprint: bool = False,
                 token_page: str = TOKEN_PAGE):
        self.t = transport or HttpTransport()
        self.token_page = token_page
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.cache_ttl = cache_ttl  # seconds; None = never expire
        self.min_delay, self.max_delay = min_delay, max_delay
        self._token: Optional[str] = None
        self._token_page: Optional[str] = None   # URL of the page that minted self._token
        self._last_req = 0.0
        self._verify = verify_fingerprint
        self._page_cache: dict[str, str] = {}

    # ---------------------------------------------------------------- http
    def _sleep(self):
        wait = self._last_req + random.uniform(self.min_delay, self.max_delay) - time.time()
        if wait > 0 and not isinstance(self.t, HarReplay):
            time.sleep(wait)
        self._last_req = time.time()

    def _cache_path(self, url: str) -> Optional[Path]:
        if not self.cache_dir:
            return None
        h = hashlib.sha1(url.encode()).hexdigest()
        u = urlparse(url)
        slug = re.sub(r"[^A-Za-z0-9]+", "_", u.path.strip("/"))[:80]
        return self.cache_dir / slug[:20] / f"{slug}__{h[:12]}.txt"

    def _cached(self, url: str) -> Optional[str]:
        p = self._cache_path(url)
        if p and p.exists():
            if self.cache_ttl is None or time.time() - p.stat().st_mtime < self.cache_ttl:
                return p.read_text(encoding="utf-8")
        return None

    def _store(self, url: str, text: str):
        p = self._cache_path(url)
        if p:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")

    def _headers(self, xhr: bool, referer: Optional[str], accept: str) -> dict:
        h = {
            "User-Agent": UA, "Accept": accept, "Accept-Language": "en-GB,en-US;q=0.9,en;q=0.8",
            "Referer": referer or BASE + "/", "Sec-Fetch-Site": "same-origin",
            "Sec-Fetch-Mode": "cors" if xhr else "navigate", "Sec-Fetch-Dest": "empty" if xhr else "document",
        }
        if xhr:
            h["X-Requested-With"] = "XMLHttpRequest"
            if self._token:
                h["Model-last-Mode"] = self._token
        return h

    def _get_page(self, path: str, use_cache: bool = True) -> str:
        """GET an HTML page, refresh the XHR token from it, return the HTML."""
        url = path if path.startswith("http") else BASE + path
        text = self._cached(url) if use_cache else None
        if text is None:
            for attempt in range(3):
                self._sleep()
                r = self.t.request("GET", url, self._headers(False, None, "text/html,application/xhtml+xml,*/*;q=0.8"))
                if r.status < 500:
                    break
                log.warning("GET %s -> %s; backing off", url, r.status)
                time.sleep(5 * (attempt + 1))
            if not r.ok:
                raise WhoScoredError(f"GET {url} -> {r.status}")
            if "/404.html" in r.url:   # soft 404: HTTP 200 + redirect to "page does not exist"
                raise WhoScoredError(f"GET {url} -> 404 (redirected to {r.url})")
            text = r.text
            self._store(url, text)
            # Only a freshly served page yields a usable token; a cached copy's
            # token may have expired.  Remember which page minted it: feeds must
            # send that page as Referer.
            m = re.search(r"gSiteHeaderValue:\s*'([^']+)'", text)
            if m:
                self._token, self._token_page = m.group(1), url
        self._page_cache[url] = text
        return text

    def ensure_token(self, force: bool = False):
        """Make sure we hold a (token, page) pair; ``force`` mints a fresh one."""
        if force or not self._token:
            self._get_page(self.token_page, use_cache=False)
            if not self._token:
                raise WhoScoredError(f"no Model-last-Mode token on {self.token_page}")
            if self._verify:
                self.verify()

    def verify(self):
        """POST /verify (oddschecker fingerprint) -> sets ``ocfp`` cookie."""
        body = json.dumps({"visitorId": hashlib.md5(os.urandom(16)).hexdigest(),
                           "bot": {"botProbability": 0, "botType": "unknown", "botSignature": None},
                           "incognito": {"isPrivate": False, "browserName": "Chrome"}})
        h = self._headers(True, BASE + "/", "*/*")
        h["Content-Type"] = "application/json"
        h["Origin"] = BASE
        h.pop("Model-last-Mode", None)
        r = self.t.request("POST", BASE + "/verify", h, data=body)
        return r.text

    def _feed(self, path: str, params: Optional[dict] = None, referer: Optional[str] = None,
              accept: str = "application/json, text/javascript, */*; q=0.01", xhr: bool = True,
              use_cache: bool = True) -> str:
        """GET a data feed (with the anti-scrape header); returns raw text."""
        params = {k: v for k, v in (params or {}).items() if v is not None and not (k == "page" and str(v) == "1")}
        url = BASE + path + (("?" + urlencode(params, safe=",'")) if params else "")
        text = self._cached(url) if use_cache else None
        if text is not None:
            return text
        if xhr:
            self.ensure_token()
        for attempt in range(4):
            self._sleep()
            # The token is only honoured together with the Referer of the page
            # that minted it (verified live: any page's pair unlocks any feed;
            # a mismatched pair gets the HTML "page does not exist" body with
            # HTTP 200).  So the pair always travels together, whatever page a
            # browser would have sent.
            ref = self._token_page if (xhr and self._token_page) else referer
            r = self.t.request("GET", url, self._headers(xhr, ref, accept))
            body = r.text.lstrip("\ufeff")   # soft-404 HTML starts with a BOM
            looks_html = body.lstrip()[:15].lower().startswith(("<!doctype", "<html")) or "/404.html" in r.url
            if r.ok and not looks_html:
                self._store(url, body)
                return body
            if r.status >= 500:
                # origin hiccup (bursts of 502 seen mid-run) - back off, keep the token
                pause = 5 * (attempt + 1)
                log.warning("feed %s -> %s; backing off %ds", url, r.status, pause)
                time.sleep(pause)
                continue
            log.warning("feed %s -> %s%s; refreshing token", url, r.status, " (html)" if looks_html else "")
            if attempt >= 1 or not xhr:
                break
            self.ensure_token(force=True)
        raise WhoScoredError(f"feed failed: {url} -> {r.status}{' (html body)' if looks_html else ''}")

    @staticmethod
    def _parse(text: str) -> Any:
        """Parse a feed body: strict JSON first, then the JS-literal parser
        (WhoScored's compact feeds use single quotes and elided elements)."""
        s = text.lstrip("\ufeff").strip()
        if not s:
            return None
        try:
            return json.loads(s)
        except json.JSONDecodeError:
            v, _ = js_parse(s, 0)
            return v

    # ------------------------------------------------------- navigation
    def regions(self) -> list[dict]:
        """All regions and their tournaments (``var allRegions`` on any page).
        -> [{type, id, flg, name, tournaments: [{id, url, name, sortOrder}]}]"""
        html = self._get_page("/")
        return page_var(html, "allRegions")

    def tournament_page(self, url_or_ids, season_id: Optional[int] = None, stage_id: Optional[int] = None) -> dict:
        """A tournament / season / stage overview page.

        ``url_or_ids`` is either a site path (from ``regions()``) or a tuple
        ``(region_id, tournament_id)``.  Returns::

            {stageId, seasons: [{seasonId, name, url}], stages: [{stageId, name, url}],
             tables: [{stageId, standings, forms6, forms3, streaksCurrent, streaksSeasonal, performance}],
             topPlayers, topTeams, calendar: {min, max, mask}, isOptaStage, hasBestEleven}
        """
        if isinstance(url_or_ids, (tuple, list)):
            region_id, tournament_id = url_or_ids
            path = f"/regions/{region_id}/tournaments/{tournament_id}/x"
            if season_id:
                path = f"/regions/{region_id}/tournaments/{tournament_id}/seasons/{season_id}/x"
            if season_id and stage_id:
                path = f"/regions/{region_id}/tournaments/{tournament_id}/seasons/{season_id}/stages/{stage_id}/show/x"
        else:
            path = url_or_ids
        html = self._get_page(path)
        return self._parse_tournament_page(html)

    @staticmethod
    def _options(html: str, select_id: str) -> list[dict]:
        m = re.search(r'<select[^>]*id="%s"[^>]*>(.*?)</select>' % re.escape(select_id), html, re.S)
        out = []
        if not m:
            return out
        for om in re.finditer(r'<option([^>]*)value="([^"]*)"[^>]*>(.*?)</option>', m.group(1), re.S):
            attrs, val, label = om.groups()
            val = val.replace("&#47;", "/")
            label = re.sub(r"<[^>]+>", "", label).replace("&#47;", "/").replace("&amp;", "&").strip()
            ids = re.findall(r"/(\d+)", val)
            out.append({"url": val, "name": label, "selected": "selected" in attrs,
                        "seasonId": int(ids[2]) if len(ids) > 2 else None,
                        "stageId": int(ids[3]) if len(ids) > 3 else None})
        return out

    def _parse_tournament_page(self, html: str) -> dict:
        p = page_params(html).get("args", {}) or {}
        out = {
            "stageId": p.get("stageId"), "isAggregate": p.get("isAggregate"), "isOptaStage": p.get("isOptaStage"),
            "hasBestEleven": p.get("hasBestEleven"),
            "topPlayers": p.get("tournamentTopPlayers"), "topTeams": p.get("tournamentTopTeams"),
            "seasons": self._options(html, "seasons"), "stages": self._options(html, "stages"),
            "tables": [], "calendar": None,
        }
        for m in re.finditer(r"tables\.push\(", html):
            try:
                out["tables"].append(js_parse(html, m.end())[0])
            except JSParseError as ex:
                log.warning("tables.push parse failed: %s", ex)
        m = re.search(r"var wsCalendar\s*=\s*\{(.*?)\n\s*\};", html, re.S)
        if m:
            cal = {}
            for k in ("min", "max", "fixtureDate"):
                mm = re.search(k + r":\s*\(new Date\(([^)]*)\)\)", m.group(1))
                if mm:
                    parts = [int(x) for x in mm.group(1).split(",")]
                    cal[k] = dt.date(parts[0], parts[1] + 1, parts[2]).isoformat()   # JS months are 0-based
            mm = re.search(r"mask:\s*", m.group(1))
            if mm:
                try:
                    cal["mask"] = js_parse(m.group(1), mm.end())[0]
                except JSParseError:
                    pass
            out["calendar"] = cal
        return out

    def seasons(self, region_id: int, tournament_id: int) -> list[dict]:
        return self.tournament_page((region_id, tournament_id))["seasons"]

    def stages(self, region_id: int, tournament_id: int, season_id: int) -> list[dict]:
        return self.tournament_page((region_id, tournament_id), season_id)["stages"]

    # ----------------------------------------------------- fixtures / scores
    def livescores(self, date: str | dt.date) -> dict:
        """All matches on a calendar day across every competition.
        -> {createdAt, tournaments: [{tournamentId, stageId, ..., matches: [...]}]}"""
        d = date if isinstance(date, str) else date.strftime("%Y%m%d")
        d = d.replace("-", "")
        return self._parse(self._feed("/livescores/data", {"d": d}, referer=BASE + "/livescores",
                                      accept="*/*", xhr=False))

    def stage_fixtures_month(self, stage_id: int, yyyymm: str, is_aggregate: bool = False) -> dict:
        """One month of fixtures/results of a stage (same shape as livescores)."""
        return self._parse(self._feed(f"/tournaments/{stage_id}/data/",
                                      {"d": yyyymm.replace("-", "")[:6], "isAggregate": str(is_aggregate).lower()},
                                      referer=BASE + f"/regions/0/tournaments/0/seasons/0/stages/{stage_id}/fixtures/x",
                                      accept="*/*", xhr=False))

    def stage_fixtures(self, stage_id: int, start: Optional[str] = None, end: Optional[str] = None,
                       region_id: Optional[int] = None, tournament_id: Optional[int] = None,
                       season_id: Optional[int] = None) -> list[dict]:
        """Every match of a stage, flattened.  If ``start``/``end`` (YYYY-MM)
        are not given they are read from the stage's fixtures page calendar
        (needs region/tournament/season ids) or default to a Aug..Jul window
        around today."""
        if not (start and end):
            if region_id and tournament_id and season_id:
                html = self._get_page(f"/regions/{region_id}/tournaments/{tournament_id}/seasons/{season_id}/stages/{stage_id}/fixtures/x")
                cal = self._parse_tournament_page(html)["calendar"] or {}
                start, end = cal.get("min", "")[:7], cal.get("max", "")[:7]
                if not (start and end):
                    # Seen once (MLS 2020 Grp. E, stage 18545): the fixtures page came back
                    # without its calendar and the old fallback below then scanned the *current*
                    # season, found nothing and wrote an empty dump. Fail instead.
                    raise WhoScoredError(f"stage {stage_id}: fixtures page has no calendar (transient? re-run)")
            if not (start and end):
                today = dt.date.today()
                y = today.year if today.month >= 7 else today.year - 1
                start, end = f"{y}-07", f"{y + 1}-07"
        y, m = int(start[:4]), int(start[5:7])
        ey, em = int(end[:4]), int(end[5:7])
        out, seen = [], set()
        while (y, m) <= (ey, em):
            data = self.stage_fixtures_month(stage_id, f"{y}{m:02d}")
            for t in (data or {}).get("tournaments", []):
                meta = {k: v for k, v in t.items() if k != "matches"}
                for match in t["matches"]:
                    if match["id"] in seen:
                        continue
                    seen.add(match["id"])
                    out.append({**match, "_tournament": meta})
            m += 1
            if m > 12:
                y, m = y + 1, 1
        return out

    def team_fixtures(self, team_id: int, field: str = "all", tournament_id: str | int = "all") -> list[dict]:
        """Fixtures/results of a team (feed). field: home|away|all."""
        rows = []
        for f in (["home", "away"] if field == "all" else [field]):
            txt = self._feed(f"/teamsfeed/{team_id}/fixtures/", {"field": f, "tournamentId": tournament_id, "type": "fixture"},
                             referer=BASE + f"/teams/{team_id}/fixtures/x", accept="text/plain, */*; q=0.01")
            rows += self._parse(txt) or []
        return [self.label_row(r, FIXTURE_ROW) for r in rows]

    def incidents_summary(self, match_id: int) -> list[dict]:
        """Goals/cards summary rows for a match (used by fixture lists)."""
        rows = self._parse(self._feed(f"/matchesfeed/{match_id}/incidentssummary/", accept="text/plain, */*; q=0.01")) or []
        return [self.label_row(r, INCIDENT_ROW) for r in rows]

    # -------------------------------------------------------------- match
    def match_centre(self, match_id: int) -> dict:
        """The full Opta event stream + lineups + running stats for a match
        (``/matchesfeed/{id}/matchcentre2``).  Keys: playerIdNameDictionary,
        periodMinuteLimits, score/htScore/ftScore, home/away{teamId, name,
        managerName, formations, players[{playerId, shirtNo, position, stats}],
        stats, shotZones, incidentEvents}, events[...]."""
        return self._parse(self._feed(f"/matchesfeed/{match_id}/matchcentre2",
                                      referer=BASE + f"/matches/{match_id}/live/x"))

    def match_page(self, match_id: int, kind: str = "live") -> dict:
        """Embedded data of a match page.  ``kind``:
        live           -> matchCentreData (same as match_centre; works for finished games),
                          matchCentreEventTypeJson, formationIdNameMappings
        show           -> matchHeaderJson, homePlayers/awayPlayers, standings, forms6/forms3,
                          streaks*, previousMeetings, homeMatches/awayMatches
        preview        -> matchHeaderJson, players, previousmeetings summary
        teamstatistics -> home/awayF9StageStats, GoalTypeStat, TouchChannelsStat, Played
        matchreport    -> matchStats (per-player raw Opta stat lines), Live* stats
        betting        -> Home/AwayMatchResultBettingStats, GoalBetting(s)Stats
        playerstatistics / livestatistics -> ids only (data comes from feeds)
        """
        if kind not in MATCH_PAGES:
            raise ValueError(f"kind must be one of {MATCH_PAGES}")
        html = self._get_page(f"/matches/{match_id}/{kind}/x")
        p = page_params(html)
        out: dict[str, Any] = {"matchId": match_id, "kind": kind}
        for blk in ("args", "matchheader", "matchprediction", "previousmeetings"):
            if isinstance(p.get(blk), dict):
                out.update(p[blk])
        return out

    def match_player_stats(self, match_id: int, team_id: int, category: str = "summary",
                           subcategory: str = "all") -> dict:
        """Per-player stats for one team in one match (190+ columns).
        category: summary|offensive|defensive|passing"""
        return self._parse(self._feed("/statisticsfeed/1/getmatchcentreplayerstatistics",
                                      {"category": category, "subcategory": subcategory, "statsAccumulationType": 0,
                                       "isCurrent": "true", "teamIds": team_id, "matchId": match_id},
                                      referer=BASE + f"/matches/{match_id}/live/x"))

    def opta_match_stat(self, match_id: int, stage_id: int, team_id: int, type_: int) -> Any:
        """Team-in-match breakdowns (``/optamatchstatfeed/``). See OPTA_MATCH_STAT_TYPES."""
        return self._parse(self._feed("/optamatchstatfeed/", {"matchId": match_id, "stageId": stage_id,
                                                              "teamId": team_id, "type": type_},
                                      referer=BASE + f"/matches/{match_id}/matchreport/x",
                                      accept="text/plain, */*; q=0.01"))

    def predictions(self, match_id: int) -> dict:
        """User score predictions and MOTM votes."""
        return {"score": self._parse(self._feed("/predictions/1/scoresummary", {"matchId": match_id})),
                "motm": self._parse(self._feed("/predictions/1/motmlist", {"matchId": match_id}))}

    # ---------------------------------------------------- stats feeds
    def team_statistics(self, category: str = "summaryteam", subcategory: str = "all", *,
                        stage_id: Optional[int] = None, team_ids: Optional[Iterable[int] | int] = None,
                        tournament_options: Optional[str] = None, field: str = "Overall",
                        stats_accumulation_type: int = 0, sort_by: str = "Rating", sort_ascending: bool = False,
                        page: int = 1, number_of_teams: Optional[int] = None, is_current: bool = True,
                        against: Optional[bool] = None, inc_pens: Optional[bool] = None,
                        time_start: Optional[int] = None, time_end: Optional[int] = None) -> dict:
        """``/statisticsfeed/1/getteamstatistics``.  Either a stage (league table
        of stats) or team_ids (one team across its tournaments).

        category/subcategory pairs seen: summaryteam/all|defensive|offensive,
        xg-teamstats/summary, shots/zones|situations|accuracy|bodyparts,
        goals/zones|situations|bodyparts, tackles/success, interception/success,
        fouls/type, cards/type, offsides/type, clearances/success, blocks/type,
        saves/shotzone, dribbles/success, possession-loss/type, aerial/success,
        passes/length, key-passes/length, assists/type.
        field: Overall|Home|Away.  Response: {teamTableStats, paging, statColumns}."""
        if isinstance(team_ids, (list, tuple, set)):
            team_ids = ",".join(str(t) for t in team_ids)
        detailed = category not in ("summaryteam", "xg-teamstats")
        if detailed and time_start is None and time_end is None:
            time_start, time_end = 0, 5          # whole match (six 15-minute buckets)
        if category.startswith("xg"):
            inc_pens = True if inc_pens is None else inc_pens
            against = False if against is None else against
            sort_ascending_explicit = True
        else:
            sort_ascending_explicit = sort_ascending
        params = {"category": category, "subcategory": subcategory, "statsAccumulationType": stats_accumulation_type,
                  "field": field, "tournamentOptions": tournament_options, "timeOfTheGameStart": time_start,
                  "timeOfTheGameEnd": time_end, "teamIds": team_ids, "stageId": stage_id, "sortBy": sort_by,
                  "sortAscending": str(sort_ascending).lower() if sort_ascending_explicit else None, "page": page,
                  "numberOfTeamsToPick": number_of_teams, "isCurrent": str(is_current).lower(),
                  "against": None if against is None else str(against).lower(),
                  "incPens": None if inc_pens is None else str(inc_pens).lower()}
        return self._parse(self._feed("/statisticsfeed/1/getteamstatistics", params,
                                      referer=BASE + "/statistics/teams"))

    def player_statistics(self, category: str = "summary", subcategory: str = "all", *,
                          stage_id: Optional[int] = None, team_ids: Optional[Iterable[int] | int] = None,
                          player_id: Optional[int] = None, match_id: Optional[int] = None,
                          tournament_options: Optional[str] = None, field: str = "Overall",
                          stats_accumulation_type: int = 0, sort_by: str = "Rating", sort_ascending: bool = False,
                          page: int = 1, is_min_app: bool = False, include_zero_values: bool = True,
                          number_of_players: Optional[int] = None, is_current: bool = True,
                          position_options: Optional[str] = None, age_comparison_type: Optional[int] = None,
                          appearances_comparison_type: Optional[int] = None, time_start: Optional[int] = None,
                          time_end: Optional[int] = None, inc_pens: Optional[bool] = None,
                          nationality: Optional[str] = None) -> dict:
        """``/statisticsfeed/1/getplayerstatistics``.  Scope by stage (league
        player table), team_ids, player_id (career per season), or match_id.

        category/subcategory: summary/all|defensive|offensive|passing,
        xg-stats/summary, shots/zones, player-matches/summary|offensive|defensive|passing
        (per-match rows for a player; sort_by=MatchStartTime) - plus the same
        detailed categories as team_statistics.  Paginates via ``paging``."""
        if isinstance(team_ids, (list, tuple, set)):
            team_ids = ",".join(str(t) for t in team_ids)
        if category.startswith("xg") and inc_pens is None:
            inc_pens = True
        detailed = category not in ("summary", "xg-stats", "player-matches")
        if detailed:   # the "Detailed" tab sends these instead of `field`
            field = None
            position_options = position_options or "'FW','AML','AMC','AMR','ML','MC','MR','DMC','DL','DC','DR','GK','Sub'"
            age_comparison_type = 0 if age_comparison_type is None else age_comparison_type
            appearances_comparison_type = 0 if appearances_comparison_type is None else appearances_comparison_type
            if time_start is None and time_end is None:
                time_start, time_end = 0, 5
            is_min_app = None
        params = {"category": category, "subcategory": subcategory, "statsAccumulationType": stats_accumulation_type,
                  "isCurrent": str(is_current).lower(), "playerId": player_id, "teamIds": team_ids,
                  "matchId": match_id, "stageId": stage_id, "tournamentOptions": tournament_options,
                  "sortBy": sort_by, "sortAscending": str(sort_ascending).lower() if sort_ascending else None,
                  "ageComparisonType": age_comparison_type, "appearancesComparisonType": appearances_comparison_type,
                  "field": field, "nationality": nationality, "positionOptions": position_options,
                  "timeOfTheGameEnd": time_end, "timeOfTheGameStart": time_start,
                  "isMinApp": None if is_min_app is None else str(is_min_app).lower(), "page": page,
                  "includeZeroValues": str(include_zero_values).lower() if include_zero_values else None,
                  "numberOfPlayersToPick": number_of_players,
                  "incPens": None if inc_pens is None else str(inc_pens).lower()}
        return self._parse(self._feed("/statisticsfeed/1/getplayerstatistics", params,
                                      referer=BASE + "/statistics"))

    def player_statistics_all_pages(self, **kw) -> list[dict]:
        rows, page = [], 1
        while True:
            d = self.player_statistics(page=page, **kw)
            rows += d.get("playerTableStats", [])
            pg = d.get("paging") or {}
            if page >= (pg.get("totalPages") or 1):
                return rows
            page += 1

    def stage_stat(self, stage_id: int, team_id: int, type_: int, field: str = "overall", against: bool = False) -> Any:
        """Team-in-stage breakdown (``/stagestatfeed/``). See STAGE_STAT_TYPES."""
        return self._parse(self._feed("/stagestatfeed/", {"against": int(against), "field": FIELD_NUM[field],
                                                          "stageId": stage_id, "teamId": team_id, "type": type_},
                                      referer=BASE + f"/teams/{team_id}/statistics/x", accept="text/plain, */*; q=0.01"))

    def stage_teams_stat(self, stage_id: int, type_: int, field: str = "overall", against: bool = False) -> list:
        """Same breakdown for every team of a stage: [[teamId, name, regionId, [values]], ...]"""
        return self._parse(self._feed(f"/stagestatfeed/{stage_id}/stageteams/",
                                      {"against": int(against), "field": FIELD_NUM[field], "teamId": -1, "type": type_},
                                      referer=BASE + f"/regions/0/tournaments/0/seasons/0/stages/{stage_id}/teamstatistics/x",
                                      accept="text/plain, */*; q=0.01"))

    def stage_player_stat(self, stage_id: int, team_id: int, field: str = "overall", order_by: str = "Rating",
                          ascending: bool = False, player_id: int = -1) -> list[dict]:
        """Squad table for a team in a stage (``/stageplayerstatfeed/``): rows of
        Goals, Assists, passes, aerials, tackles, cards, Rating... per player."""
        return self._parse(self._feed("/stageplayerstatfeed/", {"field": FIELD_NUM[field], "isAscending": str(ascending).lower(),
                                                                "orderBy": order_by, "playerId": player_id,
                                                                "stageId": stage_id, "teamId": team_id},
                                      referer=BASE + f"/teams/{team_id}/show/x"))

    def betting_stat(self, stage_id: int, team_id: int, type_: int, field: str = "overall",
                     period: Optional[int] = None) -> Any:
        """``/bettingstatfeed/`` - see BETTING_STAT_TYPES."""
        return self._parse(self._feed("/bettingstatfeed/", {"field": FIELD_NUM[field], "period": period,
                                                            "stageId": stage_id, "teamId": team_id, "type": type_},
                                      referer=BASE + "/matches/0/betting/x", accept="text/plain, */*; q=0.01"))

    def form_tables(self, stats_type: int = 1, field: str = "Overall", filter_type: int = 1, period: Optional[str] = "six",
                    order: Optional[str] = "desc", stats_sub_type: Optional[str] = None) -> list:
        """Site-wide team form/streak tables (``/statisticsfeed/``, the
        /statistics/teams page).  See STATISTICS_FEED."""
        return self._parse(self._feed("/statisticsfeed/", {"field": field, "filterType": filter_type, "order": order,
                                                           "period": period, "statsSubType": stats_sub_type,
                                                           "statsType": stats_type},
                                      referer=BASE + "/statistics/teams", accept="text/plain, */*; q=0.01"))

    # ------------------------------------------------------------- teams
    def team_page(self, team_id: int) -> dict:
        """teams/{id}/show -> {teamId, stageId, stageName, tournaments, fixtureMatches,
        formations, bestElevenFormation, isOptaTeam, countries}"""
        return page_params(self._get_page(f"/teams/{team_id}/show/x")).get("args", {})

    def team_fixtures_page(self, team_id: int) -> list[dict]:
        p = page_params(self._get_page(f"/teams/{team_id}/fixtures/x")).get("args", {})
        return [self.label_row(r, FIXTURE_ROW) for r in p.get("fixtureMatches", [])]

    def team_archive(self, team_id: int, stage_id: Optional[int] = None) -> dict:
        """teams/{id}/archive[?stageId=] -> formations / best eleven for a past stage."""
        q = f"?stageId={stage_id}" if stage_id else ""
        html = self._get_page(f"/teams/{team_id}/archive/x{q}")
        out = page_params(html).get("args", {})
        out["stages"] = self._options(html, "stages")
        return out

    def team_statistics_page(self, team_id: int) -> dict:
        """teams/{id}/statistics -> {stageId, touchChannels, touchZones, matchesPlayed, teamStageGoals}"""
        return page_params(self._get_page(f"/teams/{team_id}/statistics/x")).get("args", {})

    def team_referee_stats(self, team_id: int, tournament_template_id: Optional[int] = None,
                           field: str = "Overall", time_interval: str = "Current",
                           offences_committed: Optional[str] = "By") -> dict:
        """``/refereesfeed/{teamId}/teamstatsbyreferee`` -> {statisticsByReferee: [...]}
        time_interval: Current|Alltime; offences_committed: By|Against"""
        return self._parse(self._feed(f"/refereesfeed/{team_id}/teamstatsbyreferee",
                                      {"fieldString": field, "timeInterval": time_interval,
                                       "tournamentTemplateId": tournament_template_id, "offencesCommitted": offences_committed},
                                      referer=BASE + f"/teams/{team_id}/refereestatistics/x"))

    # ----------------------------------------------------------- players
    def player_page(self, player_id: int) -> dict:
        """players/{id}/show -> {playerId, currentTeamId, tournaments[...]} + bio fields."""
        html = self._get_page(f"/players/{player_id}/show/x")
        out = page_params(html).get("args", {})
        out["bio"] = self._player_bio(html)
        return out

    @staticmethod
    def _player_bio(html: str) -> dict:
        bio = {}
        for m in re.finditer(r'<span class="info-label">([^<]+?):?\s*</span>(.*?)</div>', html, re.S):
            k = m.group(1).strip().rstrip(":")
            seg = m.group(2)
            v = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", seg)).strip()
            bio[k] = v
            tm = re.search(r'href="/teams/(\d+)/', seg)
            if tm:
                bio[k + "Id"] = int(tm.group(1))
            dm = re.search(r"<i>(\d{2}-\d{2}-\d{4})</i>", seg)
            if dm:
                bio["dateOfBirth"] = dm.group(1)
        return bio

    def player_history(self, player_id: int, subcategory: str = "all", field: str = "Overall") -> list[dict]:
        """Career history: one row per season/tournament (getplayerstatistics
        with isCurrent=false, sortBy=seasonId). subcategory: all|defensive|offensive|passing"""
        return self.player_statistics_all_pages(category="summary", subcategory=subcategory, player_id=player_id,
                                                is_current=False, sort_by="seasonId", field=field)

    def player_matches(self, player_id: int, subcategory: str = "summary", tournament_options: Optional[str] = None,
                       **kw) -> dict:
        """Per-match stat rows for a player (getplayerstatistics category=player-matches;
        the site passes tournamentOptions=<tournament template id>, e.g. '2' for EPL)."""
        return self.player_statistics("player-matches", subcategory, player_id=player_id,
                                      sort_by="matchStartTime", tournament_options=tournament_options, **kw)

    # ---------------------------------------------------------- referees
    def referee_page(self, referee_id: int) -> dict:
        return page_params(self._get_page(f"/referees/{referee_id}/show/x")).get("args", {}).get("refereeStats", {})

    def referee_stats_by_team(self, referee_id: int, field: str = "Overall", time_interval: str = "Current",
                              offences_committed: Optional[str] = "By") -> dict:
        return self._parse(self._feed(f"/refereesfeed/{referee_id}/statsbyteam",
                                      {"fieldString": field, "timeInterval": time_interval, "offencesCommitted": offences_committed},
                                      referer=BASE + f"/referees/{referee_id}/show/x"))

    def referee_stats_by_tournament(self, referee_id: int, field: str = "Overall", time_interval: str = "Current") -> dict:
        return self._parse(self._feed(f"/refereesfeed/{referee_id}/statsbytournament",
                                      {"fieldString": field, "timeInterval": time_interval},
                                      referer=BASE + f"/referees/{referee_id}/show/x"))

    def stage_referee_stats(self, stage_id: int, field: str = "Overall") -> dict:
        """All referees of a stage: ``/refereesfeed/{stageId}/tournamentstatsbyreferee``."""
        return self._parse(self._feed(f"/refereesfeed/{stage_id}/tournamentstatsbyreferee", {"fieldString": field},
                                      referer=BASE + f"/regions/0/tournaments/0/seasons/0/stages/{stage_id}/refereestatistics/x"))

    # ------------------------------------------------ stage page extras
    def stage_team_statistics_page(self, region_id: int, tournament_id: int, season_id: int, stage_id: int) -> dict:
        """regions/.../stages/{id}/teamstatistics -> {touchChannels, goalTypes, teamsPlayed} for every team."""
        return page_params(self._get_page(f"/regions/{region_id}/tournaments/{tournament_id}/seasons/{season_id}/stages/{stage_id}/teamstatistics/x")).get("args", {})

    def stage_player_statistics_page(self, region_id: int, tournament_id: int, season_id: int, stage_id: int) -> dict:
        """-> {playerAssistData (goal/assist combos), countries, tournamentStageType}"""
        return page_params(self._get_page(f"/regions/{region_id}/tournaments/{tournament_id}/seasons/{season_id}/stages/{stage_id}/playerstatistics/x")).get("args", {})

    # ------------------------------------------------------------ helpers
    @staticmethod
    def label_row(row: list, names: list[str]) -> dict:
        d = {n: (row[i] if i < len(row) else None) for i, n in enumerate(names)}
        if len(row) > len(names):
            d["_extra"] = row[len(names):]
        return d

    @staticmethod
    def label_standings(rows: list) -> list[dict]:
        out = []
        for r in rows:
            d = WhoScored.label_row(r, STANDINGS_ROW)
            if isinstance(d.get("matches"), list):
                d["matches"] = [WhoScored.label_row(m, STANDINGS_MATCH_ROW) for m in d["matches"]]
            out.append(d)
        return out

    @staticmethod
    def _html_table(html: str, tbody_id: str) -> list[dict]:
        m = re.search(r'<tbody[^>]*id="%s"[^>]*>(.*?)</tbody>' % re.escape(tbody_id), html, re.S)
        if not m:
            m = re.search(r"<tbody[^>]*>(.*?)</tbody>", html, re.S)
        if not m:
            return []
        rows = []
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(1), re.S):
            cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
            if cells:
                rows.append(cells)
        return rows

    # --------------------------------------------------------- bulk pull
    @staticmethod
    def stage_dir(root: str, meta: dict) -> Path:
        """``root/<regionCode>/<tournament>/<season>[/<stage>]`` from the stage
        metadata that every fixture carries as ``_tournament`` (e.g.
        ``data/gb-eng/premier-league/2025-2026``).  The stage level is only
        added when a tournament has several stages (stage name differs from
        the tournament name: Apertura/Clausura, group stage vs knockout, …)."""
        def slug(v):
            import unicodedata  # strip accents first: "Brasileirão" -> brasileirao, "División" -> division
            v = unicodedata.normalize("NFKD", str(v)).encode("ascii", "ignore").decode()
            return re.sub(r"[^a-z0-9]+", "-", v.lower()).strip("-") or "unknown"
        d = Path(root) / slug(meta.get("regionCode") or meta.get("regionId")) \
            / slug(meta.get("tournamentName") or meta.get("tournamentId")) \
            / slug(meta.get("seasonName") or meta.get("seasonId"))
        def main_stage(stage, tournament):
            # Older seasons name the single league stage differently from the tournament
            # ("1. Bundesliga" 2021/22, "Primera División" LaLiga 2015/16): still the main
            # stage, so no stage level.  Real sub-stages (play-offs, Apertura, groups) keep it.
            strip = lambda v: re.sub(r"^\d+[.\s-]*", "", slug(v))
            st, tn = slug(stage), slug(tournament)
            return st == tn or strip(stage) == tn or tn in MAIN_STAGE_ALIASES.get(st, ())
        if meta.get("stageName") and not main_stage(meta["stageName"], meta.get("tournamentName") or ""):
            d = d / slug(meta["stageName"])
        return d

    @staticmethod
    def _require(obj, what: str) -> dict:
        """Feeds answer a bare ``null`` (or an HTML error page) when something is off;
        never persist anything but the expected object."""
        if not isinstance(obj, dict):
            raise ValueError(f"{what} returned {obj!r}")
        return obj

    def dump_stage(self, stage_id: int, out_dir: str, region_id: Optional[int] = None,
                   tournament_id: Optional[int] = None, season_id: Optional[int] = None,
                   with_events: bool = True, with_player_stats: bool = True,
                   start: Optional[str] = None, end: Optional[str] = None) -> dict:
        """Pull everything for a stage into ``stage_dir(out_dir, meta)``:
        meta.json, fixtures.json, team/player season tables, summary.json and
        ``matches/`` with per-match matchcentre (events) + player stats."""
        fixtures = self.stage_fixtures(stage_id, start, end, region_id, tournament_id, season_id)
        if not fixtures:
            raise WhoScoredError(f"stage {stage_id}: no fixtures returned — nothing written (re-run; check the ids)")
        meta = fixtures[0]["_tournament"]
        out = self.stage_dir(out_dir, meta)
        out.mkdir(parents=True, exist_ok=True)
        (out / "meta.json").write_text(json.dumps(meta, indent=1))
        (out / "fixtures.json").write_text(json.dumps(fixtures, indent=1))
        summary = {"stageId": stage_id, "dir": str(out), "matches": len(fixtures), "events": 0, "player_stats": 0,
                   "no_data": [], "errors": []}
        for cat, sub in (("summaryteam", "all"), ("summaryteam", "offensive"), ("summaryteam", "defensive"),
                         ("xg-teamstats", "summary")):
            try:
                (out / f"teams_{cat}_{sub}.json").write_text(json.dumps(self.team_statistics(cat, sub, stage_id=stage_id), indent=1))
            except Exception as ex:
                summary["errors"].append(f"team_statistics {cat}/{sub}: {ex}")
        for sub in ("all", "offensive", "defensive", "passing"):
            try:
                rows = self.player_statistics_all_pages(category="summary", subcategory=sub, stage_id=stage_id)
                (out / f"players_summary_{sub}.json").write_text(json.dumps(rows, indent=1))
            except Exception as ex:
                summary["errors"].append(f"player_statistics summary/{sub}: {ex}")
        mdir = out / "matches"
        mdir.mkdir(exist_ok=True)
        for f in fixtures:
            if f.get("status") != 6:
                continue
            mid = f["id"]
            try:
                if with_events:
                    p = mdir / f"{mid}_matchcentre.json"
                    if not p.exists():
                        try:
                            mc = self.match_centre(mid)
                        except WhoScoredError as ex:
                            # Second no-data signature (Belgium 2021/22 1547045): every feed for the
                            # match redirects to /404.html even with a fresh token, and the live page
                            # embeds no matchCentreData at all. Confirm via the page before giving up.
                            if "(html body)" not in str(ex) or self.match_page(mid, "live").get("matchCentreData") is not None:
                                raise
                            mc = None
                        if mc is None:
                            # WhoScored has no data for this match (3 of 380 in PL 2021/22): the
                            # feed and the match pages all answer a bare ``null``, persistently.
                            # Nothing in the fixture row predicts it. Record it, write nothing.
                            summary["no_data"].append(mid)
                            log.warning("match %s: no match data on WhoScored (feed returned null or 404), skipping", mid)
                            continue
                        p.write_text(json.dumps(self._require(mc, "matchcentre2")))
                    summary["events"] += 1
                if with_player_stats:
                    for tid in (f["homeTeamId"], f["awayTeamId"]):
                        p = mdir / f"{mid}_{tid}_players.json"
                        if not p.exists():
                            p.write_text(json.dumps(self._require(self.match_player_stats(mid, tid), "player stats")))
                    summary["player_stats"] += 1
            except Exception as ex:
                summary["errors"].append(f"match {mid}: {ex}")
                log.error("match %s: %s", mid, ex)
        (out / "summary.json").write_text(json.dumps(summary, indent=1))
        return summary


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def _out(obj, args):
    s = json.dumps(obj, indent=None if args.compact else 1, ensure_ascii=False, default=str)
    if args.out:
        Path(args.out).write_text(s, encoding="utf-8")
        print(f"wrote {args.out} ({len(s)} bytes)")
    else:
        print(s)


def main(argv=None):
    ap = argparse.ArgumentParser(description="WhoScored web-API client")
    ap.add_argument("--har", help="replay responses from this HAR instead of the live site")
    ap.add_argument("--cache", default="cache", help="cache dir ('' to disable)")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--out", "-o", help="write JSON to file")
    ap.add_argument("--compact", action="store_true")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("regions", help="all regions and tournaments")
    p = sub.add_parser("tournament", help="tournament page: seasons, stages, tables"); p.add_argument("region", type=int); p.add_argument("tournament", type=int); p.add_argument("--season", type=int); p.add_argument("--stage", type=int)
    p = sub.add_parser("livescores"); p.add_argument("date", help="YYYY-MM-DD")
    p = sub.add_parser("stage-fixtures"); p.add_argument("stage", type=int); p.add_argument("--from", dest="start", help="YYYY-MM"); p.add_argument("--to", dest="end", help="YYYY-MM")
    p = sub.add_parser("team-fixtures"); p.add_argument("team", type=int); p.add_argument("--field", default="all")
    p = sub.add_parser("match", help="match centre (events)"); p.add_argument("match", type=int)
    p = sub.add_parser("match-page"); p.add_argument("match", type=int); p.add_argument("kind", choices=MATCH_PAGES)
    p = sub.add_parser("match-players"); p.add_argument("match", type=int); p.add_argument("team", type=int); p.add_argument("--category", default="summary")
    p = sub.add_parser("opta-stat"); p.add_argument("match", type=int); p.add_argument("stage", type=int); p.add_argument("team", type=int); p.add_argument("type", type=int)
    p = sub.add_parser("team-stats"); p.add_argument("--stage", type=int); p.add_argument("--teams"); p.add_argument("--category", default="summaryteam"); p.add_argument("--subcategory", default="all"); p.add_argument("--field", default="Overall")
    p = sub.add_parser("player-stats"); p.add_argument("--stage", type=int); p.add_argument("--teams"); p.add_argument("--player", type=int); p.add_argument("--match", type=int); p.add_argument("--category", default="summary"); p.add_argument("--subcategory", default="all"); p.add_argument("--field", default="Overall"); p.add_argument("--all-pages", action="store_true")
    p = sub.add_parser("stage-stat"); p.add_argument("stage", type=int); p.add_argument("team", type=int); p.add_argument("type", type=int); p.add_argument("--field", default="overall"); p.add_argument("--against", action="store_true")
    p = sub.add_parser("stage-teams-stat"); p.add_argument("stage", type=int); p.add_argument("type", type=int); p.add_argument("--field", default="overall"); p.add_argument("--against", action="store_true")
    p = sub.add_parser("squad"); p.add_argument("stage", type=int); p.add_argument("team", type=int)
    p = sub.add_parser("team"); p.add_argument("team", type=int)
    p = sub.add_parser("team-archive"); p.add_argument("team", type=int); p.add_argument("--stage", type=int)
    p = sub.add_parser("player"); p.add_argument("player", type=int)
    p = sub.add_parser("player-history"); p.add_argument("player", type=int)
    p = sub.add_parser("player-matches"); p.add_argument("player", type=int); p.add_argument("--subcategory", default="summary")
    p = sub.add_parser("referee"); p.add_argument("referee", type=int)
    p = sub.add_parser("stage-referees"); p.add_argument("stage", type=int)
    p = sub.add_parser("form"); p.add_argument("--stats-type", type=int, default=1); p.add_argument("--period", default="six"); p.add_argument("--field", default="Overall"); p.add_argument("--sub-type")
    p = sub.add_parser("dump-stage", help="bulk: fixtures + events + player stats"); p.add_argument("stage", type=int); p.add_argument("--dir", default="data"); p.add_argument("--from", dest="start"); p.add_argument("--to", dest="end"); p.add_argument("--region", type=int); p.add_argument("--tournament", type=int); p.add_argument("--season", type=int); p.add_argument("--no-events", action="store_true"); p.add_argument("--no-player-stats", action="store_true")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    ws = WhoScored(transport=HarReplay(args.har) if args.har else None,
                   cache_dir=None if (args.no_cache or not args.cache) else args.cache)
    c = args.cmd
    if c == "regions": _out(ws.regions(), args)
    elif c == "tournament": _out(ws.tournament_page((args.region, args.tournament), args.season, args.stage), args)
    elif c == "livescores": _out(ws.livescores(args.date), args)
    elif c == "stage-fixtures": _out(ws.stage_fixtures(args.stage, args.start, args.end), args)
    elif c == "team-fixtures": _out(ws.team_fixtures(args.team, args.field), args)
    elif c == "match": _out(ws.match_centre(args.match), args)
    elif c == "match-page": _out(ws.match_page(args.match, args.kind), args)
    elif c == "match-players": _out(ws.match_player_stats(args.match, args.team, args.category), args)
    elif c == "opta-stat": _out(ws.opta_match_stat(args.match, args.stage, args.team, args.type), args)
    elif c == "team-stats": _out(ws.team_statistics(args.category, args.subcategory, stage_id=args.stage, team_ids=args.teams, field=args.field), args)
    elif c == "player-stats":
        kw = dict(category=args.category, subcategory=args.subcategory, stage_id=args.stage, team_ids=args.teams, player_id=args.player, match_id=args.match, field=args.field)
        _out(ws.player_statistics_all_pages(**kw) if args.all_pages else ws.player_statistics(**kw), args)
    elif c == "stage-stat": _out(ws.stage_stat(args.stage, args.team, args.type, args.field, args.against), args)
    elif c == "stage-teams-stat": _out(ws.stage_teams_stat(args.stage, args.type, args.field, args.against), args)
    elif c == "squad": _out(ws.stage_player_stat(args.stage, args.team), args)
    elif c == "team": _out(ws.team_page(args.team), args)
    elif c == "team-archive": _out(ws.team_archive(args.team, args.stage), args)
    elif c == "player": _out(ws.player_page(args.player), args)
    elif c == "player-history": _out(ws.player_history(args.player), args)
    elif c == "player-matches": _out(ws.player_matches(args.player, args.subcategory), args)
    elif c == "referee": _out(ws.referee_page(args.referee), args)
    elif c == "stage-referees": _out(ws.stage_referee_stats(args.stage), args)
    elif c == "form": _out(ws.form_tables(args.stats_type, args.field, period=args.period, stats_sub_type=args.sub_type), args)
    elif c == "dump-stage":
        _out(ws.dump_stage(args.stage, args.dir, args.region, args.tournament, args.season,
                           not args.no_events, not args.no_player_stats, args.start, args.end), args)


if __name__ == "__main__":
    main()
