#!/usr/bin/env python3
"""State helper for /rank: select candidates and write results back.

/rank reads the whole of seen_jobs.json into the model's context to filter it
by eye (Step 1), then re-emits the whole file to record scores (Step 4). That
cost is paid on every run regardless of how many jobs are actually scored, and
it grows for the life of the workspace, since seen_jobs.json is append-only by
design and most stored entries are `skipped`.

This moves the state-file traffic into code. Three subcommands:

  candidates   select the eligible entries for this run and project only the
               fields a scoring agent needs
  sweep        rule 6's expiry pass over entries this run did not re-score -
               a stored-date comparison, no fetch, no agent
  apply        write scoring results back to seen_jobs.json and print the
               ranked/vetoed/expired rows Step 5's report is built from

Selection and projection follow Step 1's existing rules exactly (status
filter, tracker exclusion, focus filter, `--limit`/`--all`); the write-back
follows Step 4's existing rules exactly (the `location` -> `location_verdict`
legacy migration, the deadline null-is-not-a-correction rule, verbatim
strengths/gaps persistence, idempotent skip of already-ranked entries); the
sweep follows rule 6 exactly (defensive date parsing, an absent deadline left
alone, `--all` making a retired entry revivable).

The eligibility gates (education, demonstrated experience, seniority, driving,
location, language) and the ranking adjustments of 04-job-evaluation.md ride on
the same write-back: the scoring agent returns the gate verdicts and the NAMES
of the adjustments it found, and `apply` persists the gates, resolves each name
to its number (config/plus.json ranking.adjustments over the built-in defaults),
caps the final score and files vetoed and held entries apart from the ranking.
Absent gate fields are simply not written, so results from a scoring agent that
knows nothing about them behave exactly as before.

Nothing here fetches a posting or judges a fit. Scoring stays with the model;
this only removes the state file from the conversation.

Usage:
  python3 tools/rank_state.py candidates [--all] [--focus TEXT] [--limit N]
  python3 tools/rank_state.py sweep [--write] [--exclude KEY,KEY]
  python3 tools/rank_state.py apply --results results.json [--dry-run] [--config config/plus.json]

Both subcommands print JSON on stdout. Exit 0 on success, 1 on a usage or
state error, or on `apply` when any result could not be written.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import unicodedata
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "job_scraper" / "seen_jobs.json"
TRACKER = ROOT / "job_search_tracker.csv"
CONFIG = ROOT / "config" / "plus.json"

# 04-job-evaluation.md
WEIGHTS = {"technical": 0.30, "experience": 0.25, "behavioral": 0.15, "career": 0.30}
BANDS = ((75, "Strong Fit"), (60, "Good Fit"), (45, "Moderate Fit"), (30, "Weak Fit"), (0, "Poor Fit"))

# 04-job-evaluation.md "Ranking adjustments". These are the defaults of
# config/plus.example.json ranking.adjustments (tests/test_plus_ranking.py keeps
# the two in sync); config/plus.json overrides them value by value.
ADJUSTMENT_DEFAULTS = {
    "level_match": 3,
    "junior_bonus": 4,
    "seniority_flag_penalty": -5,
    "contract_foreign_currency": 3,
    "salary_inside_target": 2,
    "proximity_corridor": 8,
    "fresh_posting_bonus": 2,
    "stale_posting_days": 10,
    "stale_posting_penalty": -5,
    "many_applicants_threshold": 200,
    "many_applicants_penalty": -2,
    "aggregator_only_penalty": -3,
    "missing_core_tool_penalty": -5,
    "missing_core_tool_cap": -10,
    "score_cap": 100,
}
# Entries of the table above that parameterize a rule instead of being one.
ADJUSTMENT_PARAMS = ("stale_posting_days", "many_applicants_threshold", "missing_core_tool_cap", "score_cap")

GATE_VALUES = ("PASS", "FAIL", "FLAG")
# A FAIL on one of these gates takes the entry out of the pipeline: status
# `skipped`, this verdict, no actionable score. A location or language FAIL keeps
# its stored score and is only vetoed in the report (the original behavior).
EXCLUSION_VERDICTS = {
    "education": "Excluded - degree required",
    "experience_evidence": "Excluded - core experience missing",
    "seniority": "Excluded - seniority",
    "cnh": "Excluded - driving license",
}
HOLD_VERDICT = "Hold - eligibility unverified"
LIST_CAP = 10

DEFAULT_LIMIT = 10
URGENT_DAYS = 7
ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def load_state(path: Path) -> tuple[dict, dict]:
    """Return (document, seen-map). The map is mutated in place by callers."""
    if not path.is_file():
        sys.exit(f"{path} not found - run /scrape first")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        sys.exit(f"{path} is not valid JSON: {exc}")
    seen = doc.get("seen") if isinstance(doc, dict) and "seen" in doc else doc
    if not isinstance(seen, dict):
        sys.exit(f"{path}: expected an object of job entries")
    return doc, seen


def save_state(path: Path, doc: dict) -> None:
    """Atomic replace: a half-written seen_jobs.json loses the scrape history."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".seen_jobs.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def parse_iso(value) -> date | None:
    """Rule 6's defensive-parse rule: anything that is not YYYY-MM-DD is treated
    exactly like an absent value - never compared, never guessed at."""
    if not isinstance(value, str) or not ISO.match(value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def norm(text) -> str:
    """Ignore case and separators without discarding non-Latin identity."""
    text = unicodedata.normalize("NFC", str(text or "").casefold())
    # Combining marks can distinguish names even after NFC (e.g. Indic vowels).
    return "".join(
        char for char in text
        if char.isalnum() or unicodedata.category(char).startswith("M")
    )


def tracker_pairs(path: Path) -> set[tuple[str, str]]:
    """company+role pairs already in the tracker - out of scope for ranking."""
    if not path.is_file():
        return set()
    import csv

    pairs = set()
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            company, role = norm(row.get("company")), norm(row.get("role"))
            if company:
                pairs.add((company, role))
    return pairs


def entry_location_verdict(entry: dict) -> str | None:
    """location_verdict, falling back to a legacy verdict stored under `location`
    (Step 4: "an entry ranked before this rename may carry a legacy PASS/FAIL/
    FLAG string in `location`")."""
    verdict = entry.get("location_verdict")
    if verdict:
        return verdict
    legacy = entry.get("location")
    return legacy if legacy in ("PASS", "FAIL", "FLAG") else None


def cmd_candidates(args) -> int:
    _, seen = load_state(args.state)
    excluded = tracker_pairs(args.tracker)

    selected, skipped_tracker = [], 0
    for key, entry in seen.items():
        status = entry.get("status")
        if args.all:
            if status == "skipped":
                continue
        elif status != "new":
            continue
        if (norm(entry.get("company")), norm(entry.get("title"))) in excluded:
            skipped_tracker += 1
            continue
        if args.focus:
            haystack = " ".join(
                [str(entry.get("title") or ""), str(entry.get("company") or "")]
                + [str(b) for b in entry.get("strengths") or []]
                + [str(b) for b in entry.get("gaps") or []]
            ).lower()
            if args.focus.lower() not in haystack:
                continue
        selected.append(
            {
                "key": key,
                "title": entry.get("title"),
                "company": entry.get("company"),
                "url": entry.get("url"),
                "portal": entry.get("portal"),
                "deadline": entry.get("deadline"),
                "posted_date": entry.get("posted_date"),
            }
        )

    eligible = len(selected)
    if args.limit > 0:
        selected = selected[: args.limit]
    print(
        json.dumps(
            {
                "eligible": eligible,
                "selected": selected,
                "deferred": max(0, eligible - len(selected)),
                "excluded_by_tracker": skipped_tracker,
                "total_entries": len(seen),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def cmd_sweep(args) -> int:
    doc, seen = load_state(args.state)
    today = args.today
    exclude = {k for k in (args.exclude or "").split(",") if k}

    expired, closing, unparseable, checked = [], [], [], 0
    for key, entry in seen.items():
        if entry.get("status") != "ranked" or key in exclude:
            continue
        checked += 1
        raw = entry.get("deadline")
        if raw in (None, ""):
            continue
        parsed = parse_iso(raw)
        if parsed is None:
            unparseable.append({"key": key, "portal": entry.get("portal"), "deadline": raw})
            continue
        row = {
            "key": key,
            "title": entry.get("title"),
            "company": entry.get("company"),
            "url": entry.get("url"),
            "deadline": raw,
        }
        if parsed < today:
            expired.append(row)
        elif (parsed - today).days <= URGENT_DAYS:
            closing.append(row)

    if args.write and expired:
        for row in expired:
            seen[row["key"]]["status"] = "expired"
        save_state(args.state, doc)

    print(
        json.dumps(
            {
                "swept": checked,
                "newly_expired": expired,
                "closing_soon": sorted(closing, key=lambda r: r["deadline"]),
                "unparseable_deadlines": unparseable,
                "written": bool(args.write and expired),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def overall_score(scores: dict) -> int:
    total = 0.0
    for dim, weight in WEIGHTS.items():
        value = scores.get(dim)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"missing or non-numeric score '{dim}'")
        if not 0 <= value <= 100:
            raise ValueError(f"score '{dim}' must be finite and between 0 and 100")
        total += float(value) * weight
    return int(total + 0.5)


def band(score: int) -> str:
    for floor, name in BANDS:
        if score >= floor:
            return name
    return "Poor Fit"


def load_adjustments(path: Path) -> dict:
    """The adjustment table: built-in defaults, overridden value by value by
    config/plus.json ranking.adjustments when that file exists. Only numeric
    values of known keys count, so a typo in the config can never invent a rule."""
    table = dict(ADJUSTMENT_DEFAULTS)
    if not path.is_file():
        return table
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        sys.exit(f"{path} is not valid JSON: {exc}")
    ranking = config.get("ranking") if isinstance(config, dict) else None
    override = ranking.get("adjustments") if isinstance(ranking, dict) else None
    for key, value in (override or {}).items():
        if key in table and isinstance(value, (int, float)) and not isinstance(value, bool):
            table[key] = value
    return table


def adjustment_total(names, table: dict) -> tuple[float, list[str]]:
    """Resolve the adjustment NAMES a scoring agent reported to one number.

    Each adjustment counts once, except `missing_core_tool_penalty`, which counts
    once per missing tool and is floored at `missing_core_tool_cap` in total."""
    if names in (None, []):
        return 0, []
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise ValueError("adjustments must be a list of adjustment names")
    known = [key for key in table if key not in ADJUSTMENT_PARAMS]
    unknown = sorted({n for n in names if n not in known})
    if unknown:
        raise ValueError(f"unknown adjustment(s): {', '.join(unknown)} (known: {', '.join(known)})")
    if "fresh_posting_bonus" in names and "stale_posting_penalty" in names:
        raise ValueError("fresh_posting_bonus and stale_posting_penalty never apply together")
    applied = list(dict.fromkeys(names))
    total = 0
    for name in applied:
        if name == "missing_core_tool_penalty":
            total += max(table[name] * names.count(name), table["missing_core_tool_cap"])
        else:
            total += table[name]
    return total, applied


def gate_value(raw, label: str) -> str:
    value = raw.strip().upper() if isinstance(raw, str) else None
    if value not in GATE_VALUES:
        raise ValueError(f"{label} must be PASS, FAIL or FLAG")
    return value


def parse_gates(result: dict) -> dict:
    """Validated gate fields of one scoring result, keyed as they are persisted.

    Absent gates are absent from the return value: nothing is invented, and an
    entry never half-writes because this runs before any mutation."""
    out = {}
    education = result.get("education")
    if education is not None:
        if not isinstance(education, dict):
            raise ValueError("education must be an object with a gate")
        out["education_gate"] = gate_value(education.get("gate"), "education.gate")
        if education.get("reason"):
            out["education_gate_reason"] = str(education["reason"])
    experience = result.get("experience_evidence")
    if experience is not None:
        if not isinstance(experience, dict):
            raise ValueError("experience_evidence must be an object with a gate")
        out["experience_evidence_gate"] = gate_value(experience.get("gate"), "experience_evidence.gate")
        coverage = experience.get("coverage_pct")
        if coverage is not None:
            if isinstance(coverage, bool) or not isinstance(coverage, (int, float)) or not 0 <= coverage <= 100:
                raise ValueError("experience_evidence.coverage_pct must be a number between 0 and 100")
            out["experience_coverage_pct"] = coverage
        for source, target in (("matched_core", "experience_matched_core"), ("unmatched_core", "experience_unmatched_core")):
            if isinstance(experience.get(source), list):
                out[target] = [str(b) for b in experience[source]][:LIST_CAP]
        if experience.get("reason"):
            out["experience_evidence_reason"] = str(experience["reason"])
    for key in ("seniority_gate", "cnh_gate"):
        if result.get(key) is not None:
            out[key] = gate_value(result[key], key)
    return out


def cmd_apply(args) -> int:
    doc, seen = load_state(args.state)
    today = args.today
    try:
        results = json.loads(Path(args.results).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"cannot read results file {args.results}: {exc}")
    if isinstance(results, dict):
        results = results.get("results", [])
    if not isinstance(results, list):
        sys.exit("results file must be a JSON array of scoring objects")

    table = None  # config/plus.json is only read when a result actually names an adjustment
    rows, expired, errors = [], [], []
    for result in results:
        key = result.get("key")
        entry = seen.get(key)
        if entry is None:
            errors.append({"key": key, "error": "no such key in seen_jobs.json"})
            continue

        if result.get("status") == "expired":
            entry["status"] = "expired"
            expired.append(
                {"key": key, "title": entry.get("title"), "company": entry.get("company"), "url": entry.get("url")}
            )
            continue

        if table is None and result.get("adjustments"):
            table = load_adjustments(args.config)
        try:
            weighted = overall_score(result.get("scores") or {})
            gates = parse_gates(result)
            bump, adjustments = adjustment_total(result.get("adjustments"), table)
            loc_raw = result.get("location_verdict") or result.get("location_gate")
            location = gate_value(loc_raw, "location_verdict") if loc_raw else None
            language = gate_value(result["language_gate"], "language_gate") if result.get("language_gate") else None
        except ValueError as exc:
            errors.append({"key": key, "error": str(exc)})
            continue
        score = weighted
        if adjustments:
            score = int(min(table["score_cap"], max(0, weighted + bump)) + 0.5)

        legacy = entry_location_verdict(entry)
        if entry.get("location") in ("PASS", "FAIL", "FLAG"):
            entry.pop("location", None)  # legacy verdict, never a place
        entry["status"] = "ranked"
        entry["rank_score"] = score
        entry["rank_verdict"] = band(score)
        entry["rank_date"] = today.isoformat()
        entry["location_verdict"] = location or legacy or "PASS"
        entry["location_gate"] = entry["location_verdict"]  # the name /apply-x4 and the plus scripts read
        entry["language_gate"] = language or "PASS"
        if entry["language_gate"] == "PASS":
            entry.pop("language_note", None)
        else:
            entry["language_note"] = result.get("language_note")
        for group, stale in (
            ("education", ("education_gate_reason",)),
            ("experience_evidence", ("experience_coverage_pct", "experience_matched_core",
                                     "experience_unmatched_core", "experience_evidence_reason")),
        ):
            if result.get(group) is not None:  # a fresh gate replaces its old detail, never mixes with it
                for field in stale:
                    entry.pop(field, None)
        entry.update(gates)
        for field in ("rank_weighted", "rank_adjustments", "rank_adjustment_total"):
            entry.pop(field, None)
        if adjustments:
            entry["rank_weighted"] = weighted
            entry["rank_adjustments"] = adjustments
            entry["rank_adjustment_total"] = bump
        gate_state = {
            "education": entry.get("education_gate"),
            "experience_evidence": entry.get("experience_evidence_gate"),
            "seniority": entry.get("seniority_gate"),
            "cnh": entry.get("cnh_gate"),
            "location": entry["location_verdict"],
            "language": entry["language_gate"],
        }
        gate_fails = [name for name, value in gate_state.items() if value == "FAIL"]
        held = not gate_fails and "FLAG" in (gate_state["education"], gate_state["experience_evidence"])
        excluded = next((EXCLUSION_VERDICTS[name] for name in EXCLUSION_VERDICTS if name in gate_fails), None)
        if excluded:
            entry["status"] = "skipped"
            entry["rank_verdict"] = excluded
            for field in ("rank_score", "rank_weighted", "rank_adjustments", "rank_adjustment_total"):
                entry.pop(field, None)
        elif held:
            entry["status"] = "held"
            entry["rank_verdict"] = HOLD_VERDICT
        # Absence is not a correction: a fetch that degraded to a listing page
        # returns no deadline, and blanking a stored one would erase a real
        # date and make the entry immortal to rule 6's sweep.
        if result.get("deadline"):
            entry["deadline"] = result["deadline"]
        for field in ("strengths", "gaps"):
            value = result.get(field)
            if isinstance(value, list):
                entry[field] = [str(b) for b in value][:3]

        parsed = parse_iso(entry.get("deadline"))
        rows.append(
            {
                "key": key,
                "title": entry.get("title"),
                "company": entry.get("company"),
                "location": entry.get("location"),
                "url": entry.get("url"),
                "score": score,
                "verdict": entry["rank_verdict"],
                "location_verdict": entry["location_verdict"],
                "language_gate": entry["language_gate"],
                "language_note": entry.get("language_note"),
                "gates": gate_state,
                "gate_fails": gate_fails,
                "held": held,
                "weighted": weighted,
                "adjustments": adjustments,
                "deadline": entry.get("deadline"),
                "posted_date": entry.get("posted_date"),
                "urgent": bool(parsed and today <= parsed <= today + timedelta(days=URGENT_DAYS)),
                "strengths": entry.get("strengths", []),
                "gaps": entry.get("gaps", []),
            }
        )

    if not args.dry_run:
        save_state(args.state, doc)

    rows.sort(key=lambda r: (r["score"], r["urgent"]), reverse=True)
    vetoed = [r for r in rows if r["gate_fails"]]
    on_hold = [r for r in rows if r["held"]]
    ranked = [r for r in rows if not r["gate_fails"] and not r["held"]]
    print(
        json.dumps(
            {
                "ranked": ranked,
                "vetoed": vetoed,
                "held": on_hold,
                "expired": expired,
                "errors": errors,
                "written": not args.dry_run,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 1 if errors else 0


def _force_utf8_output() -> None:
    """Write UTF-8 whatever the host's default encoding is.

    A piped stdout on Windows defaults to the ANSI code page (cp1252 on most
    Western installs), so printing a company, title or file name outside it
    raised UnicodeEncodeError before the workflow saw any output.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)  # absent on a StringIO under test
        if reconfigure:
            reconfigure(encoding="utf-8")


def main() -> int:
    _force_utf8_output()
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--state", type=Path, default=STATE)
    common.add_argument("--today", type=date.fromisoformat, default=date.today())

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)

    cand = sub.add_parser("candidates", parents=[common], help="select the entries to score")
    cand.add_argument("--tracker", type=Path, default=TRACKER)
    cand.add_argument("--all", action="store_true", help="include every non-skipped status")
    cand.add_argument("--focus", help="substring filter over title, company and stored fit notes")
    cand.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="0 for no cap")
    cand.set_defaults(func=cmd_candidates)

    sweep = sub.add_parser("sweep", parents=[common], help="rule 6's expiry pass, no fetch")
    sweep.add_argument("--write", action="store_true", help="persist the expiries")
    sweep.add_argument("--exclude", help="comma-separated keys re-scored this run")
    sweep.set_defaults(func=cmd_sweep)

    app = sub.add_parser("apply", parents=[common], help="write scoring results back and print the ranking")
    app.add_argument("--results", required=True, help="JSON array from the scoring agents")
    app.add_argument("--dry-run", action="store_true")
    app.add_argument("--config", type=Path, default=CONFIG, help="config/plus.json: ranking.adjustments override the defaults")
    app.set_defaults(func=cmd_apply)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
