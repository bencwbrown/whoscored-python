"""Shared helpers for batch_status.py and wrapup_batch.py: batch lists, the logs that
run_batch.sh / verify_batch.sh write, stage folders, and failure classification.

A batch list ``batches/<name>.txt`` has one run per line, ``stage region tournament season
label``, with ``#`` comments. run_batch.sh writes ``batches/<name>.log`` ("=== <time> start
<label> (stage N)" / "=== <time> done <label> exit=N") and one ``run-<label>.log`` per run
in the project root; verify_batch.sh writes ``batches/<name>-verify.log`` (a "<label>
exit=N warnings=W errors=E" line, then check_dump.py's OK/BAD line for that stage).
"""
from __future__ import annotations

import datetime as dt
import glob
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent

CHECK_RE = re.compile(
    r"^(OK|BAD)\s+(\S+)\s+fixtures=(\d+) finished=(\d+) matchcentre=(\d+)(?: \(\+(\d+) no-data\))? "
    r"player_rows=(\d+) events=(\d+) \(min (\d+), median (\d+)\) (\d+) MB$")
NO_DIR_RE = re.compile(r"^BAD\s+no season dir found for stage (\d+) \((\S+)\)")
EXIT_RE = re.compile(r"^(\S+) (\S+) exit=(\d+) warnings=(\d+) errors=(\d+)$")
BATCH_RE = re.compile(r"^=== (\S+) (start|done) (\S+)(?: \(stage (\d+)\)| exit=(\d+))?")
# Failures that a plain re-run fixes: WhoScored's origin answering 5xx after all back-offs,
# or a fixtures page / month feed that came back empty (HTTP 200, no data) for a moment.
FIVEXX_RE = re.compile(r"-> 5\d\d( \(html body\))?$")
TRANSIENT_TB_RE = re.compile(r"^WhoScoredError: (feed failed: .* -> 5\d\d( \(html body\))?"
                             r"|stage \d+: (no fixtures returned|fixtures page has no calendar).*)$")


def batch_name(list_path: str | Path) -> str:
    return Path(list_path).stem


def read_list(list_path: str | Path) -> list[dict]:
    """Runs of a batch list, in order: {stage, region, tournament, season, label}."""
    runs = []
    for line in Path(list_path).read_text(encoding="utf-8").splitlines():
        f = line.split("#", 1)[0].split()
        if len(f) == 5:
            runs.append(dict(stage=int(f[0]), region=int(f[1]), tournament=int(f[2]), season=int(f[3]), label=f[4]))
    return runs


def read_batch_log(path: Path) -> dict:
    """label -> {start, done, exit} from batches/<name>.log (datetimes; exit may be None)."""
    out: dict[str, dict] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        m = BATCH_RE.match(line)
        if not m:
            continue
        t, kind, label = dt.datetime.fromisoformat(m.group(1)), m.group(2), m.group(3)
        rec = out.setdefault(label, {})
        if kind == "start":
            rec.update(start=t, done=None, exit=None)
        else:
            rec.update(done=t, exit=int(m.group(5)) if m.group(5) is not None else None)
    return out


def read_verify_log(path: Path) -> dict:
    """label -> {status: OK|BAD, dir, numbers…, missing_lines} from batches/<name>-verify.log;
    the last result per label wins."""
    out: dict[str, dict] = {}
    if not path.exists():
        return out
    label = None
    for line in path.read_text(encoding="utf-8").splitlines():
        m = EXIT_RE.match(line)
        if m:
            label = m.group(2)
            out[label] = dict(exit_text=int(m.group(3)), warnings=int(m.group(4)), errors=int(m.group(5)))
            continue
        m = NO_DIR_RE.match(line)
        if m:
            out.setdefault(m.group(2), {}).update(status="BAD", dir=None, no_dir=True)
            continue
        m = CHECK_RE.match(line)
        if m and label:
            g = [int(x) if x is not None and x.isdigit() else x for x in m.groups()]
            out[label].update(status=g[0], dir=m.group(2), fixtures=g[2], finished=g[3], matchcentre=g[4],
                              no_data=g[5] or 0, player_rows=g[6], events=g[7], min_events=g[8],
                              median_events=g[9], mb=g[10], no_dir=False)
            continue
        if label and line.startswith("    ") and label in out:
            out[label].setdefault("detail", []).append(line.strip())
    return out


def stage_dirs() -> dict[int, Path]:
    """stageId -> the folder whose meta.json carries it (relative to the project root)."""
    dirs = {}
    for mp in glob.glob(str(ROOT / "data/*/*/*/meta.json")) + glob.glob(str(ROOT / "data/*/*/*/*/meta.json")):
        dirs[json.loads(Path(mp).read_text())["stageId"]] = Path(mp).parent.relative_to(ROOT)
    return dirs


def run_log(label: str) -> Path | None:
    """run-<label>.log in the project root, where it stays until wrapup_batch.py files it
    into the stage folder (after that the cause of a failure is no longer looked up)."""
    p = ROOT / f"run-{label}.log"
    return p if p.exists() else None


def classify(log: Path | None) -> tuple[str, list[str]]:
    """('transient' | 'other' | 'unknown', failure lines) for a run log. 'transient' means every
    failure is a 5xx after all back-offs or an empty fixtures/calendar response: re-run it."""
    if log is None or not log.exists():
        return "unknown", ["run log already filed into the stage folder (or missing)"]
    text = log.read_text(encoding="utf-8", errors="replace").splitlines()
    errs = [l.rstrip() for l in text if l.startswith("ERROR")]
    tbs = [l.rstrip() for l in text if l.startswith("WhoScoredError:")]
    crashed = any(l.startswith("Traceback") for l in text)
    fails = errs + tbs
    if crashed and not tbs:
        return "other", [l for l in text if l.strip()][-3:]
    if not fails:
        return "other", ["check failed but the run log shows no ERROR line (corrupt or truncated file?)"]
    if all(TRANSIENT_TB_RE.match(l) for l in tbs) and all(FIVEXX_RE.search(l) for l in errs):
        return "transient", fails
    return "other", fails
