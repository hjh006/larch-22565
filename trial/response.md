# 落叶松 · 独立答卷

批次收缩后局部槽号会复用。按槽号读取原始消息会错发载荷，按槽号保存终态会覆盖先前回调。现以每轮固定的槽到原序号映射生成重试批并记录终态，只接受当轮槽位与键匹配的首条回执。回执处理均摊 O(1)，封批按活跃批线性扫描，末批再按原序回调，总空间 O(n)。

新增 5 个测试覆盖多轮压缩、错槽、过期及超前回执、重复冲突、显式与超时耗尽、空批和满批。公开样例修复前少 A，修复后依次写入 C、A、B，按 A、B、C 回调，终结轮次为 1、2、1。

可见模型标识为 Codex（基于 GPT-6），具体版本、推理档位未单独核实。首次读取题面于 2026-12-23T13:54:17Z，末次公开测试结束于 2026-12-23T13:55:20.103218168Z。时间为 UTC 墙钟。仅使用题面和起始工程，未接触隐藏判定。

<details>
<summary>公开复现记录（在 starter/ 中执行，标准输出与标准错误按终端顺序合并）</summary>

## 修复前

`python3 -B --version`

2026-12-23T13:54:30.151243810Z → 2026-12-23T13:54:30.153904160Z，退出码 0

```text
Python 3.12.16
```

`python3 -B -m unittest discover -v`

2026-12-23T13:54:30.364937033Z → 2026-12-23T13:54:30.432364669Z，退出码 0

```text
test_commit_order_is_not_callback_order (test_legacy.Legacy.test_commit_order_is_not_callback_order) ... ok
test_single_retry_timeout (test_legacy.Legacy.test_single_retry_timeout) ... ok

----------------------------------------------------------------------
Ran 2 tests in 0.001s

OK
```

`python3 -B localbus.py < examples/retry.jsonl`

2026-12-23T13:54:30.664433404Z → 2026-12-23T13:54:30.719914568Z，退出码 0

```text
{"steps": [{"batch": [{"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 1, "slot": 1, "key": "B", "payload": "bb"}, {"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "retry": [], "commits": [], "callbacks": []}, {"batch": [{"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 1, "slot": 1, "key": "B", "payload": "bb"}, {"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "retry": [], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "callbacks": []}, {"batch": [{"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 1, "slot": 1, "key": "B", "payload": "bb"}, {"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "retry": ["B"], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "callbacks": []}, {"batch": [{"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 1, "slot": 1, "key": "B", "payload": "bb"}, {"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "retry": ["B"], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}, {"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}], "callbacks": []}, {"batch": [{"attempt": 2, "slot": 0, "key": "B", "payload": "bb"}], "retry": [], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}, {"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}], "callbacks": []}, {"batch": [{"attempt": 2, "slot": 0, "key": "B", "payload": "bb"}], "retry": [], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}, {"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 2, "slot": 0, "key": "B", "payload": "bb"}], "callbacks": []}, {"batch": [], "retry": [], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}, {"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 2, "slot": 0, "key": "B", "payload": "bb"}], "callbacks": [{"key": "B", "status": "ok", "attempt": 2}, {"key": "C", "status": "ok", "attempt": 1}]}]}
```

## 修复后

`python3 -B --version`

2026-12-23T13:55:19.511867746Z → 2026-12-23T13:55:19.514230269Z，退出码 0

```text
Python 3.12.16
```

`python3 -B -m unittest discover -v`

2026-12-23T13:55:19.740492791Z → 2026-12-23T13:55:19.829659161Z，退出码 0

```text
test_commit_order_is_not_callback_order (test_legacy.Legacy.test_commit_order_is_not_callback_order) ... ok
test_single_retry_timeout (test_legacy.Legacy.test_single_retry_timeout) ... ok
test_empty_and_full_timeouts (test_regression.PublisherRegression.test_empty_and_full_timeouts) ... ok
test_explicit_and_missing_exhaust_at_limit_one (test_regression.PublisherRegression.test_explicit_and_missing_exhaust_at_limit_one) ... ok
test_first_response_wins_and_explicit_retry_is_ordered (test_regression.PublisherRegression.test_first_response_wins_and_explicit_retry_is_ordered) ... ok
test_repeated_compression_preserves_original_positions (test_regression.PublisherRegression.test_repeated_compression_preserves_original_positions) ... ok
test_stale_future_and_wrong_slot_do_not_claim_response (test_regression.PublisherRegression.test_stale_future_and_wrong_slot_do_not_claim_response) ... ok

----------------------------------------------------------------------
Ran 7 tests in 0.004s

OK
```

`python3 -B localbus.py < examples/retry.jsonl`

2026-12-23T13:55:20.069137235Z → 2026-12-23T13:55:20.103218168Z，退出码 0

```text
{"steps": [{"batch": [{"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 1, "slot": 1, "key": "B", "payload": "bb"}, {"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "retry": [], "commits": [], "callbacks": []}, {"batch": [{"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 1, "slot": 1, "key": "B", "payload": "bb"}, {"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "retry": [], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "callbacks": []}, {"batch": [{"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 1, "slot": 1, "key": "B", "payload": "bb"}, {"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "retry": ["B"], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "callbacks": []}, {"batch": [{"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 1, "slot": 1, "key": "B", "payload": "bb"}, {"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}], "retry": ["B"], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}, {"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}], "callbacks": []}, {"batch": [{"attempt": 2, "slot": 0, "key": "B", "payload": "bb"}], "retry": [], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}, {"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}], "callbacks": []}, {"batch": [{"attempt": 2, "slot": 0, "key": "B", "payload": "bb"}], "retry": [], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}, {"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 2, "slot": 0, "key": "B", "payload": "bb"}], "callbacks": []}, {"batch": [], "retry": [], "commits": [{"attempt": 1, "slot": 2, "key": "C", "payload": "cc"}, {"attempt": 1, "slot": 0, "key": "A", "payload": "aa"}, {"attempt": 2, "slot": 0, "key": "B", "payload": "bb"}], "callbacks": [{"key": "A", "status": "ok", "attempt": 1}, {"key": "B", "status": "ok", "attempt": 2}, {"key": "C", "status": "ok", "attempt": 1}]}]}
```

</details>
