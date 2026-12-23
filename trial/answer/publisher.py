"""Batch publisher for a local message transport."""
from collections.abc import Iterable

from localbus import Dispatch, LocalBus, Receipt, Result


class Publisher:
    """Keep stable message indices separate from per-attempt slots.

    Compression reuses slot numbers, so using a slot as an original index
    can both resend the wrong payload and overwrite a terminal result.
    _positions[slot] always indexes messages, in original input order.
    Only responses are addressed by the current slot.

    Receiving is amortized O(1). Scanning retry or sealing costs O(active),
    plus O(total) for final callbacks. All retained state is O(total).
    """

    def __init__(self, messages: tuple[tuple[str, str], ...], limit: int,
                 bus: LocalBus) -> None:
        self.messages = messages
        self.limit = limit
        self.bus = bus
        self.results: dict[int, Result] = {}
        self.responses: dict[int, str] = {}
        self._launch(range(len(messages)), 1)

    def _launch(self, positions: Iterable[int], attempt: int) -> None:
        self.attempt = attempt
        self.responses.clear()
        self._positions = tuple(positions)
        self.batch = tuple(Dispatch(attempt, i, *self.messages[pos])
                           for i, pos in enumerate(self._positions))

    @property
    def retry(self) -> tuple[str, ...]:
        if self.attempt >= self.limit:
            return ()
        return tuple(item.key for item in self.batch
                     if self.responses.get(item.slot) == "retry")

    def receive(self, ack: Receipt) -> None:
        # An old acknowledgement can match even the same key and slot.
        if ack.attempt != self.attempt:
            return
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
        pending: list[int] = []
        for item in self.batch:
            pos = self._positions[item.slot]
            status = self.responses.get(item.slot, "retry")
            if status == "retry" and self.attempt < self.limit:
                pending.append(pos)
                continue
            final = "exhausted" if status == "retry" else status
            self.results[pos] = Result(item.key, final, self.attempt)
        self._launch(pending, self.attempt + 1)
        if not pending:
            for pos in range(len(self.messages)):
                self.bus.complete(self.results[pos])
