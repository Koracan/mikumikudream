# 15: 最后一条空探针，并把三趟重新记一遍

**Status:** claimed

票 14 在清残影时发现一处边界外的遗留：`tests/test_141_a_run_keeps_no_window.py` 仍从 `test_111` 导入 `CONTINUE_RESET_ENV` 并设置 **已删掉的** `$MMDM_PHYSICS_CONTINUE_RESETS=1`，然后只断言 rc / JSON 非空——那是一条重复探针，判不到任何东西。

## 要做的

1. 删掉那条探针与它对 `CONTINUE_RESET_ENV` 的导入（若 `test_111` 里那个常量因此没人用，一并删；否则留着）。Report 写清：原来判什么、为什么它什么都没判、删掉之后谁保证同一件事（若有）。
2. 三趟整跑（独占机器）：`--tier fast`、`--tier self-test`、`--tier full`，各记 `counts:` 原样与结果文件名。`unknown` 也算不绿。
3. 在 `06-the-batch-closes.md` 末尾再追一小节「主控补记二：14/15 之后」，只写：三趟新读数、票 14 的第三份产物那一臂（含不存在时 skip 的口径）、以及本条探针的删除。不要重写前面的表。

## 边界

- 产品一行不动；只动 `tests/test_141*`、必要时 `tests/test_111*` 的一个常量、以及上面两份 `.scratch/` 文本。
- 不改读数、不改别的断言、不加任何 `$MMDM_*` 开关。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿。

## 验收

三趟全绿（`-j 14`）；`mise run lint` 绿。

## 判不了什么

写清那条探针删掉之后有没有留下没人拦的东西。
