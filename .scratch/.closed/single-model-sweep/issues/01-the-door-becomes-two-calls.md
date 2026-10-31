# 01: 判据那一道门改成两次调用

**What to build:** 判据那一侧开场的方式从"一次打开"改成"开空工程一次、往池里追加一份模型一次（需要时再装一份动作）"。这一张在旧的装载入口还活着的时候把门换掉，所以整套判据仍然绿；换完之后，后面那一刀删装载入口的爆炸半径只剩个位数模块。

**Blocked by:** 00

**Status:** resolved

- [x] 测试侧有一个 fixture 把"开空工程 + 追加模型 + （可选）装动作"拼一次，模块只写一句
- [x] 只拿装载入口当门用的模块都换成它，这些模块跑起来仍然绿
- [x] 换完之后，模块里点名那个装载入口的地方只剩判它自己语义的那几条（38 个文件，见下）
- [x] 这是一次机械改动：不夹带行为改动、不改产品（src/ 零改动）
- [x] 反证：让 fixture 只开空工程不追加模型，拿它当门的那些模块必红（四片各自做过，读数见下）

## 今天的样子

判据侧有 252 个模块（共 378 个）带引号点名那个装载入口，另有 12 个 tools 与 benchmarks 模块；逐条改成两次调用不是"顺手"，是一整批机械改动。而"追加一份模型"这条路早就完整：一次事务、一条撤销记录、发一个新身份、把当前模型站到新加的那一份上；窗口的导入行已经走的就是它。

## 判不了什么

这一张不判"那个装载入口该不该消失"——它只把门换成组合。组合不是第二处来源：事实仍然只有一处，fixture 只是把两次算子调用拼起来。


## Comments

落地：main `a58c8ac0`（集成分支上五个提交：`289911d0` fixture + 首 9，`1b4340c6`/切片 A 22，`e9579ec3`/切片 B 22，
`2edf6990`/切片 C 22，`05be8730`/切片 D 22；外加四条合并提交）。`src/` 一个字节没动。

### 门长在哪

`tests/door_support.py`，一处组合、两个入口：

    door(model, motion=None)          -> [("new_project", {}), ("import_model", {"path": model}), 可选 ("open_motion", ...)]
    door_script(model, motion=None)   -> 同一道门落成脚本正文（一行一次调用、行尾换行）

模块侧只写一句。这不是第二处事实：它只是把三次算子调用拼在一处，事实仍在算子表里。

### 读数（主控独立复核，不是复述各片）

    集成分支快档  2026…-fast   counts: cases=2119 passed=2119 failed=0 errored=0 skipped=0 unknown=0 => green
    集成分支全量档             counts: cases=2297 passed=2297 failed=0 errored=0 skipped=0 unknown=0 => green
    基线（ea7fc6f5）快档 2119 / 全量档 2297 —— **用例数与判决一格都没变**

四片各自的窄跑与反证（每片都做过"把 fixture 的 import_model 删掉，代表模块必红"）：

| 片 | 提交 | 文件 | 窄跑 |
| --- | --- | --- | --- |
| fixture + 首 9 | `289911d0` | 10 | 96/96 绿 |
| A | `1b4340c6` | 22 | 199/199 绿（主控重跑 206/206） |
| B | `e9579ec3` | 22 | 162/162 + full 15/15 绿（主控重跑 185/185） |
| C | `2edf6990` | 22 | 219/226 绿（7 skip 是便携包不在；主控重跑 283/283） |
| D | `05be8730` | 22 | 159/159 + full 25/25 绿（主控重跑 124/124） |

反证原文一例（切片 C）：`counts: cases=34 passed=0 failed=5 errored=29 => not green`，红里点名产品的具名拒绝
`there is no model yet - a motion hangs off a model … a NAMED REFUSAL`。

### 换门顺带挪的格子（都是模块自己的账）

- 步位/行数下标（`[STEP]`、`[PHYSICS]` 条数、`viewports[n]`、`GREEN_STEPS`、`READS`、`SETUP_CALLS` 5→6 之类）；
- 自报标签改成中性命（`SAID open_model` → `SAID new project` 一类）；有几处只有自报、无人读的 `say(...)` 删了；
- 门之后 `dirty` 短暂为 True（`import_model` 是一笔编辑）：判"干净会话/关窗不询问"的四处（`test_130`、`test_184`、
  `test_262`、`test_210`）先 `save_project` 落到存盘点，断言一格没删；
- `test_183` 的 `PROBE_HEAD` 删掉两个死常量 `MODEL`/`MOTION`（换门之后它们是同一份路径的第二处来源）。

### 留给票 09 的（38 个文件仍是 `open_model`，一字未动）

- B 桶 7：`test_64`、`test_112`、`test_114`、`test_137`、`test_203`、`test_258`、`test_281`；
- C 桶 11（门之后的绝对撤销读数）：`test_59`、`test_61`、`test_66`、`test_91`、`test_92_what_the_port_runs`、
  `test_141`、`test_150`、`test_154`、`test_192`、`test_195`、`test_197`；
- 判的就是"换一份模型"这件事本身（中途替换语义）：`test_129:289`、`test_169:679`、`test_175:101`、`test_202:200`、
  `test_249:351`；
- 门之后读绝对撤销读数、因此退回去的：`test_28:552`、`test_127:128`、`test_201:114`、`test_257:390`、`test_264:671`、
  `test_274:376`；以及 `test_193:288`（共享脚本的第二次 undo 假设开场没留撤销记录）；
- 入口自己的语义（空路径触发文件对话框、具名拒绝、期望文本）：`test_60:177/:184`、`test_98:489/:821`、
  `test_210:119`、`test_63:176`、`test_65:438`、`test_186:65`；
- 共享支持模块：`tests/control_port_support.py` 的 `OPEN_THE_MODEL` / `OPEN_THE_FIXTURE`，
  `tests/window_ledger.py` 的散文副本。

### 一条产品欠账（归票 06，不是这张的）

如果用 `new_project` 开场，内置 profile 的"回退到内置默认"那条 WARN 不再被说出来（`profile_origin=builtin-default`
说明回退发生了），而 `open_model` 那条路会说。判据 `test_65_physics_in_the_window.test_the_fallback_is_named_and_not_silent`
今天仍走老门所以还是绿的，一旦票 09 碰它就会红。复现：隔离 exe + 空的 `MMDM_PROFILES_DIR`，三份两行脚本
`grep -c 'built-in default'` 得到 `open_model=1 / new_project=0 / 门=0`，换顺序重跑稳定 `0/1/0/1`。

### 判不了什么

这一张不判"那个装载入口该不该消失"——它只把门换成组合。组合不是第二处来源。
