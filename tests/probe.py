"""Check the public Python API, including how ledger writes are performed."""
import json
import sys
from dataclasses import asdict

from localbus import Dispatch, LocalBus, Receipt, Result
from publisher import Publisher


class ProbeBus(LocalBus):
    def __init__(self):
        super().__init__()
        self.calls = []

    def persist(self, item):
        if not isinstance(item, Dispatch):
            raise TypeError("persist expects Dispatch")
        self.calls.append(("commits", asdict(item)))
        super().persist(item)

    def complete(self, result):
        if not isinstance(result, Result):
            raise TypeError("complete expects Result")
        self.calls.append(("callbacks", asdict(result)))
        super().complete(result)


for line in sys.stdin:
    req = json.loads(line)
    bus = ProbeBus()
    sender = Publisher(tuple(map(tuple, req["messages"])), req["limit"], bus)
    record = []
    for event in [None] + req["events"]:
        if event == "seal":
            sender.seal()
        elif event:
            sender.receive(Receipt(*event))
        if not isinstance(sender.retry, tuple) or not isinstance(sender.batch, tuple):
            raise TypeError("tuple expected")
        if not all(isinstance(item, Dispatch) for item in sender.batch):
            raise TypeError("invalid batch item")
        record.append({"batch": [asdict(x) for x in sender.batch],
                       "retry": list(sender.retry), "calls": bus.calls[:]})
    print(json.dumps(record))
