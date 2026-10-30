# 10: 读着机器负载的那条臂，删掉

**Status:** claimed

`tests/test_114_the_world_keeps_running.py` 里有一条判据它自己写明了“几格是这台机器的负载，不是产品，折扣 `HIDDEN_START_SHARE` 就是给它的”（第 142 行附近）。
按 `docs/agents/test-disciplines.md` 第 3 条与 `PHILOSOPHY` 的“我们讨厌测试”，**判据不许读负载**：一条靠阈值吸收机器忙闲的判据，在更忙的机器上会无辜变红，在更快的机器上又什么都不判。

## 要删的那一条

`hidden_start_problems(...)`（以及它的两条臂：`test_the_world_starts_again_only_after_the_window_is_back`、`test_a_world_that_ran_from_the_first_poll_turns_that_criterion_red`）：
它把“世界什么时候开始走”折算成“轮询格数不得少于名义跨度的 0.4”——**那个格数就是负载**（它自己量到名义 300 格在重活时只走到 240）。

## 要留的那一条

`hidden_beats_problems(...)`（`test_the_world_holds_still_while_the_window_is_out_of_sight`）：它判的是“看不见的时候常驻推进**一次都没动**”——那是一个精确的 0，与机器忙闲无关；它带着自己那条从外面改读数的红臂。

## 要做的

1. 删 `hidden_start_problems` 与它的两条臂、`HIDDEN_START_SHARE`、`nominal` 那些专为它存在的计算与读数（若另有读者就留着并说明）。
2. Report 里写清：原来判什么（“世界在窗口回来之后才开始走”）、为什么删（它靠轮询格数吸收负载）、什么条件下该重立（产品自己能报出“世界从第几拍开始走”这样一个不随负载变化的格子时）、删掉之后没人拦什么。
3. 不许把阈值改小/改大了事（那是把一条负载判据调得看不出来）。`test_110`、`366`、`367`、`379` 不许动。

## 验收

`test_114*` 绿（整个模块）；整档 `mise run test --tier fast --no-build -j 4` 绿（`unknown` 也不许有）；`mise run lint` 绿。
