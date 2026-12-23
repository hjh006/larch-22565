"""Batch publisher for a local message transport."""
from localbus import Dispatch, LocalBus, Receipt, Result


class Publisher:
    def __init__(self, messages: tuple[tuple[str, str], ...], limit: int,
                 bus: LocalBus) -> None:
        self.messages = messages
        self.limit = limit
        self.bus = bus
        self.results: dict[int, Result] = {}
        self.responses: dict[int, str] = {}
        self._launch(range(len(messages)), 1)

    def _launch(self, positions, attempt: int) -> None:
        self.attempt = attempt
        self.responses.clear()
        self.batch = tuple(Dispatch(attempt, i, *self.messages[pos])
                           for i, pos in enumerate(positions))

    @property
    def retry(self) -> tuple[str, ...]:
        if self.attempt >= self.limit:
            return ()
        return tuple(item.key for item in self.batch
                     if self.responses.get(item.slot) == "retry")

    def receive(self, ack: Receipt) -> None:
        i = ack.slot
        if i < 0 or i >= len(self.batch) or i in self.responses:
            return
        item = self.batch[i]
        if item.key != ack.key:
            return
        self.responses[i] = ack.status
        if ack.status == "ok":
            self.bus.persist(item)

    def seal(self) -> None:
        if not self.batch:
            return
        pending = []
        for item in self.batch:
            status = self.responses.get(item.slot, "retry")
            if status == "retry" and self.attempt < self.limit:
                pending.append(item.slot)
                continue
            final = "exhausted" if status == "retry" else status
            self.results[item.slot] = Result(item.key, final, self.attempt)
        self._launch(pending, self.attempt + 1)
        if not pending:
            for pos in sorted(self.results):
                self.bus.complete(self.results[pos])
