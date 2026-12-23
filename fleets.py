"""Maintain the public airline directory from the latest checked UTC flight indexes."""
from collections import Counter, defaultdict
from datetime import date, timedelta, timezone, datetime
from pathlib import Path
import hashlib
import json
import re
import zipfile

from registrations import TYPES

ROOT = Path(__file__).resolve().parent / "days"
# A fleet is attributed to the callsign used for service. Fold the BA shuttle into BA.
CODES = {"SHT": "BAW"}
AIRLINERS = (TYPES - {"ARJ2"}) | set("AJ27 B722 B742 A124 A337 A3ST AN12 AT73 B190 B462 B463 BLCF CRJX D328 DC10 DC6 DC91 DC93 DHC6 DHC7 E120 F50 IL76 J328 JS31 JS32 L410 RJ1H RJ85 SB20 SH36 T204".split())


def read_days(root, manifest, end):
    for offset in range(60):
        day = str(end - timedelta(days=offset))
        if day not in manifest:
            continue
        path = root / (day + ".zip")
        if hashlib.sha256(path.read_bytes()).hexdigest() != manifest[day]:
            raise ValueError(f"Wrong digest for {day}")
        with zipfile.ZipFile(path) as archive:
            rows = archive.read("flights.csv").decode("ascii").splitlines()
        # A partial replay cannot age other aircraft out of the directory.
        if len(rows) >= 20000:
            yield offset, rows


def update(previous, days, end):
    operators = {}
    allowed = {}
    current = {}
    by_name = {}
    for fleet in previous["fleets"]:
        name = fleet["name"]
        by_name[name] = fleet
        for code in fleet["codes"]:
            if len(code) == 3:
                operators[code] = name
        allowed[name] = set(fleet["models"]) | AIRLINERS
        for model, tails in fleet["models"].items():
            for tail in tails:
                current[tail.replace("-", "")] = (name, model, tail)
    # Count at most one observation per service, registration and departure stamp.
    recent = defaultdict(Counter)
    dates = defaultdict(set)
    seen = defaultdict(set)
    reliable = set()
    for offset, rows in days:
        reliable.add(offset)
        distinct = set()
        for row in rows:
            call, stamp, _, _, tail, model = row.split(",")
            key = tail.replace("-", "")
            if key in current:
                # Even a different callsign is evidence against retirement.
                seen[current[key][0]].add(key)
            if (call, stamp, key) in distinct:
                continue
            distinct.add((call, stamp, key))
            name = operators.get(CODES.get(call[:3], call[:3]))
            if not name:
                continue
            seen[name].add(key)
            if offset >= 14 or model not in allowed[name]:
                continue
            if not (4 <= len(key) <= 11 and re.fullmatch(r"[A-Z0-9]{1,3}-?[A-Z0-9]{2,8}", tail)
                    and any(ch.isalpha() for ch in key) and key not in
                    {"UNKN", "UNKNOWN", "BLOCKED", "NULL", "NONE", "N00000"}):
                continue
            if key in current and current[key][1] != model:
                # A reused registration or stale type needs independent confirmation.
                continue
            candidate = (name, model, tail)
            recent[key][candidate] += 1
            dates[candidate].add(offset)
    if not reliable or min(reliable) > 1:
        raise ValueError("No recent complete daily observations")
    result = dict(current)
    prior = defaultdict(set)
    for key, (name, _, _) in current.items():
        prior[name].add(key)
    for key, votes in recent.items():
        candidate, n = votes.most_common(1)[0]
        if key in current and current[key][0] == candidate[0]:
            continue
        if len({t for _, t, _ in votes}) != 1:
            continue
        # Transfers need sustained activity under the new callsign.
        moves = key in current
        if moves and (len(prior[current[key][0]]) < 5 or any(name == current[key][0] for name, _, _ in votes)):
            continue
        if (n >= (8 if moves else 3) and len(dates[candidate]) >= (5 if moves else 2)
                and min(dates[candidate]) <= 5 and n * 5 >= sum(votes.values()) * 4):
            result[key] = candidate
    # Never remove a registration solely because of a calendar gap or a weak region.
    if len(reliable) >= 55:
        for name, keys in prior.items():
            if len(keys) >= 5 and len(keys & seen[name]) >= len(keys) * 0.85:
                for key in keys - seen[name]:
                    if result.get(key) == current[key]:
                        result.pop(key)
    # If coverage shifts between partner callsigns, keep the previous assignments.
    for name, keys in prior.items():
        moved = [k for k in keys if k in result and result[k][0] != name]
        if len(moved) > max(1, len(keys) // 10):
            for key in moved:
                result[key] = current[key]
    grouped = defaultdict(lambda: defaultdict(list))
    for name, model, tail in result.values():
        grouped[name][model].append(tail)
    fleets = []
    for name, old in by_name.items():
        if not grouped[name]:
            raise ValueError(f"Refusing to drop operator {name}")
        models = {m: sorted(tails) for m, tails in sorted(grouped[name].items())}
        fleets.append({**old, "models": models})
    return {**previous, "end": str(end), "fleets": fleets}


def main():
    path = ROOT / "fleets.json"
    previous = json.loads(path.read_bytes())
    manifest = json.loads((ROOT / "days.json").read_bytes())
    end = date.fromisoformat(max(manifest))
    if end >= datetime.now(timezone.utc).date() or str(end) < previous["end"]:
        raise ValueError("Invalid fleet observation date")
    if previous.get("dailyThrough") == str(end):
        print("Fleet directory already current through", end)
        return
    new = update(previous, read_days(ROOT, manifest, end), end)
    new["dailyThrough"] = str(end)
    def count(data):
        return sum(len(rows) for f in data["fleets"] for rows in f["models"].values())
    before, after = count(previous), count(new)
    if not (len(new["fleets"]) >= 750 and after >= 24000 and before * .92 <= after <= before * 1.08):
        raise ValueError("Unexpected change in coverage")
    print("Fleet observations through", end, "registrations", before, "->", after)
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(new, ensure_ascii=False, separators=(",", ":")) + "\n",
                   encoding="utf-8", newline="\n")
    tmp.replace(path)


if __name__ == "__main__":
    main()
