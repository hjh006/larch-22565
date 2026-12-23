"""Minimal, one-cause counterexamples applied to the reference, never the trial."""

CHANGES = {
    "stale": ("ack.attempt != item.attempt or ", ""),
    "duplicate": ("or ack.slot in self._answers", "or False"),
    "wrong-key": ("or ack.key != item.key", ""),
    "swapped-write": ("self.bus.persist(item)", "self.bus.persist(self.batch[0])"),
    "false-success": ('"exhausted" if status', '"ok" if status'),
    "lost-callback": ("for key, _ in self.messages:", "for key, _ in self.messages[1:]:"),
    "last-retry": ("if item.attempt < self.limit", "if item.attempt <= self.limit"),
    "reordered": ("tuple(next_batch)", "tuple(reversed(next_batch))"),
    "payload-key": ("self._final[item.key] =", "self._final[item.payload] ="),
}


def inject(source, name):
    before, after = CHANGES[name]
    if source.count(before) != 1:
        raise RuntimeError(f"invalid mutation {name}")
    result = source.replace(before, after)
    if name == "payload-key":
        result = result.replace("self._final[key]", "self._final[_]")
    return result
