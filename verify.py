#!/usr/bin/env python3
"""Replay the Larch task in new working directories. No network or pip."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tests"))
import evaluate as ev
import faults
import oracle


def guard():
    frozen = json.loads((ROOT / "tests/frozen.json").read_text())
    for name, digest in frozen.items():
        if ev.sha(ROOT / name) != digest:
            raise ValueError("frozen file changed: " + name)
    expected = {name for name in frozen if name.startswith("starter/")}
    observed = {p.relative_to(ROOT).as_posix() for p in ev.BASE.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts}
    if observed != expected:
        raise ValueError("starter file set changed")
    marks = json.loads((ROOT / "tests/review.json").read_text())
    for label, directory in (("solution", ev.SOLUTION), ("trial", ROOT / "trial/answer")):
        manifest = {p.name: ev.sha(p) for p in directory.glob("*.py")}
        if manifest != marks[label]["hashes"]:
            raise ValueError("reviewed source changed: " + label)
    print(f"frozen={len(frozen)} anchors={oracle.check_anchors()}")


def review(directory):
    marks = json.loads((ROOT / "tests/review.json").read_text())
    for name, rec in marks.items():
        if all((directory / file).is_file() and ev.sha(directory / file) == value
               for file, value in rec["hashes"].items()):
            return name, rec
    return None, {"quality": 0, "style": 0, "blocks": []}


def judge(label, cases, truth, work, one=False, candidate=None):
    folder = work / "answer"
    if candidate is not None:
        before = ev.validate_scope(candidate)
        if before or not (candidate / "publisher.py").is_file():
            raise ValueError("candidate scope: " + str(before or ["publisher.py missing"]))
        ev.install(folder, candidate)
    elif label == "starter":
        ev.install(folder)
    elif label == "trial":
        ev.install(folder, ROOT / "trial/answer")
    else:
        ev.install(folder, ev.SOLUTION, label if label in faults.CHANGES else None)
    before = {file: ev.sha(folder / file) for file in ev.ALLOW if (folder / file).is_file()}
    rows, blocks, runs, samples = ev.compare(folder, cases, truth)
    failed = [r for r in rows if "first" in r]
    first = failed[0] if failed else None
    result = dict(name=label, commands=runs, passed=len(rows) - len(failed),
                  total=len(rows), first=first, blocks=blocks, cases=rows)
    if not one:
        unit = ev.run(folder, ev.LEGACY)[1]
        tests, controls = ev.regression(folder, work)
        changed = ev.validate_scope(folder)
        after = {file: ev.sha(folder / file) for file in ev.ALLOW if (folder / file).is_file()}
        if before != after:
            changed.append("self-modification")
        reviewed, marks = review(folder)
        if changed:
            blocks.append("scope")
        if unit["exit"] != 0 or not unit.get("tests"):
            blocks.append("legacy-failure")
        if controls and controls["own"]["exit"] != 0:
            blocks.append("regression-failure")
        blocks.extend(marks["blocks"])
        scores = {g: points if not any(r["group"] == g for r in failed) else 0
                  for g, points in ev.WEIGHTS.items()}
        scores.update(legacy=0 if "legacy-failure" in blocks else 5,
                      quality=marks["quality"], tests=tests, scope=0 if changed else 5,
                      style=marks["style"])
        points = sum(scores.values())
        accepted = (not blocks and not failed and bool(reviewed)
                    and tests >= 3 and points >= 85)
        result.update(legacy=unit, regression=controls, changed=changed,
                      review=reviewed, scores=scores, points=points, accepted=accepted)
    if not one:
        result["sample_actual"] = samples.get(cases[0][0])
    if one:
        name, _, req = cases[0]
        result["request"] = req
        result["expected_trace"] = truth[name][0]
        result["actual_trace"] = samples.get(name)
    if label in ("solution", "trial", "starter", "candidate"):
        try:
            csv_data = list(ev.csv_rows(label, cases, samples))
        except (KeyError, TypeError, AttributeError, IndexError):
            csv_data = []
        return result, csv_data
    return result, []


def main():
    if sys.version_info[:2] != (3, 12):
        print("Use Python 3.12 for release scoring. Other versions are unverified.",
              file=sys.stderr)
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--all", action="store_true")
    mode.add_argument("--case", help="replay exactly one case id")
    mode.add_argument("--list", action="store_true", help="show case ids and scoring groups")
    parser.add_argument("--impl", choices=["starter", "solution", "trial", *faults.CHANGES],
                        help="select implementation for --case")
    parser.add_argument("--candidate", type=Path, help="trusted copy of starter with answer")
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    if args.impl and (not args.case or args.candidate):
        parser.error("--impl requires --case without --candidate")
    guard()
    cases = ev.catalog()
    if args.list:
        for name, group, _ in cases:
            print(name, group)
        return 0
    if args.case:
        cases = [r for r in cases if r[0] == args.case]
        if not cases:
            parser.error("unknown case id")
    truth = {name: ev.expected(req) for name, _, req in cases}
    observations = sum(len(req["events"]) + 1 for _, _, req in cases)
    print(f"cases={len(cases)} observations={observations}")
    labels = (["candidate"] if args.candidate else [args.impl or "solution"] if args.case
              else ["starter", "solution", "trial", *faults.CHANGES])
    args.out.mkdir(parents=True, exist_ok=True)
    report = dict(command=["python3", "verify.py", *sys.argv[1:]], cases=len(cases),
                  observations=observations, implementations={})
    ok = True
    if args.all:
        report["seed"] = int((ev.BASE / "SEED.txt").read_text())
        report["sample"] = {"id": cases[0][0], "request": cases[0][2],
                            "expected": truth[cases[0][0]][0]}
    rows = list(ev.csv_rows("oracle", cases, {n: t[0] for n, t in truth.items()}))
    for label in labels:
        with tempfile.TemporaryDirectory(dir=args.out) as tmp:
            record, audit = judge(label, cases, truth, Path(tmp), bool(args.case),
                                  args.candidate)
        if args.all and label in faults.CHANGES:
            # Fault controls share the same oracle. Keep one expected hash per id.
            for row in record["cases"]:
                report.setdefault("control_expected", {})[row["id"]] = row.pop("expected")
        report["implementations"][label] = record
        rows.extend(audit)
        first = record["first"]
        detail = (first["id"] + "/" + str(first["first"].get("step", "?"))
                  + "/" + first["first"]["field"] if first else "-")
        print(f'{label}: {record["passed"]}/{len(cases)} first={detail} '
              f'points={record.get("points", "-")} '
              f'blocks={",".join(record["blocks"]) or "-"}')
        if args.case:
            ok = not first and not record["blocks"]
            if first:
                print(ev.canonical(first["first"]))
        elif label == "solution" or args.candidate:
            ok &= record["accepted"]
        elif label == "trial":
            ok &= bool(record["review"]) and "execution" not in record["blocks"]
        else:
            ok &= bool(first) and "execution" not in record["blocks"]
    report["exit"] = 0 if ok else 1
    ev.write_csv(args.out / "acks.csv", rows)
    (args.out / "report.json").write_text(ev.canonical(report) + "\n")
    print(f'written=report.json,acks.csv exit={report["exit"]}')
    return report["exit"]


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, AssertionError) as exc:
        print("verification error:", exc, file=sys.stderr)
        raise SystemExit(2)
