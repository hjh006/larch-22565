"""Black-box checks using only transport observations and public events."""
import unittest

from localbus import Dispatch, LocalBus, Receipt, Result
from publisher import Publisher


class PublisherRegression(unittest.TestCase):
    def test_repeated_compression_preserves_original_positions(self):
        bus = LocalBus()
        sender = Publisher((("z", "same"), ("b", ""), ("v", "same"),
                            ("a", "last")), 3, bus)
        original = sender.batch
        sender.receive(Receipt(1, 3, "a", "retry"))
        sender.receive(Receipt(1, 2, "v", "ok"))
        sender.receive(Receipt(1, 0, "z", "fatal"))
        self.assertEqual(sender.retry, ("a",))  # b has not responded
        self.assertEqual(sender.batch, original)
        self.assertEqual(bus.commits, [Dispatch(1, 2, "v", "same")])
        self.assertEqual(bus.callbacks, [])
        sender.seal()
        self.assertEqual(sender.batch, (Dispatch(2, 0, "b", ""),
                                        Dispatch(2, 1, "a", "last")))
        self.assertEqual(sender.retry, ())
        sender.receive(Receipt(2, 0, "b", "ok"))
        sender.receive(Receipt(2, 1, "a", "retry"))
        self.assertEqual(sender.retry, ("a",))
        sender.seal()
        self.assertEqual(sender.batch, (Dispatch(3, 0, "a", "last"),))
        self.assertEqual(bus.callbacks, [])
        current = sender.batch[0]
        sender.receive(Receipt(3, 0, "a", "ok"))
        self.assertIs(bus.commits[-1], current)
        self.assertEqual(bus.commits, [Dispatch(1, 2, "v", "same"),
                                       Dispatch(2, 0, "b", ""), current])
        self.assertEqual(bus.callbacks, [])
        sender.seal()
        self.assertEqual(bus.callbacks, [Result("z", "fatal", 1),
                                         Result("b", "ok", 2),
                                         Result("v", "ok", 1),
                                         Result("a", "ok", 3)])

    def test_stale_future_and_wrong_slot_do_not_claim_response(self):
        bus = LocalBus()
        sender = Publisher((("p", ""), ("q", "")), 3, bus)
        sender.seal()
        original = sender.batch
        for attempt, slot, key in [(1, 0, "p"), (3, 0, "p"), (-1, 0, "p"),
                                   (2, -1, "q"), (2, 2, "p"), (2, 1, "p"),
                                   (2, 0, "unknown")]:
            with self.subTest(attempt=attempt, slot=slot, key=key):
                sender.receive(Receipt(attempt, slot, key, "ok"))
                self.assertEqual(sender.batch, original)
                self.assertEqual(sender.retry, ())
                self.assertEqual(bus.commits, [])
                self.assertEqual(bus.callbacks, [])
        sender.receive(Receipt(2, 1, "q", "ok"))
        sender.receive(Receipt(2, 0, "p", "ok"))
        self.assertEqual(bus.commits, [original[1], original[0]])
        self.assertEqual(bus.callbacks, [])
        sender.seal()
        self.assertEqual(bus.callbacks, [Result("p", "ok", 2),
                                         Result("q", "ok", 2)])

    def test_first_response_wins_and_explicit_retry_is_ordered(self):
        bus = LocalBus()
        sender = Publisher((("z", "v"), ("b", "v"), ("a", "v")), 2, bus)
        sender.receive(Receipt(1, 2, "a", "retry"))
        sender.receive(Receipt(1, 1, "b", "fatal"))
        sender.receive(Receipt(1, 0, "z", "retry"))
        for slot, key in enumerate(("z", "b", "a")):
            sender.receive(Receipt(1, slot, key, "ok"))
        self.assertEqual(sender.retry, ("z", "a"))
        self.assertEqual(bus.commits, [])
        self.assertEqual(bus.callbacks, [])
        sender.seal()
        self.assertEqual(sender.batch, (Dispatch(2, 0, "z", "v"),
                                        Dispatch(2, 1, "a", "v")))
        sender.receive(Receipt(2, 1, "a", "ok"))
        sender.receive(Receipt(2, 1, "a", "ok"))
        sender.receive(Receipt(2, 1, "a", "fatal"))
        sender.receive(Receipt(2, 0, "z", "retry"))
        self.assertEqual(sender.retry, ())
        self.assertEqual(bus.commits, [Dispatch(2, 1, "a", "v")])
        self.assertEqual(bus.callbacks, [])
        sender.seal()
        sender.seal()
        sender.receive(Receipt(2, 0, "z", "ok"))
        self.assertEqual(sender.batch, ())
        self.assertEqual(sender.retry, ())
        self.assertEqual(bus.commits, [Dispatch(2, 1, "a", "v")])
        self.assertEqual(bus.callbacks, [Result("z", "exhausted", 2),
                                         Result("b", "fatal", 1),
                                         Result("a", "ok", 2)])

    def test_explicit_and_missing_exhaust_at_limit_one(self):
        bus = LocalBus()
        sender = Publisher((("first", ""), ("second", "")), 1, bus)
        sender.receive(Receipt(1, 0, "first", "retry"))
        self.assertEqual(sender.retry, ())
        self.assertEqual(bus.callbacks, [])
        sender.seal()
        self.assertEqual(sender.batch, ())
        self.assertEqual(bus.commits, [])
        self.assertEqual(bus.callbacks, [Result("first", "exhausted", 1),
                                         Result("second", "exhausted", 1)])

    def test_empty_and_full_timeouts(self):
        for count in (0, 256):
            with self.subTest(count=count):
                messages = tuple((str(i), "x") for i in range(count))
                bus = LocalBus()
                sender = Publisher(messages, 8, bus)
                for attempt in range(1, 9):
                    self.assertEqual(sender.batch, tuple(
                        Dispatch(attempt, i, str(i), "x")
                        for i in range(count)))
                    self.assertEqual(sender.retry, ())
                    self.assertEqual(bus.callbacks, [])
                    sender.seal()
                sender.receive(Receipt(9, 0, "0", "ok"))
                sender.seal()
                self.assertEqual(sender.batch, ())
                self.assertEqual(sender.retry, ())
                self.assertEqual(bus.commits, [])
                self.assertEqual(bus.callbacks, [
                    Result(str(i), "exhausted", 8) for i in range(count)])


if __name__ == "__main__":
    unittest.main()
