"""Named schedules, Cartesian first-round suite, and reproducible noisy inputs."""
from itertools import permutations, product
from random import Random


def schedules(seed, example):
    def case(name, group, keys, cap, events, data=None):
        values = data if data is not None else ["same"] * len(keys)
        return (name, group, {"messages": [list(p) for p in zip(keys, values, strict=True)],
                              "limit": cap, "events": events})

    yield "middle", "identity", example
    yield case("cascading", "identity", "zAqb", 4, [
        [1, 3, "b", "retry"], [1, 0, "z", "ok"], [1, 2, "q", "fatal"],
        [1, 1, "A", "retry"], "seal", [2, 1, "b", "retry"],
        [2, 0, "A", "ok"], "seal", "seal", [4, 0, "b", "ok"], "seal"])
    yield case("same-slot-late", "epoch", "x", 2, [
        [1, 0, "x", "retry"], "seal", [1, 0, "x", "ok"],
        [2, 0, "x", "fatal"], "seal"])
    yield case("foreign", "epoch", "PQ", 3, [
        [-1, 0, "P", "ok"], [2, 0, "P", "ok"], [1, -1, "Q", "ok"],
        [1, 2, "P", "ok"], [1, 0, "Q", "ok"], [1, 1, "not-here", "ok"],
        [1, 0, "P", "fatal"], "seal", [2, 1, "Q", "ok"], [2, 0, "Q", "ok"],
        "seal", [3, 0, "Q", "ok"]])
    yield case("sticky-first", "journal", "cab", 2, [
        [1, 2, "b", "ok"], [1, 2, "b", "ok"], [1, 2, "b", "fatal"],
        [1, 0, "c", "retry"], [1, 0, "c", "ok"], [1, 1, "a", "fatal"],
        [1, 1, "a", "ok"], "seal", [2, 0, "c", "ok"], "seal"])
    yield case("payloads", "journal", ["低", "β", "010", "2"], 1, [
        [1, 3, "2", "ok"], [1, 1, "β", "ok"], [1, 0, "低", "ok"],
        [1, 2, "010", "ok"], "seal"], ["", "a\nb", "a\nb", ""])
    yield case("all-replied-open", "terminal", "ZY", 2, [
        [1, 1, "Y", "ok"], [1, 0, "Z", "fatal"]])
    yield case("late-after-close", "terminal", "za", 2, [
        [1, 0, "z", "ok"], "seal", [2, 0, "a", "fatal"], "seal",
        [2, 0, "a", "ok"], "seal", "seal"])
    yield case("last-retry", "timeout", "pq", 2, [
        "seal", [2, 1, "q", "retry"], "seal"])
    yield case("cap-one", "timeout", "pq", 1, [[1, 0, "p", "retry"], "seal"])
    yield case("empty", "bounds", "", 8, ["seal", [1, 0, "x", "ok"], "seal"])
    yield case("full", "bounds", [str(i) for i in range(256)], 8, [
        [1, 255, "255", "ok"], [1, 1, "1", "fatal"], "seal",
        [2, 253, "254", "retry"], "seal", "seal", "seal", "seal", "seal",
        "seal", [8, 253, "254", "ok"], [8, 0, "0", "retry"], "seal"])
    for order in permutations(range(3)):
        for first in product(("ok", "retry", "fatal"), repeat=3):
            keys = "yBa"
            events = [[1, i, keys[i], first[i]] for i in order] + ["seal"]
            queued = [k for k, status in zip(keys, first) if status == "retry"]
            events.extend([2, j, queued[j], "ok"] for j in reversed(range(len(queued))))
            events.append("seal")
            label = "".join(map(str, order)) + "-" + "".join(x[0] for x in first)
            yield case("grid-" + label, "identity", keys, 2, events)

    rng = Random(seed)
    for i in range(72):
        keys = rng.sample(list("a9ZYqFκ2"), rng.randrange(1, 8))
        cap = rng.randrange(1, 5)
        events = []
        live = keys
        for n in range(1, cap + 1):
            actions = [rng.choice(("ok", "retry", "retry", "fatal", None))
                       for _ in live]
            for slot in rng.sample(range(len(live)), len(live)):
                k = live[slot]
                if rng.random() < .5:
                    events.append([n - 1, slot, k, "ok"])
                if rng.random() < .25:
                    events.append([n, slot, "other", "fatal"])
                if actions[slot]:
                    events.append([n, slot, k, actions[slot]])
                    if rng.random() < .5:
                        events.append([n, slot, k, "ok"])
            events.append("seal")
            live = [k for k, a in zip(live, actions) if a in (None, "retry")]
        if i % 4 == 0:
            events = events[:rng.randrange(len(events))]
        yield case(f"mix-{i:02d}", "mix", keys, cap, events,
                   [rng.choice(["", "同", "β", "同"]) for _ in keys])
