# 02: 唯一一份 raw 的 sha256 实现

**What to build:** 把仓库里三十余处各自命名的文件摘要实现收成一个模块，只算字节、**不提供归一化入口**；并加一条守卫防止再长出新的实现。

**Blocked by:** 01（`tools/saba_harness/` 的 `text eol=crlf` 落地后才能把 `normalized_sha256` 退成 raw）

**Status:** ready-for-agent

- [ ] 新模块 `tools/hashing.py`（名字可改，但必须是唯一一份）：`sha256_file(path)` 与 `sha256_bytes(data)`。docstring 写清三件事：① 它只算**字节**；② 为什么**不提供**归一化（见 spec 的 `## 机制` 与 ADR-0016）；③ "判内容"的检查该写清自己判的是内容，而不是偷偷把字节归一化
- [ ] 收编 `tools/` 与 `scripts/` 的具名实现（逐条核过位置）：`check_determinism.py:34 sha256_of`、`fk_ik_edit_pipeline.py:69 sha256_file`、`vendor_refs.py:277 sha256_file`、`verify_bullet_vendor.py:46 sha256_of`、`verify_manifest_e2e.py:33 sha256_of`、`verify_nanoem_vendor.py:43 sha256_of(data)`、`verify_qt.py:170 sha256_file`、`verify_saba_harness.py:61 sha256_file`、`portable_common.py:147 sha256_file`、`python_embed.py:200 sha256_file`、`verify_alembic_vendor.py:91`（内联）、`scripts/h2_compare.py:86 sha256_file`、`scripts/mmd_oracle_collect.py:282 _sha256_file`
- [ ] 收编 `tests/` 的二十余处：`oracle_common.py:145`、`test_04c_camera.py:114`、`test_06_bake.py:224`、`test_07_abc.py:52`、`test_07_export_abc.py:64`、`test_08_manifest.py:46`、`test_08b_fk_to_ik_snapshot.py:98`、`test_10_whole_motion_fold.py:84`、`test_11_cli_closure.py:106`、`test_13_oracle_samples.py:71`、`test_17_undo.py:160`、`test_18_keyframing_loop.py:146`、`test_19_vertex_oracle_samples.py:61`、`test_20_project_file.py:74`、`test_23_vmd_key_order.py:126`、`test_24_camera_interp_byte_order.py:123`、`test_25_interleaved_tracks.py:86`、`test_27_collect_semantics.py:245`、`test_28_clean_ik_truth_ingest.py:86 sha256_of_bytes`、`test_28_gui_screenshot.py:273`、`test_33_write_back.py:107`、`test_37_refuse_ik_solved_keys.py:91`、`test_39_append_fixture_shape.py:86 sha256_of(data)`、`test_58_real_mmd_attribution.py` 的那份
- [ ] **不收编**（它们是别的东西，写进豁免表并注明理由）：`tests/test_14_viewport.py:175 vertex_sha256`（内存顶点缓冲）、`tests/test_15_timeline.py` / `test_16_selection.py` / `test_34_session_camera.py:244` / `test_40_ik_grab_gui.py` 的"我们印出来的数"摘要、`tests/test_08_manifest.py:191-212`（C++ 实现的算法正确性）
- [ ] `tools/verify_saba_harness.py:141 normalized_sha256` **退休**：`recipe_drift` 与 `tree_hashes` 改比 raw。**先跑一次证明今天 raw 就 8/8 相等**（证据在 spec 的 Further Notes），再改；改完 `verify_saba_harness.py` 必须仍绿
- [ ] 反分散守卫：扫 `tools/ tests/ scripts/` 里裸的 `hashlib.sha256(`，只允许出现在新模块与豁免表里；**豁免表条目必须仍指向真实存在的实现，陈旧条目判红**（形状照 `tools/check_purged_summaries.py`）
- [ ] 反证 A：往 `tools/` 里加一处裸 `hashlib.sha256(` ⇒ 守卫必须红并点名文件和行
- [ ] 反证 B：删掉豁免表里一条所指向的实现 ⇒ 陈旧检查必须红
- [ ] 反证 C：在 `tools/saba_harness/` 任一配方里改一个**内容**字节 ⇒ `verify_saba_harness.py` 的 raw 比较必须红（证明退休归一化没把判据变空）。★ 记得改回去，并且 `CopyFile` 会保留 mtime（见 `docs/agents/test-disciplines.md` 的工具坑）
- [ ] 不要提交

## Comments

**边界**：本票只做"一份实现 + 一条守卫"。`scripts/mmd_oracle_collect.py` 的"自己算自己"是**内容/身份**主张（"入库的真值是哪份采集器产生的"），但它今天按**字节**判且跨平台成立（票 01 的 `text eol=crlf`）——所以它照样走 raw，不需要归一化。

## 实现轮回报（2026-09-30）

**落地**：「tools/hashing.py」（唯一一份实现；只算字节，**不提供归一化入口**）；收编 47 个文件里的具名/内联实现
（tools/ 11 + scripts/ 1 + tests/ 34，含 tests/oracle_common.py 那条共用入口）；
「tools/verify_saba_harness.py」的 normalized_sha256 **退休**（recipe_drift / tree_hashes 改比 raw）；
反分散守卫「tools/check_sha256_implementations.py」+ 守卫轮「tests/test_60_sha256_single_implementation.py」（5 条）。

