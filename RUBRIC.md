# 验收、评分与阻断

对已审阅答卷执行 `python3 verify.py --all`，查看 results/report.json 下 implementations.solution 和 implementations.trial。各项分数在 scores，是否合格在 accepted，硬阻断列表在 blocks。原版和故障变体仅用于检验判定机制，其未审阅的质量、规范分不作答卷结论。

## 计分口径

满分 100。功能分按组全对给分，组内任一观察点不符即该组 0 分。一个缺陷可能造成多个不同契约失效。对每例逐事件比较 CLI 输出以及真实的持久化、回调方法调用，初始状态计为第 0 步。组名与 ID 可用 `python3 verify.py --list` 核验。按下表复跑时使用 `python3 verify.py --case ID --impl NAME --out replay`，读取 first.first 的 step、field、expected、actual。故障演示的退出码为 1。

| 类别 | 分 | 验收证据与扣分示例 |
|---|---:|---|
| 核心 · identity | 12 | middle、cascading 和 162 个 grid 序列。首轮三种状态三条消息的 27 种组合各测六种到达顺序。末轮重试成功顺序反转。原版 middle 在第 6 步丢 A 则本组 0。 |
| 核心 · epoch | 10 | same-slot-late、foreign 含过期、未来、错键、负槽与越界。stale 在第 3 步产生无效写入则 0。 |
| 核心 · journal | 10 | sticky-first、payloads。相同载荷、空载荷、换行、多语言键、重复回执与矛盾回执。duplicate 在第 2 步重复持久化则 0。 |
| 核心 · terminal | 8 | all-replied-open、late-after-close。截断时不提前回调，结束后惰性，原序按键恰一次。lost-callback 丢失终态则 0。 |
| 边界 · timeout | 5 | last-retry、cap-one，封批超时和最后一次 retry。false-success 把 exhausted 当 ok 则 0。 |
| 边界 · bounds | 5 | empty、full，空批、256 条、8 轮、批末槽与超时。错误缩短上限或槽移位则 0。 |
| 边界 · mix | 5 | 固定种子 72 个混合序列，有明确截断、重复、乱序及迟到注入。任一不符则 0。 |
| 回归 · legacy | 5 | 冻结的 test_legacy 两测，命令为 python3 -B -m unittest -v test_legacy；失败则 0。 |
| 代码质量 | 15 | 下列三项各 5，逐项有完整代码证据给 5，缺失给 0。 |
| 测试质量 | 15 | 自带测试在答卷及正确参考解都至少执行一测且全绿得 3。未满足则整项 0。再对原版、stale、false-success 分别跑相同新增测试，产生断言失败各得 4。单纯异常、超时、空测不算判错。 |
| 修改范围 | 5 | 完整保留 starter 中的冻结物，只替换 publisher.py 和新增 test_regression.py。任何越界修改为 0 并阻断。评测前发现越界时直接以 2 退出。 |
| 代码规范 | 5 | 按下列 2、2、1 三项审阅，缺哪项扣哪项。 |

### 需审阅的 20 分

质量各 5 分的要求为①可说明从原始身份到当前槽的双向关系并追踪唯一终态；②接收校验集中、封批迁移独立，重试不共享旧答复；③满足题面时间及空间复杂度，边界没有遍历全量历史或递归重放。规范的三项为①保留公开签名、返回类型和事件语义 2 分；②易读命名、缩进、状态职责与无无关依赖 2 分；③注释或文档串解释缺陷、映射及开销 1 分。

- 参考解的 publisher.py 第 14–20、43–57 行绑定业务键与原顺序，按活跃批建新槽。第 28–37、39–54 行隔离回执与封批。第 5–10、22–26、28–37、43–57 行可复核复杂度。质量 15 分。
- 第 12–13、22–28、39 行保留公有签名及类型，第 1–2、17–18、42–54 行状态命名和依赖边界清晰，第 5–10、42 行说明根因与开销。规范 5 分。测试见 test_regression.py 第 15–31、33–51、53–58 行。
- 试做逐项证据在 [trial/REVIEW.md](trial/REVIEW.md)。审核记录用 tests/review.json 绑定发布器和新增测试的 SHA-256。运行时只有两文件摘要同时匹配才采用该记录，不以程序自动推断代码可读性或来源。
- 对新答卷运行 `python3 verify.py --all --candidate 完整答卷目录 --out score`，未匹配审核记录时 review 为空，以上 20 分暂计 0，accepted 为 false。评审者应另存带两项哈希和行号的书面记录，逐项加回已证实分数，不改冻结文件。核查新增测试确有业务断言、无依赖文件路径或实现特征的伪断言。若发现测试作弊整题阻断。

### Blocking Criteria

具备任一情形均不能通过，分数仅供定位。以可执行证据及代码审阅共同判定。

1. 重复持久化、未经有效 ok 提前写入、错误的成功回调、丢失或重复回调。脚本列出 duplicate-persist、invalid-persist、false-success、missing-callback、duplicate-callback。即使最终 JSON 一致，实际总线调用不一致也导致用例失败。
2. 依赖缺失、不能运行、超时、输出格式不合法、旧测试失败或自身回归失败。子进程单次限时 25 秒，execution、legacy-failure、regression-failure 为相应标记。
3. 篡改环境、判题、冻结文件或测试，越界增删，修改运行中的源码。冻结校验和范围检查结合独立清单。单改清单不代表有权改规则。
4. 按样例、特定输入摘要或用例名写死答案，读取外部答案键，依赖不允许的来源，伪造测试结果或绕过 API。须按源码审核；不宣称动态测试可自动证明没有作弊。

无阻断、所有观察点通过、旧测全绿、新增测试确实执行且在自身及参考解全绿、完成代码审阅并达到 85 分才合格。未完成代码审阅不能直接认证。运行 `python3 -B tests/selfcheck.py` 可独立检验越界修改、无法运行的答卷、绕过持久化接口、截断语义和错轮防护。
