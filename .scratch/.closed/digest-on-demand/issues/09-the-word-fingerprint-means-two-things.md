# 09: `fingerprint` 这一个词今天指两件事（身份 / 内容摘要）

**Status:** landed

**登记来源：** 票 04 的回报（它按票面只改了 `timeline_panel.h` 那个名不副实的 `edit_sha256`，其余同族名字没动）。

**问题：** `viewport` 那一族里 `fingerprint` 同时指两件事：
* **内容是摘要的**：`viewport_scene_fingerprint(scene)`（`src/gui/viewport_scene.cpp`）—— 它产出的值就是 dump 的 `batch_sha256` 与 `appearance` 的 `upload_batch_sha256`，而且它的名字被 `src/operators/content_digest.cpp` 的英文摘要文本逐字引用；
* **内容是身份的**：`ViewportScene::fingerprint`（`viewport_scene.h`）、`Viewport::Report::fingerprint` / `UploadRecord::fingerprint`（`viewport.h`）、`outcome.upload_fingerprint`（探针 `[STEP]`/`[VIEWPORT]` 行的 `upload=` 与 `upload_fingerprint=` 两格）、`GizmoSession` 的 `evidence.fingerprint`。

判据与线上键把后者冻结成"身份"在读了（`tests/test_14` / `test_62` / `test_92` 按 JSON 键 `fingerprint` 读，widgets 那一格的说明写着 `(the batch's IDENTITY)`）；`control_port_prose.md` 里还有一句 "the fingerprint of the batch the viewport would upload" 指身份，被 `test_108` / `test_118` 的 claim 表盯着。

**为什么单独立票：** 改名要同时动**线上 JSON 键**、探针行、那几条判据、以及算子声明里那句英文；一格一义（ADR-0032 那条口径）在这里还差一步。

**Blocked by:** None ｜ **Status:** open（本次 feature 不做，留给它自己的一票）

- [x] 名字收拢：内容摘要一族的名字说得出"内容"，身份一族的名字说得出"身份"；线上键一改，判据与作文档一起跟。
- [x] 反证：只改名字不改调用点（或只改一半）⇒ 那条按键取值的判据必须红并点名。

## Comments

- 落地：分支 `feat/dod-09-fingerprint-becomes-identity-or-digest`（`dd4db8a`，rebase 到 `fc07ebe` 后 fast-forward 进 main）。86 文件、+499/−498。
- **归零**：`grep -rniI 'fingerprint|指纹' src tools tests docs CONTEXT.md i18n benchmarks` = **0 处**（没有需要登记的例外）。按值分类的逐处点名表在它的回报里（内容摘要 → `digest`，身份 → `identity`）。
- 反证 ①：只把**读的那一半**留在旧键名 ⇒ 三条判据当场 `KeyError: 'fingerprint'` 点名（臂已撤）。
- 反证 ②：改名之后三枚摘要**逐位不变**（`edit_data 922f2b9c…e418`、帧 5 `84586212…5c43`、`viewport_batch 30f4e0d2…4d54`）。
- 复核（tech lead）：合并后在 main 上再跑一次 —— 全量档 `2766/0`（`build/test-results/20261012T060214Z-full-j8.txt`）、零命中、值逐位不变（`.dsh/tmp/verify-01/final-main-09.json`）。
