"""Black-box CLI comparison, physical method-call probe and mutation checks."""
import csv
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import faults
import oracle
import scenarios

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "starter"
SOLUTION = ROOT / "solution"
ALLOW = {"publisher.py", "test_regression.py"}
WEIGHTS = {"identity": 12, "epoch": 10, "journal": 10, "terminal": 8,
           "timeout": 5, "bounds": 5, "mix": 5}
LEGACY = ["-m", "unittest", "-v", "test_legacy"]
NEW = ["-m", "unittest", "-v", "test_regression"]


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(obj):
    return digest(canonical(obj).encode())


def sha(path):
    return digest(path.read_bytes())


def catalog():
    seed = int((BASE / "SEED.txt").read_text())
    example = json.loads((BASE / "examples/retry.jsonl").read_text())
    cases = list(scenarios.schedules(seed, example))
    if len(set(c[0] for c in cases)) != len(cases):
        raise AssertionError("repeated replay id")
    return cases


def expected(req):
    trace = oracle.trace(req)
    history = []
    calls = []
    previous = {"commits": [], "callbacks": []}
    for state in trace["steps"]:
        for label in ("commits", "callbacks"):
            calls.extend([[label, v] for v in state[label][len(previous[label]):]])
        history.append(dict(batch=state["batch"], retry=state["retry"], calls=calls[:]))
        previous = state
    return trace, history


def install(dest, overlay=None, mutation=None):
    shutil.copytree(BASE, dest, ignore=shutil.ignore_patterns("__pycache__"))
    if overlay:
        for name in ALLOW:
            if (overlay / name).is_file():
                shutil.copyfile(overlay / name, dest / name)
    if mutation:
        path = dest / "publisher.py"
        path.write_text(faults.inject(path.read_text(), mutation))


def validate_scope(directory):
    def files(d):
        return {p.relative_to(d).as_posix(): sha(p) for p in d.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts}
    got, want = files(directory), files(BASE)
    return sorted(name for name in (got.keys() | want.keys()) - ALLOW
                  if got.get(name) != want.get(name))


def run(directory, args, data=""):
    # Controlled local inputs only. A temporary directory is not a sandbox.
    command = ["python3", "-B", *args]
    try:
        proc = subprocess.run([sys.executable, "-B", *args], cwd=directory,
                              input=data.encode(), capture_output=True, timeout=25)
    except subprocess.TimeoutExpired:
        return [], dict(command=command, exit=None, timeout=True)
    stdout = proc.stdout.splitlines()
    log = dict(command=command, exit=proc.returncode, lines=len(stdout),
               stdout_sha256=digest(proc.stdout))
    if args[:2] == ["-m", "unittest"]:
        match = re.search(rb"Ran (\d+) tests? in", proc.stderr)
        log["tests"] = int(match.group(1)) if match else 0
        log["caught"] = bool(re.search(rb"FAILED \(failures=\d+\)", proc.stderr))
    return stdout, log


def regression(directory, work):
    """Award 3 points for a green suite plus 4 per behavioral discrimination."""
    if not (directory / "test_regression.py").is_file():
        return 0, {}
    outcomes = {"own": run(directory, NEW)[1]}
    for name in ("clean", "starter", "stale", "false-success"):
        dest = work / ("canary-" + name)
        install(dest, SOLUTION if name != "starter" else None,
                name if name in faults.CHANGES else None)
        shutil.copyfile(directory / "test_regression.py", dest / "test_regression.py")
        outcomes[name] = run(dest, NEW)[1]
    if any(outcomes[n]["exit"] != 0 or not outcomes[n].get("tests")
           for n in ("own", "clean")):
        return 0, outcomes
    return 3 + 4 * sum(outcomes[n]["exit"] == 1 and outcomes[n].get("caught")
                        for n in ("starter", "stale", "false-success")), outcomes


