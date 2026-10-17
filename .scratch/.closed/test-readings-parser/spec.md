# 测试读数的解析器（读数机器那一半）

Status: ready-for-agent

**来路**：`%TEMP%\handoff-test-jsonl-parser.md`（上一棒 —— 「判据不读负载」那一族的 tech lead —— 按真实使用攒出来的需求书）。它的正文在下面**原样保留**（第一节到第八节）；本文件在正文之前只加**两处事实更正**与**一处范围裁定**。

**base 提交**：`9466cd15`（写这份文件时的 main）。一票一工作树，一票一 commit，前缀 `readings:`。

**两处事实更正（需求书写完之后变了的事）**：

1. 结果文件头里**不再有** `load = …` 那一格（「判据不读负载」那一族的票 04 已落地）：跑档位再也不必声明任何东西。所以 §二.1 例子里的 `load=not-declared` 与 §二.6 的「按声明负载交叉列表」**作废** —— 解析器**不许假定头里有哪些键**，缺键要如实说「缺」。
2. `module` / `block` 那一族的记录**还会变**（那一族的票 01–03 正在飞：死块的现场、未判定那一个自己的退出码）。⇒ 解析器**按 `kind` 与字段名读，不按行序、不假定字段集合**；未知 `kind` 与未知字段**报出来并保留**。

**范围裁定（tech lead 拍的）**：

- **票 01 = 解析器本体**（库 + CLI + mise 壳 + 自检档判据 + 一行文档）：§二 的七个动词、§三 的四条输出硬要求、§五 的边界全做。§四 表里「runner 收尾调它」那一行**不进票 01**（runner 正被别的票改，而且那让跑档位依赖解析器）。
- **票 02（后置）= 写入端那四件字段 + runner 收尾印 verdict**：§一 的四件是**提案**，按 §一 末句**不堵票 01**；runner 收尾那一次调用与它同一票（一处来源：只留一份「怎么读一趟」）。
- **ADR**：§七 说读数格式「很可能值得一条 ADR」—— 先记着（票 02 的候选），不并进票 01：那一族的票 12 正在写它自己的 ADR，两条一起写会打架。

---

# handoff：测试输出 `.jsonl` 的解析器（需求 + 建议）

写给下一个 agent。**这份是需求书，不是实现**：用户想给测试输出的机读孪生写一个解析器，下面是「一个长期用这些读数做验收的 agent（tech lead）在真实使用中攒出来的需求与建议」。请把它当**输入**，先跟用户确认范围再动手。

## 现场（先读这些，别照抄我的转述）

- 结果文件由 **`tests/run_all_collect.py`** 写；判它们的判据在 **`tests/test_run_all_result_file.py`**（孪生文件的形状在那里定义）。
- 一趟一对：`build/test-results/<UTC>-<tier>-j<N>.txt`（人读）+ 同名 `.jsonl`（机读孪生，两份同源）。
- 仓里的分工与档位纪律：`docs/agents/test-disciplines.md`；命令面 `mise.toml` + `mise-tasks/test.py`；Windows 陷阱 `docs/agents/windows-pitfalls.md`。
- 我观察到的记录形状（**只是快照，真值以上面那两个文件为准**），6 种 `kind`：
  - `header`：一个自由键值袋，**多个值是一整段英文散文** —— `tier / jobs / pattern / exe / exe-mtime / stale / utc / perf-target / prestage / prestage-command / collected / not-run / compare`
  - `run`：`tier / jobs / elapsed / cases / passed / failed / errored / skipped / unknown`（干净）
  - `stage`：`name / ran / rc / elapsed / command / why`
  - `module`：`module / cases / blocks / window_cold_starts / cold_start_budget / status`（**没有 pass/fail、没有 elapsed**）
  - `block`：`module / block / pid / rc / elapsed / cases / status`
  - `perf`：`module / block / elapsed / target / rc / cases`
  - `case`：`case`（`module.Class.method` 全名）/ `status / reason / elapsed / module` —— **红的那一行要害就在 `reason` 里**

## 一、先补写入端缺的结构（比解析器任何功能都值钱）

下面这几件**解析器造不出来**，只能请 `tests/run_all_collect.py` 的属主补字段。

1. **`header` 现在是散文**：`exe-mtime / stale`（整段判词）/ `not-run`（整段 + 模块清单）/ `collected / compare`。请补：`run_id / checkout / branch / head / dirty / exe_sha256 / exe_mtime / stale(bool) / cpu_count`。
2. **`module` 缺 pass/fail/errored/skipped/unknown 与 elapsed**（现在只有 cases/blocks/冷启/status）⇒ 想知道「哪个模块红了几条」必须自己 join 三千多条 `case`。
3. **`block` 缺现场**：红的时候我要看断言上下文 / 那台的 stdout+stderr。给个 `log_path`（或尾巴几百字节的 `tail`）就够。
4. **`header.compare` 是宝贝，请结构化**：它已经写明「哪些字段是可变的」—— 这是「怎么比两趟」的中心定义。

