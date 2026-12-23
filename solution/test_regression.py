import unittest

from localbus import Dispatch, LocalBus, Receipt, Result
from publisher import Publisher


class Regression(unittest.TestCase):
    def setUp(self):
        self.bus = LocalBus()
        self.sender = Publisher((("z", "x"), ("a", "x"), ("q", "")), 3, self.bus)

    def ack(self, attempt, slot, key, status):
        self.sender.receive(Receipt(attempt, slot, key, status))

    def test_middle_retries_without_overwrite(self):
        self.ack(1, 2, "q", "ok")
        self.ack(1, 1, "a", "retry")
        self.ack(1, 0, "z", "ok")
        self.assertEqual(self.sender.retry, ("a",))
        self.sender.seal()
        self.assertEqual(self.sender.batch, (Dispatch(2, 0, "a", "x"),))
        self.ack(2, 0, "a", "ok")
        self.ack(2, 0, "a", "ok")
        self.assertEqual(self.bus.callbacks, [])
        self.sender.seal()
        self.sender.seal()
        self.assertEqual(self.bus.commits, [
            Dispatch(1, 2, "q", ""), Dispatch(1, 0, "z", "x"),
            Dispatch(2, 0, "a", "x")])
        self.assertEqual(self.bus.callbacks, [
            Result("z", "ok", 1), Result("a", "ok", 2), Result("q", "ok", 1)])

    def test_stale_same_key_and_slot_cannot_persist(self):
        self.ack(1, 1, "a", "fatal")
        self.ack(1, 0, "z", "retry")
        self.sender.seal()
        self.ack(1, 0, "z", "ok")
        self.ack(3, 0, "z", "ok")
        self.ack(2, 0, "q", "ok")
        self.ack(2, -1, "q", "ok")
        self.assertEqual(self.bus.commits, [])
        self.ack(2, 1, "q", "retry")
        self.ack(2, 0, "z", "retry")
        self.assertEqual(self.sender.retry, ("z", "q"))
        self.sender.seal()
        self.ack(3, 0, "z", "retry")
        self.assertEqual(self.sender.retry, ())
        self.sender.seal()
        self.assertEqual(self.bus.callbacks, [
            Result("z", "exhausted", 3), Result("a", "fatal", 1),
            Result("q", "exhausted", 3)])

    def test_empty_and_post_close(self):
        sender = Publisher((), 1, self.bus)
        sender.seal()
        sender.receive(Receipt(1, 0, "ignored", "ok"))
        self.assertEqual((sender.retry, sender.batch), ((), ()))
        self.assertEqual((self.bus.callbacks, self.bus.commits), ([], []))


if __name__ == "__main__":
    unittest.main()
