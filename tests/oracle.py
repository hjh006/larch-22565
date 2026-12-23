"""Independent history fold. No imports from any candidate or test generator."""


def view(request, history):
    """Rebuild from a prefix. Each business key owns a per-round history."""
    keys = [key for key, _ in request["messages"]]
    payloads = dict(request["messages"])
    terminal = {}
    journal = []
    groups = [[]]
    for event in history:
        if event == "seal":
            groups.append([])
        else:
            groups[-1].append(event)

    for attempt, arrivals in enumerate(groups, 1):
        live = [key for key in keys if key not in terminal]
        if not live:
            return {"batch": [], "retry": [], "commits": journal,
                    "callbacks": [terminal[k] for k in keys]}

        # Select earliest matching receipt independently for each original
        # identity; do not advance any publisher-style slot or response table.
        first = {}
        batch = []
        for slot, key in enumerate(live):
            item = dict(attempt=attempt, slot=slot, key=key, payload=payloads[key])
            batch.append(item)
            for ordinal, event in enumerate(arrivals):
                if event[:3] == [attempt, slot, key]:
                    first[key] = (ordinal, event[3], item)
                    break
        journal.extend(item for _, status, item in sorted(first.values())
                       if status == "ok")
        if attempt == len(groups):
            pending = [key for key in live if key in first
                       and first[key][1] == "retry" and attempt < request["limit"]]
            return {"batch": batch, "retry": pending, "commits": journal,
                    "callbacks": []}
        for key in live:
            status = first[key][1] if key in first else "retry"
            if status == "retry":
                if attempt < request["limit"]:
                    continue
                status = "exhausted"
            terminal[key] = dict(key=key, status=status, attempt=attempt)
    raise AssertionError("missing current epoch")


def trace(request):
    stream = request["events"]
    return {"steps": [view(request, stream[:i]) for i in range(len(stream) + 1)]}


def check_anchors():
    """Small hand-solved examples pin down the fold independently of solutions."""
    req = {"messages": [["b", "x"], ["a", "x"]], "limit": 2,
           "events": [[1, 1, "a", "retry"], [1, 1, "a", "ok"],
                      [1, 0, "b", "ok"], "seal", [1, 0, "a", "ok"], "seal"]}
    states = trace(req)["steps"]
    checks = [
        states[2]["retry"] == ["a"], states[2]["commits"] == [],
        states[4] == states[5], states[4]["callbacks"] == [],
        states[4]["batch"] == [dict(key="a", slot=0, attempt=2, payload="x")],
        states[-1]["commits"] == [dict(key="b", slot=0, attempt=1, payload="x")],
        states[-1]["callbacks"] == [dict(key="b", attempt=1, status="ok"),
                                     dict(key="a", attempt=2, status="exhausted")],
    ]
    if not all(checks):
        raise AssertionError("history anchor mismatch")
    return len(checks)