**范围建议**：解析器可以先在**现在**这份文件上做起来；第一节是**给写入端的提案**，别把它当成解析器的前置条件去堵住进度。

## 二、要的功能（按我会用到的频次排）

**1. `verdict`（一行 + 退出码）**：自带身份（run id / tier / 树 / commit / 脏不脏 / exe / 声明负载）；退出码 0 全绿 / 1 有非通过 / 2 用法错。

**2. `failures`**：红的那几条，一行一条 + 原因一行；`--tail` 才去展开现场。

**3. `compare A B`**：默认**只打印变化**；**相同的折叠成一个计数**；**只在一趟里存在的 case** 单独一类；忽略哪些字段由 `header.compare` 那份契约决定，**不要**让用户选。

**4. `modules`**：每模块一行 —— cases / pass / fail / err / skip / unknown / blocks / rc / elapsed / cold_starts / budget；可排序；预算越界单独标。

**5. `not-run` / `unknown` 专项**：这一档**没跑什么、为什么没跑**（档位关系、per-item 的 skip/unknown 原因）。

**6. `timing`**：跨多趟按 case 聚合 elapsed（中位 / 最大 / p90），列出**尾巴最长的 case**；`perf` 记录（elapsed vs target）也给一栏。

**7. `latest` / `find`**：给一棵树列最近几趟，以及「X 之前最近一趟绿的」；多树一张表（每棵树最新一趟 + commit + 脏不脏）。

## 三、输出形状的四条硬要求

1. **默认输出有界**（十几行以内），`--all` / `--limit` / `--json` 才展开。
2. **身份字段永不截断**（模块名、case 全名、reason、树 / commit / exe）。
3. **一段输出自带身份**：第一行必须是 `#run_id tier tree@commit exe`。
4. **词汇跟 runner 一致、可 grep、计数顺序固定**；`--json` 与 `--md` 两个出口都要。

## 四、放哪里（建议，已跟用户讨论过）

| 东西 | 放哪 | 理由 |
|---|---|---|
| 解析逻辑 + CLI | `tools/test_readings.py`（单文件、只用标准库） | 与 `tools/check_portable*.py` 同形；可被 import |
| mise 壳 | `mise.toml` 的 `[tasks.readings]` | 薄壳 + 发现性 |
| runner 收尾调它 | `tests/run_all*.py` 里 import | 一处来源（**票 02**，不在票 01） |
| 判据 | `tests/test_readings_report.py`，**自检档** | 读数机器 |
| fixtures | 那个判据自己拥有的小目录 | 不塞进 `src/fixtures` |
| 一行说明 | `docs/agents/test-disciplines.md` | 让下一个 agent 找得到 |

## 五、边界（本仓的哲学）

- **不要替换 `mise run test`**。解析器是**读者**：① 读写耦合（要在别人那棵树的结果、以及复制到证据目录的旧 `.txt` 上工作）；② 两个入口漂移；③ 读者进判者的位置；④ 它回答的本来就该是「**这一份已经存在的读数**说了什么」。**可以**让 runner 收尾时调它打印 `verdict`（2–6 行）。
- **只读**：不改结果文件、不触发跑测试、**不重算** pass/fail。
- **永不裁定 `flaky`**：只给**形状事实**（`rc=1` + `cases=0` + 两路空 + 同时有没有别人在跑），让人去判。
- **容忍未知**：未知 `kind` / 未知字段要**报出来并保留**，并给格式加 `format_version`；`.txt` 与 `.jsonl` **两种都能吃**。

## 六、我这一轮的真实用法

全是手工 grep + 小 python：① 读 `RESULT` 那一行；② 数 `status=fail|error`；③ 抽每模块的 `MODULE]` 行；④ 找 `worker … died with rc=1`、数 unknown；⑤ 跨趟比计数与模块行；⑥ 从 `block` 的 rc+pid 判「那一块是死了还是断言失败」；⑦ 用 `header` 里那几个散文值判断「这份读数能不能用」。**最想要的三件**：这份读数**属于哪棵树 / 哪个 commit / 哪个 exe**；**和上一次绿的那趟比到底变了什么**；**一次问完红的那条是什么形状**。

## 七、建议调用的技能

- **`grilling`**：动手前把范围压一遍（票 01 的范围已由 tech lead 拍在 `spec.md` 抬头）。
- **`writing-for-agents`**：要改 `docs/agents/test-disciplines.md` 时。
- **`domain-modeling`**：若读数词汇要进 `CONTEXT.md` 或一条 ADR（**票 02 的候选**）。

## 八、别踩的坑

- **Windows 写替换 flake**：`ReplaceFileW EIO (Win32 1175)` 会偶发地把一次编辑打回 —— 处置是**先读一次再写**（别盲重试）。
- **`--no-build` 会撞陈旧二进制守卫**：改动之后先 `mise run build`。
- **整跑有独占锁**：同一 checkout 同时只能有一趟整跑。
- **窗口冷启预算**：`module` 记录里的 `cold_start_budget` 越界是成本守卫，别当成功能红。