def diff(label, left, right):
    """Find first differing event and first different field in that event."""
    if label == "cli":
        if not isinstance(right, dict) or set(right) != {"steps"}:
            return dict(step=0, field="steps", expected="object with steps", actual=right)
        left, right = left["steps"], right["steps"]
    if not isinstance(right, list):
        return dict(step=0, field=label, expected="array", actual=right)
    for i, (a, b) in enumerate(zip(left, right)):
        if not isinstance(b, dict) or set(a) != set(b):
            return dict(step=i, field=label, expected=a, actual=b)
        for key in a:
            if a[key] != b[key]:
                return dict(step=i, field=key, expected=a[key], actual=b[key])
    if len(left) != len(right):
        return dict(step=min(len(left), len(right)), field=label + ".length",
                    expected=len(left), actual=len(right))
    if canonical(left) != canonical(right):
        for i, (a, b) in enumerate(zip(left, right)):
            if canonical(a) != canonical(b):
                return dict(step=i, field=label + ".type", expected=a, actual=b)
    return None


def red_flags(expected_trace, actual_trace):
    flags = set()
    for want, got in zip(expected_trace["steps"], actual_trace["steps"]):
        writes = [d["key"] for d in got["commits"]]
        if len(writes) != len(set(writes)):
            flags.add("duplicate-persist")
        if got["commits"] != want["commits"]:
            flags.add("invalid-persist")
        keys = [d["key"] for d in got["callbacks"]]
        required = {d["key"] for d in want["callbacks"]}
        if required.difference(keys):
            flags.add("missing-callback")
        if len(keys) != len(set(keys)):
            flags.add("duplicate-callback")
        if any(d["status"] == "ok" and d not in want["callbacks"]
               for d in got["callbacks"]):
            flags.add("false-success")
    return flags


def decode(lines, index):
    return json.loads(lines[index])


def compare(directory, cases, truth):
    data = "".join(canonical(req) + "\n" for _, _, req in cases)
    cli, cli_log = run(directory, ["localbus.py"], data)
    shutil.copyfile(ROOT / "tests/probe.py", directory / "_probe.py")
    physical, probe_log = run(directory, ["_probe.py"], data)
    (directory / "_probe.py").unlink()
    flags = set()
    if any(log["exit"] != 0 or log.get("lines") != len(cases)
           for log in (cli_log, probe_log)):
        flags.add("execution")
    results, samples = [], {}
    for index, (name, group, req) in enumerate(cases):
        left, history = truth[name]
        item = dict(id=name, group=group, observations=len(left["steps"]),
                    expected=fingerprint([left, history]))
        try:
            right, probe = decode(cli, index), decode(physical, index)
            item["actual"] = fingerprint([right, probe])
            if item["actual"] != item["expected"]:
                mismatch = [d for d in [diff("cli", left, right), diff("api", history, probe)]
                            if d is not None]
                item["first"] = min(mismatch, key=lambda d: d["step"])
                item["first"]["event"] = (req["events"][item["first"]["step"] - 1]
                                          if item["first"]["step"] else None)
                flags.update(red_flags(left, right))
            samples[name] = right
        except (IndexError, TypeError, ValueError, KeyError, AttributeError):
            flags.add("execution")
            item["actual"] = None
            item.setdefault("first", dict(field="response", expected="valid trace",
                                          actual="missing or malformed"))
        results.append(item)
    return results, sorted(flags), [cli_log, probe_log], samples


def csv_rows(label, cases, samples):
    """One row per issued message per attempt, preserving original slot."""
    for name, _, req in cases:
        if name not in samples:
            continue
        steps = samples[name]["steps"]
        if not steps:
            continue
        seen = set()
        final = steps[-1]
        origin = {key: i for i, (key, _) in enumerate(req["messages"])}
        for state in steps:
            for row in state["batch"]:
                key, attempt = row["key"], row["attempt"]
                if (key, attempt) in seen:
                    continue
                seen.add((key, attempt))
                results = [r for r in final["callbacks"] if r["key"] == key]
                writes = [r for r in final["commits"]
                          if r["key"] == key and r["attempt"] == attempt]
                yield [label, name, key, origin[key], attempt, row["slot"], len(writes),
                       len(results), "|".join(r["status"] for r in results),
                       "|".join(str(r["attempt"]) for r in results)]


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(["implementation", "id", "key", "original_slot", "attempt",
                         "batch_slot", "persist_this_round", "final_count",
                         "final_status", "final_attempt"])
        writer.writerows(rows)
