# 23: `report` 会**静默忽略**适用域之外的旗标（绿色可能什么都没判）

**Status:** done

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

- 2026-09-28 实施（分支 `fix-t23-out-of-scope-flags`，实现提交 `ee62bf5`，本段所在提交是票面）：**改完，三态都实测过**。
  **rc 的语义 = 判定结果，不是「执行完成」** —— 下面 §3 的三态就是为这句话钉的：① rc=2 = 拒绝执行（什么都没判，就不许给绿色）；② rc=0/1 = 真实判定；③ 守卫拿掉后 rc=0 且什么都没判（反证）。

  ### 1) 改了哪几处

  | # | 文件 | 改动 |
  |---|---|---|
  | 1 | `src/report/flag_scope.h` / `flag_scope.cpp`（新增） | report **每个 flag 生效的入口 + 它需要什么**，聚成一张表，**唯一一份实现**；CLI（execute **之前**拦住 → rc=2）与算子自己（覆盖 Python 的 `execute_operator` 与任何直接调用者）都调它 —— 不存在两份会漂的清单。表里没有的 flag（将来新加的）**拒绝而不是猜**；给了空值（`--h1-mode ""`，shell 变量没定义那种）也拒绝 |
  | 2 | `src/cli/main.cpp` | `report` 的适用域检查（rc=2 + 一行点名）；顺手把 `mmdm --help <op> <多余参数>` 从「静默丢弃」（`mmdm --help bake junk` 照旧 rc=0）改成 rc=2 |
  | 3 | `src/report/report_operator.cpp` | 30 个参数的 help 文本逐个写明「only honored by …」（票 E1 的 `mmdm --help report` / `mmdm report --help` 同步体现「某个 flag 需要另一个 flag」，不再滞后成新的谎言） |
  | 4 | `tests/test_23_report_flag_scope.py`（新增，10 个用例） | 越界 rc=2 + 点名（含空值/其它算子的旗标）、纯 `--verify`/`--artifacts` 零变化、正对照（H1 段真的在 + rc=判定）、help 里的约束 |

  ### 2) 审计表（操作子, flag, 触发条件, 现在的行为, 决定）

  | 操作子 | flag | 触发条件 | 现在的行为（改前/实测） | 决定 |
  |---|---|---|---|---|
  | `report` | `--h1-mode` | 当前入口不是 `--artifacts`（如 `--verify`） | 接受后丢弃；rc 跟 `--verify` 走（实测 `--verify <m> --h1-mode replay` → rc=0、H1 段计数 0） | **改**：rc=2 + 点名 `--h1-mode` 与它需要的 `--artifacts <manifest.json>` |
  | `report` | `--velocity-limit` `--converge-limit` `--displacement-limit` `--penetration-limit` `--penetration-tolerance` `--persistent-frames` `--absolute-speed` | 同上 | 同上（丢弃） | **改**：rc=2 + 点名（"it is an H1 threshold, so it needs --artifacts <manifest.json>"） |
  | `report` | `--model` `--samples` | 同上 | 丢弃 | **改**：rc=2 + 点名 |
  | `report` | `--output` `--h2` `--require-h2` | 同上 | 丢弃 | **改**：rc=2 + 点名 |
  | `report` | `--from` | 当前入口不是 `--compose` | 丢弃 | **改**：rc=2（点名 `--compose <out.json>`） |
  | `report` | `--inputs` `--outputs` `--operators` | 入口不是 `--compose` / `--write-manifest` | 丢弃 | **改**：rc=2 |
  | `report` | `--profile` `--profile-name` `--profile-version` `--substeps` `--gravity` `--fps` | 入口不是 `--write-manifest` | 丢弃 | **改**：rc=2 |
  | `report` | `--start` `--end` | 入口不是 `--artifacts` / `--write-manifest` | 丢弃 | **改**：rc=2 |
  | `report` | `--stamp` | 入口不是 `--compose` / `--artifacts` / `--write-manifest` | 丢弃 | **改**：rc=2 |
  | `report` | 任意 flag 给了**空值**（`--h1-mode ""`） | shell 展开了一个未定义的变量 | 算子把空值当「没给」→ 又静默丢弃 | **改**：rc=2（点名 "given with an empty value"） |
  | `report` | `--format` | 任何入口 | 生效（每个模式都渲染 text/json） | 无变化 |
  | `report` | `--manifest` `--verify` `--compose` `--artifacts` `--write-manifest` | 0 个 / 多个 | 已经是 rc=2（"exactly one of …"） | 无变化（守卫在 0/多个模式时不抢这条信息） |
  | `bake` | `--output` | 同时给了 `--output-dir` | **实测**：只用 `--output-dir`，`--output` 指的目录连建都不建，rc=0 | 保持现状（越界 `src/bake`）→ **报 tech lead**：建议"两者都给"时 rc=2 |
  | `bake` | `--substeps` | `--physics off` | **实测**：`0 step(s)`，只被记账/被 WARN 提到，rc=0 | 保持现状（越界 `src/bake`）→ 报 owner |
  | `dump_bones` | `--substeps` | 不给 `--profile` | **实测**：`--substeps 4` 与不给它输出**逐位相同**（物理根本没推进），rc=0；只有一条泛泛的 `eval.physics_not_advanced` WARN | 保持现状（越界 `src/eval`）→ 报 owner（票 05 的注释本来就说这个参数「原本只是参数位预留」） |
  | `dump_bones` | `--vertices` + `--format csv` | `--format csv` | 顶点旁路永远是 JSONL（help 明写 "as JSONL"） | 保持现状：help 已写明，不算「静默」 |
  | `export_abc` | `--substeps` | 不给 `--profile` | 有**显式 WARN**（"recorded but has NO effect: there is no --profile"），rc=0，值记进 manifest | 保持现状（越界 `src/export`）：不是静默；是否升级成 rc=2 由 t07 定 → 报 tech lead |
  | `export_abc` | `--manifest` `--expected-file` `--object-name` | 任何组合 | 三个都无条件生效 | 已核，无此问题 |
  | `inspect` | `--model` `--motion` `--format` | 任何组合 | 三个都无条件生效（无模式分支） | 已核，无此问题 |
  | `generate_fixtures` | `--output-dir` | 任何组合 | 唯一参数，无条件生效 | 已核，无此问题 |
  | `abc_selftest` | `--model` `--flip-winding` | 给了就生效（A/B 反证用） | 无条件生效 | 已核，无此问题 |
  | `physics_selftest` | `--profile` | 任何值 | **实测**：`--profile stable` 与 `--profile foo` 都不改变运行（永远 `builtin-mmd`）；未知名字有一条 WARN，**合法名字连 WARN 都没有** | 保持现状（越界 `src/operators`，t01）→ **报 tech lead** |
  | `physics_probe`（自检算子，plan §5 明说不在公开算子表里） | `--model` `--model2` `--model2_offset` | 同时给了 `--synthetic` | **实测**：结果的 `source` = `synthetic:three-modes`，PMX 被丢 | 保持现状：自检算子 + 越界 `src/physics`；报 owner |
  | `physics_probe` | `--instances` | 没有 `--synthetic`（model 模式） | **实测**：`--instances 5` 与不给它输出**逐位相同** | 同上 |
  | `eval_probe`（自检算子） | 全部 | — | 都在唯一路径上被读走（无模式分支），`--substeps` 恒有 profile 校验 | 已核，无此问题 |
  | `version` | — | — | 无参数 | 已核，无此问题 |
  | CLI 前端 | `--help <op> <多余参数>` | 例如 `mmdm --help bake junk` | 改前：多余参数被静默丢弃，rc=0 | **改**：rc=2 + 点名那个参数 |

  **越界项一律没有顺手改**（`src/bake`、`src/eval`、`src/physics`、`src/export`、`src/operators`、`assets/fixtures`）：纪律要求越界先停下报 tech lead，上表里已逐条写清建议。

  ### 3) 三种状态的实测输出

  被测二进制：本 worktree 的 `build/mmdm.exe`（`ee62bf5` 构建）；manifest = `build/test-tmp/t23-flag-scope/drop/manifest.json`（bake 出来的 single-body-drop 样机）。

  **① 越界旗标 ⇒ rc=2 且点名（改造后）**

  ```
  $ ./build/mmdm.exe report --verify <m> --h1-mode replay ; echo rc=$?
  [FAIL] report --verify <manifest.json>: refusing to run because these flags would have no effect here, and the green
  exit code would then be read as a verdict that was never judged: --h1-mode (only honored by report --artifacts
  <manifest.json>; H1 is only computed under --artifacts <manifest.json>, and --h1-mode is that computation's
  applicability switch; add --artifacts <manifest.json> or drop --h1-mode). Pass the entry point that honors them, or
  drop the flag(s). The CLI exits 2: rc is the judgement, not 'the run finished'.
  rc=2

  $ ./build/mmdm.exe report --verify <m> --velocity-limit 1 ; echo rc=$?
  [FAIL] report --verify <manifest.json>: ... : --velocity-limit (only honored by report --artifacts <manifest.json>;
  it is an H1 threshold, so it needs --artifacts <manifest.json>). ...
  rc=2

  $ ./build/mmdm.exe report --verify <m> --model assets/fixtures/single-body-drop.pmx ; echo rc=$?
  [FAIL] ... --model (only honored by report --artifacts <manifest.json>; H1 needs the PMX (bone hierarchy + rigid
  bodies), and H1 is only computed there). ...
  rc=2
  ```

  **② 正对照：`--artifacts` 下真的算 H1，且 rc = 真实判定（不是「跑了就算过」）**

  ```
  # 同一份 manifest + 同一份逐帧世界矩阵（把 落下物 逐帧平移 0.05 的 JSONL：一条"永不停"的动作）
  $ ./build/mmdm.exe report --artifacts <m> --samples never-stops.jsonl --h1-mode replay | head -3
  [INFO] H1 PASS | source=samples_jsonl frames=31 bones=3 samples=93
  [INFO] H1 stats: non_finite=0 | ... | final_segment_speed=1.50065661 (peak absolute 2.20107079) | ...
  [INFO] H1 mode: replay -- 'final_velocity_converged' and 'penetration_not_persistent' are physics-stability criteria
  and are not judged for an animation replay (they are listed below as NOT_APPLICABLE ...)
  rc=0                      # H1 段确实在，判定 PASS

  $ ./build/mmdm.exe report --artifacts <m> --samples never-stops.jsonl ; echo rc=$?     # 默认 stability
  [INFO] H1 FAIL | source=samples_jsonl frames=31 bones=3 samples=93
  [FAIL] H1 criterion final_velocity_converged: FAIL (observed 1.50065661 <= limit 0.5)
  [FAIL] H1 FAIL (6 of 7 judged criteria pass)
  rc=1                      # 同一份数据：rc 跟着判定走

  $ ./build/mmdm.exe report --artifacts <m> --samples never-stops.jsonl --h1-mode replay --velocity-limit 1 ; echo rc=$?
  rc=1                      # replay 也会红：不是"replay 就全放过"

  $ ./build/mmdm.exe report --verify <m> ; echo rc=$?        # 纯 --verify 照旧
  [INFO] verify manifest <m>: 3 entries (2 inputs, 1 outputs)
  [OK] report --verify: all sha256 digests and byte counts match
  rc=0
  ```

  **③ 反证（守卫拿掉 ⇒ ①当场变红）**

  ```
  $ git stash push -- src/cli/main.cpp src/report/report_operator.cpp   # 临时拿掉两个守卫调用点
  $ tools\build.bat                                                     # 重新构建
  $ ./build/mmdm.exe report --verify <m> --h1-mode replay ; echo rc=$?
  [INFO] verify manifest <m>: 3 entries (2 inputs, 1 outputs)
  [OK] report --verify: all sha256 digests and byte counts match
  rc=0
  $ ./build/mmdm.exe report --verify <m> --h1-mode replay | grep -c H1   # H1 段
  0
  $ python tests/run_all.py --mmdm build/mmdm.exe --pattern "test_23*.py"
  FAILED (failures=5)   # 9 个用例里 5 个红，首条就是 "0 != 2"（①）
  $ git stash pop && tools\build.bat                                    # 还原
  $ python tests/run_all.py --mmdm build/mmdm.exe --pattern "test_23*.py"
  OK  [OK] 10 个用例全部通过
  ```

  全套：`446 个用例，1 个失败/出错`，唯一的失败是 `test_02_fixtures.test_committed_assets_match_the_current_code`（`append-chain.vmd` 陈旧）。

  ### 4) H1 的正确调用与三种模式的 rc（实测）

  - 入口：**必须** `--artifacts <manifest.json>`（`--samples <jsonl>` 只是替换"重放哪份逐帧数据"，它**仍然**要靠 `--artifacts` 选中入口）；
  - `mmdm report --artifacts <m> [--samples <bones.jsonl>] [--h1-mode stability|replay] [阈值…]`；
  - 同一份 manifest + 同一份世界矩阵：**stability（缺省）= rc 1（FAIL）**、**replay = rc 0（PASS）**、**replay + 收紧阈值 = rc 1（FAIL）**；
  - 纯 `--verify <m>` = **rc 0**，与 H1 **无关** —— 这正是票面那次误读的来源。

  ### 5) 顺带发现（与本票无关，但别让它烂掉）

  `test_02_fixtures.test_committed_assets_match_the_current_code` 在**基线 `c54b15a` 上就是红的**：`assets/fixtures/append-chain.vmd` 与当前代码生成的不一致（实测：把本票两个源码文件 `git stash` 掉、重新构建再跑，同一条照样失败）。成因看提交历史就清楚——样机最后落在 `e18e0e7`（t02g），之后 `50b7dc1`（t25：样机生成器不再把相机帧写进模型动作）、`527a445`/`2a62c1e`（t24 插值块字节序）等又动过生成侧，而 `assets/fixtures/**` 没有跟着重新生成。**本票边界明确禁止写 `assets/fixtures`**，所以只记账、报 tech lead（重生成一次样机即可，票 02/25 的活）。
