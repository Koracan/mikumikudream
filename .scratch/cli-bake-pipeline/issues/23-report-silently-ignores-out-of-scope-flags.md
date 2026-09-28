# 23: `report` 会**静默忽略**适用域之外的旗标（绿色可能什么都没判）

**Status:** ready-for-agent

## 症状（tech lead 在最终验收时撞到）

```
./build/mmdm.exe report --verify q1/manifest.json --h1-mode replay
  -> rc=0，输出里**完全没有 H1 段**（grep H1|NOT_APPLICABLE 计数 = 0）
```

`--h1-mode` 是 H1 的适用域开关，但它只有在**真的会算 H1** 的入口下才有意义（`--artifacts` / `--samples`）。与 `--verify` 一起给时，它被**接受但静默丢弃**，而 rc=0 只是「清单摘要校验通过」。

**为什么这很危险**：我本人就把这个 rc=0 读成了「H1 stability 通过」写进验收记录（实际 stability 是 **rc=1 FAIL**）。这正是本会话反复出现的那一类事故 —— **一个看起来像信号的绿色，其实什么都没判**（同族：构建失败后 `build.bat` 仍打印 `[OK]`）。

## 要做什么

1. 列出所有**只在算 H1 时才有意义**的旗标：`--h1-mode`、`--velocity-limit`、`--converge-limit`、`--displacement-limit`、`--penetration-limit`、`--penetration-tolerance`、`--persistent-frames`、`--absolute-speed`；以及只在 `--artifacts` 下才有意义的 `--model`、`--samples`。
2. 当这些旗标被给出、而当前组合**不会计算 H1** 时：**报错退出（rc=2）**，信息里点名**是哪几个旗标**被忽略、以及**为什么**（说清哪个入口才会算 H1）。—— **不要**「警告后继续」：本次教训表明 rc=0 会被读成判据通过。若将来确有需要，再加显式的 `--allow-ignored-flags`。
3. 保留合法组合不变：`--artifacts <manifest> --h1-mode stability|replay`、`--samples <jsonl> ...`、纯 `--verify`（不带上述旗标）必须照旧工作。
4. **能红用例**（`tests/test_23_report_flag_scope.py`）：
   - `--verify <m> --h1-mode replay` ⇒ rc=2 且 stderr 点名 `--h1-mode`；
   - `--verify <m> --velocity-limit 1` ⇒ rc=2 且点名 `--velocity-limit`；
   - 同一份清单：`--artifacts <m> --h1-mode replay` ⇒ 照旧 rc=0 且**输出里必须有 H1 段**；
   - 纯 `--verify <m>` ⇒ 照旧 rc=0。
   **反证**：把新增的守卫短路（一律放行）⇒ 前两条当场红；还原后全绿。
5. 顺手核一遍**其它算子有没有同类问题**（`bake` / `export_abc` / `dump_bones` / `generate_fixtures` 的旗标在互相冲突时是否也被静默忽略）：逐个给结论（有/没有），**有的就一并报错**；没有的也在票面记一句「已核，无此问题」。

## 验收

- 忽略旗标一律 rc=2 + 点名；合法组合零变化（用实测 rc 与输出文本作证）；
- 用例含反证；
- 票面记录 H1 的**正确调用**（`--artifacts <manifest> --h1-mode ...`）与三种模式各自的 rc。

## 边界

- 可写：`src/report/report_operator.cpp`、`src/cli/main.cpp`（只为旗标校验）、`tests/**` 你自己新增的文件、本票面；
- **别碰** `src/eval`、`src/physics`、`src/bake`、别人的测试；
- 绝对路径；用 `C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe`；不并发跑构建/测试；每段绿点提交。

## Comments

- 2026-09-28 建档（tech lead）：来自最终验收时我把 `--verify --h1-mode replay` 的 rc=0 误读为「H1 replay 通过」。真实结果：stability **rc=1 FAIL**（`final_velocity_converged` 69.62 > 0.5、`longest_persistent_penetration` 21 帧），replay **rc=0 PASS**（两条判据列为 NOT_APPLICABLE）。