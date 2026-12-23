"""Larch batch publisher. Transport slots are local to one attempt."""
from localbus import Dispatch, LocalBus, Receipt, Result


class Publisher:
    """Map via the stable business key, never via a previous batch's slot.

    Receive is amortized O(1); seal and retry each scan only the current
    batch. Final delivery visits the original sequence once. Space is O(n).
    """

    def __init__(self, messages: tuple[tuple[str, str], ...], limit: int,
                 bus: LocalBus) -> None:
        self.messages = messages
        self.limit = limit
        self.bus = bus
        self._final: dict[str, Result] = {}
        self._answers: dict[int, str] = {}
        self.batch = tuple(Dispatch(1, i, key, data)
                           for i, (key, data) in enumerate(messages))

    @property
    def retry(self) -> tuple[str, ...]:
        return tuple(item.key for item in self.batch
                     if item.attempt < self.limit
                     and self._answers.get(item.slot) == "retry")

    def receive(self, ack: Receipt) -> None:
        if not 0 <= ack.slot < len(self.batch):
            return
        item = self.batch[ack.slot]
        if (ack.attempt != item.attempt or ack.key != item.key
                or ack.slot in self._answers):
            return
        self._answers[ack.slot] = ack.status
        if ack.status == "ok":
            self.bus.persist(item)

    def seal(self) -> None:
        if not self.batch:
            return
        # Stable filtering preserves original order even across sparse retries.
        next_batch: list[Dispatch] = []
        for item in self.batch:
            status = self._answers.get(item.slot, "retry")
            if status == "retry" and item.attempt < self.limit:
                next_batch.append(Dispatch(item.attempt + 1, len(next_batch),
                                           item.key, item.payload))
            else:
                outcome = "exhausted" if status == "retry" else status
                self._final[item.key] = Result(item.key, outcome, item.attempt)

        self._answers.clear()
        self.batch = tuple(next_batch)
        if not self.batch:
            for key, _ in self.messages:
                self.bus.complete(self._final[key])
