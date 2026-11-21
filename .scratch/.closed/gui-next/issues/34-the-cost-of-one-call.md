# 34: 算子逐次调用的开销进 bench，口径 median of medians，单算子超 20 µs 打警告

**What to build:** `benchmarks/` 下新增一条待测项：量「脚本里循环调一个算子」的每次开销。

**Why（用户定的）**：`select_key` 这类算子会被脚本循环调用，逐次开销要在 ~20 µs 级别。现在没有任何读数盯着它，退化只能等手感变慢。

**Blocked by:** 32（`select_key` 的参数形状定下来之后再量）

**Status:** ready-for-agent

## 口径（用户点名）

- **median of medians**：跑 R 轮，每轮 N 次调用，**每次调用单独计时**取该轮的中位数，再取 R 个中位数的中位数；报 µs。
- R、N 写进代码常量并说明为什么（要压住调度抖动，又不能让一条待测项跑太久）。
- **单算子 > 20 µs 打一行警告**（`[WARN]`），**不判红**：这是绝对量级读数，随机器变；警告是给人看的。
- 阈值 20 用一个具名常量，注释只写「为什么是这个数」（用户定的目标）。

## 要量的算子（最小集，可扩展）

`select_key`、`set_frame`、`motion_set_key`，外加一条只读算子当基线（`time_view` 或 `keypose`）。每条各自一行读数。

## 与既有 bench 的契约

- 照 `benchmarks/registry.py` 的声明形状（`# BENCH-ITEM:` 标记 + `BENCH_ITEMS` + `run_item`），用 `control_port_support` / `gui_shell_support` / `door` 里已有的实现，不另造一套「怎么起窗口」「怎么发一条请求」。
- 结果里要有 `duration_ms`（runner 的契约），agent 自己确认这条待测项在 `mise run bench` 里跑得通、读数进文件。
- 机器前提、身份（逐字命令行）该给的要给；不满足就跑不成而不是量出一个假数。

## 校准（防止量出假数）

我在 CLI 上手量过一次，用它们对表（CLI 里没有窗口，量的是同一条算子门）：

```
select_key  replace   5.4 µs/call
select_key  add       5.4 µs/call
set_frame            16.9 µs/call
选中 200 键时 set_frame 18.6 µs/call
```

如果你的读数与这个差一个量级，先怀疑量法（计时包含了什么、有没有把窗口往返算进去），别急着报退化。


## 会话必须是标准的那一份（用户定的）

标准模型 `miku.pmx` + 标准动作 `lamb-long.vmd`，用 `tests/ground_truth.py` 的 `require_miku()` / `require_lamb()` 取（别另写一份路径）。它们不在仓库里（legal），拿不到就按 bench 契约走「前提缺 / invalid」，不许静默跳过、不许换夹具凑数。两个文件的路径与 sha256 进读数。

`assets/fixtures/content-rich.pmx` + `append-keys.vmd` 那对**不用**：它们是为小读数做的，键少骨少，量不出真实会话的门。

## 判据

- [ ] `mise run bench` 里这条待测项跑通，两份结果文件里都有它，`duration_ms` 在。
- [ ] 输出的表里每个算子一行：名字、median-of-medians µs、是否 > 20。
- [ ] 造一个**故意慢**的对照（例如在一个循环里调 100 次 `motion_set_key` 之后再量），确认警告真的会打——不然这条警告没人验证过会不会响。
- [ ] 不新增算子；不改 `src/`（除非发现量不出来必须加一格读数，那就先在票面说明）。

## 不许碰

runner 与 registry 自己的判据、其它待测项、`src/`。

