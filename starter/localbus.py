"""Single-threaded transport and observation points for the Larch publisher."""
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Dispatch:
    attempt: int
    slot: int
    key: str
    payload: str


@dataclass(frozen=True, slots=True)
class Receipt:
    attempt: int
    slot: int
    key: str
    status: str


@dataclass(frozen=True, slots=True)
class Result:
    key: str
    status: str
    attempt: int


class LocalBus:
    """A write is observable even when its key was already written."""

    def __init__(self) -> None:
        self.commits: list[Dispatch] = []
        self.callbacks: list[Result] = []

    def persist(self, dispatch: Dispatch) -> None:
        self.commits.append(dispatch)

    def complete(self, result: Result) -> None:
        self.callbacks.append(result)


def simulate(req: dict[str, Any]) -> dict[str, Any]:
    from publisher import Publisher

    bus = LocalBus()
    original = tuple((key, payload) for key, payload in req["messages"])
    sender = Publisher(original, req["limit"], bus)

    def observe():
        return {
            "batch": [asdict(item) for item in sender.batch],
            "retry": list(sender.retry),
            "commits": [asdict(item) for item in bus.commits],
            "callbacks": [asdict(item) for item in bus.callbacks],
        }

    steps = [observe()]
    for event in req["events"]:
        if event == "seal":
            sender.seal()
        else:
            sender.receive(Receipt(*event))
        steps.append(observe())
    return {"steps": steps}


if __name__ == "__main__":
    import json
    import sys

    for line in sys.stdin:
        print(json.dumps(simulate(json.loads(line)), ensure_ascii=False))
