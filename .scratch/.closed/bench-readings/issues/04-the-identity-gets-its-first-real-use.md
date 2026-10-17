# 04: 身份的第一次真用 —— test_119 搬进 bench

**What to build:** `test_119` 那四条比例（实时臂 vs 导出臂）搬进 bench 成为待测项；它的读数**必须**声明这一跑是哪一份预览、世界从哪一帧起——因为它的判据按定义在一条**不可复现**的预览上量。

**Blocked by:** 01

**Status:** done（2026-10-11，分支 bench/04-test-119-moves-out：`a23a995` 搬家 + `f8c724e` command 那一格 + `26e1da8` 反证臂常驻（tech lead 复核后返工）；已合进 main（merge `6e94f96`））

- [x] 四条比例照搬（实时臂不随帧深长、导出臂要长、两臂相差、实时臂的增长份额），含控制臂与反证臂。
- [x] 读数行带身份：哪一份预览、世界从哪一帧起；缺了 ⇒ 标 invalid（**不许**静默按缺省值算）。
- [x] 反证：把两条臂喂成同一份读数 ⇒ 判据必须红。
- [x] `test` 侧同 03：一次提交里切掉搬走的那一半。

## 落地形状（三个提交）

* `a23a995` 新建 `benchmarks/nothing_replays_unless_named_in_real_time.py`（**一条待测项** `the_replay_account_in_the_two_previews`，四条比例是它的四条判据）+ 改 `tests/test_119_nothing_replays_unless_named_in_real_time.py`（切走 3 个判据函数 + 4 个常量 + **8 条用例**，-215 行）。切法是**同一票 03 的切法**（已裁决）：留下的三样不读墙钟 —— **产物逐位相同那条字节判据**、两份世界的控制组、`edit_digest` 计数前提 —— 仍在快档里，所以模块**不删**、仍起 2 台窗口，`run_all_collect.py` 的预算行与 `# WINDOW-MODULE:` 标记**一个字不动**（两半天然一致）。
* `f8c724e` `command` 那一格改成**这次读数所量的那串产品命令**（11 条请求、1182 字符、一行 `" | "`），条目自己的 runner 调用挪进读数 `item_argv`。
* `26e1da8`（**tech lead 复核后返工**）：控制臂与反证臂**常驻在待测项里** —— `run()` 每次真跑都拿**它自己这一跑的读数**喂同一张臂表（`arm_verdicts` / `arm_vacuity_problems`，与自证 CLI **共用**、不是第二份实现）：5 条控制臂必须绿、5 条反证臂必须红并点名相名 + 那两个数；**任何一臂判空 ⇒ 这条待测项按名字作废**（`spins on nothing`）。判词压成 4 行转录（runner 那条 `[BENCH-ITEM]` 仍在尾巴里）。自证 CLI `--against <jsonl>` 保留（重新喂存盘读数），但不再是反证臂的唯一住址。
* 身份那三格按**契约**写成复合字符串（一次跑两条臂）：`preview="real-time + export (one offscreen window each, in this one run)"`、`world_frame="real-time 600 / export 600"`、`start_frame="real-time 0 / export 0"`，逐格的机器面读数（`real-time.preview` / `export.start_frame` … 带原类型）落在 `[READING]` 行里。

## 复核（tech lead 独立做）

| 检查 | 结果 |
|---|---|
| 分支状态 | `bench/04-test-119-moves-out` = `26e1da8`，工作树干净；只动它那两个文件（+725/−215）；`run_all_collect.py` 没动；票 02 的地盘一个字节没碰 |
| 我的独立复跑（返工后） | `mise run bench --no-build` ⇒ RC=0，`3 item(s), 3 measured, 0 void, 0 invalid`（`…/20261011T074208Z-lead-recheck.txt`）；转录里 4 行臂表：`control identity-declared=green real-time-does-not-pay=green export-pays=green two-arms-apart=green real-time-growth-is-a-share=green | counter-proof fed-the-export-readings=red … identity-stripped=red` + `[BENCH-VERDICT] green` |
| 反证（返工前那一版是手工 CLI；返工后常驻） | 把一条反证臂喂成"健康读数" ⇒ RC=11，`invalid=the criterion is red: the counter-proof arm fed-the-export-readings spins on nothing …`（文件里那一跑的臂行当场显示 `fed-the-export-readings=GREEN`）；修好后与动手前 sha256 **逐字节一致**（`96c08bdc…`）；再跑即绿 |
| 身份那半 | 真待测项摘掉 `preview` ⇒ `status=measured invalid=missing-premise`（点名缺哪一格）+ 同跑其余照出；另一条端到端反证把两条臂喂成同一份读数 ⇒ 判据红并点名 6.81x / 1.00x / 1.00 那三个数 |
| `test` 侧 | 留的 6 条 6/6 绿；**快档收集集 2365 → 2357，差的 8 条正是切走的用例数**（实现子代理比过绿跑与红跑的收集集逐名相同） |
| 常量 | `FLAT_RATIO=2.5` / `GROWTH_RATIO=4.0` / `APART_RATIO=4.0` / `GROWTH_SHARE=0.25` 一条没动；判据函数逐字搬 |

## 登记

* 票据给了两条可用输入：**GUI 窗口入口不接受 `--preview`**（实测拒绝文本），所以窗口那一族**不许靠缺省**，要记下并校验会话自己的 `preview` 格（票 05 也踩到同一条）；**余量在负载下变薄**（导出臂"深比浅" 4.5868 对门槛 4.0；同机更安静时 7.43 / 9.53）—— 已转给票 06 当加厚估计量的靶子。
* `test_tools_mise_test` 一次整档内 2 条 flake（假 `.bat` shim 未识别），模块单跑 32/0、整档第二次 231/0 ⇒ 按环境记档。
