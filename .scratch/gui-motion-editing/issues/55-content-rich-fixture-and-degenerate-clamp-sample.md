# 55: ★ 自造「内容丰富」的入库动作样机 + 退化形状/夹取样机：把票 51 那 8 个模块改向库内字节 ★

**Status:** proposed（票 51 第一轮的续；★ 本票**碰 @src/** **★ ⇒ 必须在本树真构建）

**决定人**：tech lead（2026-09-29）。票 51 第一轮的裁决：8 个模块**不走"删用例"**，走 ★ **(a2) 用我们自己的生成器造内容丰富的入库样机** ★。

## 为什么（一句话）

票 51 把 21 个模块从第三方资产上摘下来了，但另外 8 个模块把"源动作"当**内容丰富的输入**用（任意骨/任意帧要有键、要有非规范块、要大帧域），而库内那份能驱动完整人物模型的动作只有**一轨**（@左足ＩＫ@、帧 0..120）⇒ 那 8 个模块只能留在第三方依赖上。本票用**我们自己的生成器**造出"内容"来，让判据重新落在**库内字节**上。

## 范围

### A. 新样机 1：@assets/fixtures/content-rich.{pmx,vmd}@（名字待定，随实现改）

从 8 个模块的**实际需要**反推（逐条读它们的 setUpClass / 断言后再定数，不许拍脑袋）：

| 需要的"内容" | 为什么（哪个模块要） | 生成器侧要加的口子 |
|---|---|---|
| **多骨多帧、稀疏 + 局部稠密** | `test_18_keyframing_loop`（任意骨/任意帧上有键）、`test_33_write_back`（帧 518 那类"末帧也有一条键"）、`test_36_session_honesty`（活帧域/收缩）、`test_20_project_file`（未编辑动作逐字节往返） | spec 里逐骨写键（已有能力）+ 帧域放大到 ≥ 600 |
| ★ **非规范 64 字节插值块** ★ | `test_20_project_file` 的"按规范重建块"镜像、`test_32_motion_edit` 的"替换键要带走非规范块"、`test_23/25` 的"原样交还" | `io::VmdBoneKey` 已有 `raw_interpolation` ⇒ spec 加一个"这条键的块 = 我给的 64 字节"的字段 |
| ★ **扁平记录顺序（交错）** ★ | `test_32_motion_edit`（插入槽位 = 扁平下标；`test_23/25` 的交错轨道） | `io::VmdBoneKey::file_record` 已有 ⇒ spec 允许**显式给记录顺序**（生成器按它摆记录） |
| **稀疏 + 非默认曲线** | `test_35_inserted_curve_rule`（两个调用点对同一键写同一组曲线） | spec 允许逐键给四条曲线（已有能力？实现时确认） |
| **付与子/IK 链节** | `test_37_refuse_ik_solved_keys`（拒给 IK 链节/付与子写键）、`test_41` 的反证②（公式要源动作**给付与子**带键） | 复用 `append-chain.pmx` / `single-leg-ik.pmx` 的模型，只加动作？—— **若一条动作要同时覆盖，就造一条"多骨 + 带付与子/链节键"的动作** |

★ 措辞纪律（票 51 正在清摘要）★：notes/manifest/README 里**不许**出现任何第三方资产的**名字 / sha256 / 字节数 / 样本数 / 统计**。形状存在的理由写成**我们的要求**（"我们的读侧必须处理 X"）；确需历史时只用标准标记「（历史触发点；见证已按政策移除，数字不可再生、不再作为判据）」。

### B. 新样机 2：@assets/fixtures/degenerate-clamp.{pmx,vmd}@ ★ 恢复被删掉的覆盖 ★

票 51 删掉了 `test_08_h1::H1RealMotionModeTest`（零厚度盒 + 持续穿透），并把 `test_05_physics` 的 `clamped == 6` 改成 `== 0`（**夹取路径不再被任何"真实资产"触发**）。本票要把这两族**在库内重新立起来**：

1. **零厚度盒 + 一条持续穿透对**：盒刚体的一个轴尺寸 = 0；两个刚体在 ≥ N 帧上持续互相穿透（"最长穿透对"要被**点名**）。
2. **夹取**：刚体的 angular damping **> 1.0**（触发 clamp）+ 合法的 0.99..1.0 档（反向对照：不许误报）。
3. **极端值**：±inf / 1e30 / friction=0 / restitution=0，原样穿过并点名。
4. ★ 指名判它的用例 ★（写进票面 = "**覆盖已恢复**"，不是"删了就完了"）：
   * `tests/test_08_h1.py@：新用例（退化形状 + 最长持续穿透对被点名）**+ 反证**（把那条盒刚体换成非退化 ⇒ 该断言必须红）；
   * `tests/test_05_physics.py@：新用例（这份样机上真的夹取了、逐根点名、合法高档不误报）**+ 反证**（把阻尼改回 1.0 ⇒ 红）。

### C. 把票 51 那 8 个模块改向库内字节

`tests/test_17_undo.py` / `test_18_keyframing_loop.py` / `test_20_project_file.py` / `test_32_motion_edit.py` / `test_33_write_back.py` / `test_35_inserted_curve_rule.py` / `test_36_session_honesty.py` / `test_37_refuse_ik_solved_keys.py`：
* 源动作/模型改指向新样机（**其中要驱动完整人物模型的那些**保持 `require_miku()` + 新动作；要"内容"的那些改成**自造样机 + 样机动作**）；
* 计数钉子、sha256 钉子、期望文本按新资产**实测**重标定 ⇒ **逐条 旧→新 + 为什么**（附实测值）；
* ★ 不许为绿放宽任何阈值 ★。

### D. 生成物与清单

* `src/fixtures/fixture_specs.cpp@（+ 需要时 `fixture_specs.h@ 的字段、@fixtures_operator.cpp@ 的写出路径）改 spec ⇒ 用 @mmdm generate_fixtures@ **重新生成** `assets/fixtures/**`（**不许手改生成物**）；
* `assets/fixtures/README.md@ / `manifest.json@ 随生成器一起更新（它们由 notes 生成）；
* 生成器的独立字节校验器与 `tests/test_02_fixtures.py` 的"落库字节 == 现生成字节"判据必须全绿。

## 判据

* ★ **主判据** ★：**第三方副本缺席**的前提下，票 51 那 8 个模块**全绿、`[SKIP-CENSUS]` 0 条**。
  ★ 缺席模拟**在副本上做** ★：把整份检出 + 现场拷到**仓库外**，或用临时现场 + `$MMDM_GROUND_DIR`。
  ★ **绝对不许再改共享的 `<主检出>/.dsh/ground/`** ★（票 51 的教训，纪律已进 `41df346`）。
* **样机自己的判据**：新用例钉住它的结构事实（骨数 / 帧域 / 非规范块数 / 交错记录顺序 / 夹取样机确实夹取）；
  ★ 反证 = 破坏样机或改一个数 ⇒ 必须红 ★。
* **夹取/退化形状**：指名哪条用例真的会夹取 + 它的反证（不夹取 ⇒ 红）。
* ★ 本支碰 @src/** ⇒ 在本树**真构建**（@tools\build.bat@ + 显式 `MMDM_QT_ROOT`），**不许** `--allow-stale-binary` ★。
* 全量由 tech lead 跑；**不要 merge/push**。

## 边界

拥有：`src/fixtures/**`（spec/生成器）、`assets/fixtures/**`（**由生成器写**）、`tests/**`、票面。
★ 第 2 类摘要（`docs/**` / `.scratch/**` / `tools/**` / `src/**` 的**文本** / `assets/fixtures/{README,manifest}` 的 notes）**归票 56**，与本票**串行**（两者都要动 `src/fixtures/fixture_specs.cpp`）。
不许碰：`docs/adr/**` 的结论、`AGENTS.md`、`tests/run_all.py` 与 `tests/ground_truth.py` 的既有红/skip 判定、别人的票面。

## 与票 51 的关系

票 51 已在票面 Comments 登记了"哪一条覆盖**没有了**"；本票的目标是把其中**能用自造样机恢复的那几条**变成"**覆盖已恢复**"，并在票 51 的登记表上回填指针。
