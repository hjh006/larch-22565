import unittest

from localbus import simulate


class Legacy(unittest.TestCase):
    def test_commit_order_is_not_callback_order(self):
        steps = simulate({"messages": [["x", ""], ["y", "foo"]], "limit": 2,
                          "events": [[1, 1, "y", "ok"], [1, 0, "x", "fatal"],
                                     "seal"]})["steps"]
        self.assertEqual([x["key"] for x in steps[-1]["commits"]], ["y"])
        self.assertEqual([x["key"] for x in steps[-1]["callbacks"]], ["x", "y"])
        self.assertEqual(steps[-2]["callbacks"], [])

    def test_single_retry_timeout(self):
        req = {"messages": [["q", "q"]], "limit": 2,
               "events": ["seal", "seal", "seal"]}
        last = simulate(req)["steps"][-1]
        self.assertEqual(last["commits"], [])
        self.assertEqual(last["callbacks"],
                         [{"key": "q", "status": "exhausted", "attempt": 2}])


if __name__ == "__main__":
    unittest.main()
