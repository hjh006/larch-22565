# 落叶松 · 消息分批重试的回执错配

一份独立的专家级 Bug Fixing 软件题。用进程内消息总线复现部分成功、批次压缩、乱序与迟到回执。不需要外部代理、网络或额外安装。题面见 [task.md](task.md)，答题者只应获得该文件与 [starter/](starter/)。

## 开箱复跑

Linux、CPython 3.12、UTF-8。解压后进入包含 verify.py 的根目录。下列第一项为发布文件完整性检查，第二项是完整验收入口。写入权限只用于本地结果和临时工作副本。

```sh
sha256sum -c SHA256SUMS
python3 verify.py --all
python3 -B tests/selfcheck.py
```

全量脚本会复制冻结起始工程，在互不共用的目录运行原版、参考解、试答和九种人为单因故障。每个实现单独启动 JSONL 进程及 Python API 观察进程，每次请求均创建全新发布器。随后运行旧测试及回归测试判错实验。全量退出 0 表示实验正常完成、参考答案合格、负例确实被识别且试答可判分。试答是否合格需看 `implementations.trial.accepted`。退出 1 表示验收条件未满足，2 表示参数、冻结文件或输入工程有问题。

本地重跑默认写入 results/report.json 和 results/acks.csv，可用 `--out DIR` 改位置。随包的 [实跑记录](evidence/) 不会被覆盖。默认全量复跑后可直接核验结果是否逐字一致。

```sh
cmp evidence/report.json results/report.json
cmp evidence/acks.csv results/acks.csv
```

### 单例及可读回放

```sh
python3 verify.py --list
python3 verify.py --case middle --impl solution --out replay
python3 -m json.tool replay/report.json
python3 verify.py --case middle --impl starter --out replay-bug
```

最后一行应退出 1，故障示范请单独运行。换成任一唯一 ID 可重放首处差异，包括 `same-slot-late`、`full` 和 `mix-17`。可选实现为 starter、solution、trial 和 tests/faults.py 中各键。单例模式只比对事件轨迹，不给全题分数。

- report.json 保存顶层真实命令、每个实现的子命令、返回码、逐例观察数、期望与实得摘要、首处分歧及原始中间例。九个故障变体的期望摘要按用例 ID 共用顶层 control_expected 表。摘要为 [JSONL完整轨迹, Python接口调用轨迹] 以 UTF-8 紧凑稳定 JSON 序列化后计算的 SHA-256。API 记录也核查实际调用了 persist 和 complete。单例报告展开请求及双方全部 JSONL 快照。
- acks.csv 每个实现、用例、业务键和轮次各一行。original_slot 是首发槽，batch_slot 是当轮槽。persist_this_round 是该次写入次数。final_count、final_status、final_attempt 为该键在整条输入结束时观察到的回调汇总，重复列示用于横向核对，不要跨轮求和。流被截断时可以没有回调。对照 oracle、starter、solution、trial 四组。

### 打开完整修复工程

```sh
python3 materialize.py solution work-fixed
(cd work-fixed && python3 -B -m unittest discover -v)
(cd work-fixed && python3 -B localbus.py < examples/retry.jsonl)
python3 verify.py --all --candidate work-fixed --out grade
```

把 solution 换成 trial 即可重建试答。目标目录须不存在。也可复制 starter 后在副本根运行 `patch -p1 < ../solution/fix.patch`。允许修改的两个文件都在对应答案目录提供全文。评估其他答卷时传入完整的 starter 副本目录，不要把 --out 指向该副本。未绑定代码评审的新答卷会得到暂计分与待审状态，具体见 [评分规则](RUBRIC.md)。

### 文件导航与边界

- [判题契约](task.md)、[冻结数据](tests/frozen.json)、[测试目录](tests/) 和 [参考解推导](solution/NOTES.md)。
- [试做记录](trial/REVIEW.md)、[实测命令](evidence/commands.txt)、[来源及许可边界](SOURCES.md)。
- SHA256SUMS 逐一列出除自身之外的全部交付文件及相对路径。结果目录不属原始交付物。

执行答卷会运行其 Python 代码。仅在本地直接运行已审阅的可信代码。临时目录提供工作副本分离，没有系统级隔离能力。评估其他来源的代码时，请在独立、无凭据、断网、有限资源的环境中运行。仅支持本题约定的串行事件总线。