**改前 → 改后（原始输出）**

改前：tools/ + scripts/ + tests/ 里裸的 hashlib.sha256( 共 **84 处 / 55 个文件**（三十余种名字）。
改后（守卫 --table）：命中 **9 个文件**，全部在"必留（tools/hashing.py + 判据本体）"或豁免表（7 条，每条带 reason
与"允许几处"）里；「[OK] sha256 只有一份实现：tools/hashing.py」。

**退休归一化之后**：「tools/verify_saba_harness.py」绿（8 份配方 raw 8/8 相等；部署副本 == 仓库配方）。

**反证（三条，逐条红→绿）**

A 往 tools/ 里**新写**一处裸实现 ⇒ 「[A] 未登记的裸实现：tools/t02_counterexample_new_impl.py:5: …」（点名文件与行）；
   删掉 ⇒ 绿。（★ 用"新写的、还没进 git"的文件撞 ★：扫描面是**盘**不是索引，否则这条反证会假绿。）

B 把一条豁免所指向的实现抽掉（tools/fetch_qt.bat 里那一处）⇒ 「[B] 豁免登记与实际不符：… 登记 count=1，实测 0 处」；
   还原（逐字节核对）⇒ 绿。

C 配方那条 raw 比较：改一个**内容**字节 ⇒ 红；只把行尾改成 **LF** ⇒ 也红，而同一对文件**归一化后相同 = True**
   （旧代码比的就是后者，当时是绿的）—— 这就是退休归一化换来的那点增量。

**豁免表里要紧的一条**：「scripts/mmd_oracle_collect.py」的字节就是入库 provenance 的 collector_sha256，
收编要重钉历史 —— 与票 05「不许改历史」冲突，留给"重新采集并重钉"那一票（登记成带 reason 的豁免）；
「tests/test_08_manifest.py」/「test_14_viewport.py」/「test_15_timeline.py」/「test_16_selection.py」/
「test_34_session_camera.py」算的是内存里的数或当场构造的 payload；「tools/fetch_qt.bat」跑在下载期那台解释器上。

**一条落地教训**：唯一实现在 tools/，所以"被拷到别处跑"的脚本与"被产品的内嵌解释器跑"的脚本都必须能
import hashing（前者要把 hashing.py 一起拷，后者要脚本把**自己所在目录**放进 sys.path ——
tests/test_11_cli_closure.py 走的就是内嵌那条路）。这一条改完，test_02_vendor_verify / test_11_cli_closure /
test_50_lamb_witness 全绿（先前 11 条红全部是 ModuleNotFoundError: No module named 'hashing'）。

**★ 追记（同日，tech lead 裁决）★**：上面「豁免表里要紧的一条」里的采集器**作废 —— 它收编了**：

* 依据是**采集器历史上就有多个版本**：不同 provenance 里的 `collector_sha256` 本来就不同（早期几份还是 `null`）
  ⇒ 那条记录记的一直是「**当时在跑的那份副本**」，不是「本仓这份」，所以「收编就要重钉历史」这个前提不成立；
* 它现在按候选顺序找 `tools/hashing.py`（与配置同目录 -> `<base_path>/mmdbridge_scripts/` -> `__file__`），
  一处都找不到就**报错、打印找过的所有候选、一个字节都不写**；`_sha256_file()` 只留「读不了 ⇒ None」的包装；
* 安装因此变成**两份一起**复制到 `<MMD>/mmdbridge_scripts/`（`docs/mmd-oracle-refresh.md` §1 与失败对照表都写了），
  假 MMD 现场（`tests/fake_mmdbridge_for_tests/fake_mmd_scene.py`）照同一套装；
* **provenance 的记录不同步改**：`tests/test_58_real_mmd_attribution.py` 改成钉「记录没被同步」（`assertNotEqual`），
  唯一实现那条守卫撤掉它的豁免（命中 9 ⇒ **8** 个文件）；
* 新增一条**会失败的路径**的用例：`tests/test_27_collect_semantics.py` 的
  `test_a_missing_hashing_py_is_an_error_and_writes_nothing`（现场拿走 `hashing.py` ⇒ rc≠0、连输出目录都没建；
  两份装回去 ⇒ 绿）；
* 一个落地细节：导入必须是**延迟**的 —— 采集器有一批**早退**路径（`ExportFPS` 不对、缺配置、输入读不到）
  要按**它们自己的话**报错并给出各自的退出码，模块级导入会把它们全部改写成「找不到 hashing.py」
  （`tests/test_09_oracle.py::test_wrong_export_fps_refuses_to_write` 当场就抓到了这一点）。

**补记（退役，后一轮）**：`tools/check_purged_summaries.py` 已**退役并删除**（它是那份第三方见证的一次性清理判据）。
本票面把它当**形状先例 / 判据面**引用的地方，请看 `.scratch/verify-suite/issues/01-retire-the-purge-judge.md`
（那里有退役前的最后一次输出与名字清点）；本票自己的结论不受影响。
