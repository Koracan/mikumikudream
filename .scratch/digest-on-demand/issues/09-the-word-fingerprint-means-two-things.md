# 09: `fingerprint` 这一个词今天指两件事（身份 / 内容摘要）

**Status:** open（欠账，未开工）

**登记来源：** 票 04 的回报（它按票面只改了 `timeline_panel.h` 那个名不副实的 `edit_sha256`，其余同族名字没动）。

**问题：** `viewport` 那一族里 `fingerprint` 同时指两件事：
* **内容是摘要的**：`viewport_scene_fingerprint(scene)`（`src/gui/viewport_scene.cpp`）—— 它产出的值就是 dump 的 `batch_sha256` 与 `appearance` 的 `upload_batch_sha256`，而且它的名字被 `src/operators/content_digest.cpp` 的英文摘要文本逐字引用；
* **内容是身份的**：`ViewportScene::fingerprint`（`viewport_scene.h`）、`Viewport::Report::fingerprint` / `UploadRecord::fingerprint`（`viewport.h`）、`outcome.upload_fingerprint`（探针 `[STEP]`/`[VIEWPORT]` 行的 `upload=` 与 `upload_fingerprint=` 两格）、`GizmoSession` 的 `evidence.fingerprint`。

判据与线上键把后者冻结成"身份"在读了（`tests/test_14` / `test_62` / `test_92` 按 JSON 键 `fingerprint` 读，widgets 那一格的说明写着 `(the batch's IDENTITY)`）；`control_port_prose.md` 里还有一句 "the fingerprint of the batch the viewport would upload" 指身份，被 `test_108` / `test_118` 的 claim 表盯着。

**为什么单独立票：** 改名要同时动**线上 JSON 键**、探针行、那几条判据、以及算子声明里那句英文；一格一义（ADR-0032 那条口径）在这里还差一步。

**Blocked by:** None ｜ **Status:** open（本次 feature 不做，留给它自己的一票）

- [ ] 名字收拢：内容摘要一族的名字说得出"内容"，身份一族的名字说得出"身份"；线上键一改，判据与作文档一起跟。
- [ ] 反证：只改名字不改调用点（或只改一半）⇒ 那条按键取值的判据必须红并点名。
