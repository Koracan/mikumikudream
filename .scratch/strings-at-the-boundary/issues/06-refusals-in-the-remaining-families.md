# 06: 算子其余族的拒绝与取值清单文本

**What to build:** 剩下的算子族（导入导出、选路、拾取、手势、帧与游标、历史、算子口自己的类型说明）按同一形状迁移。迁移里遇到"某句拒绝其实在描述一个闭集的取值范围"的地方，把取值清单改成由闭集的名字表生成，句子本身仍经构建器写。

**Blocked by:** 03

**Status:** resolved

- [x] 算子层不再有加号拼拒绝文本
- [x] 描述闭集取值范围的句子与声明里的取值清单说同一件事，且清单只有一处来源
- [x] 拒绝条件与退出码不变；答复形状自检干净

## Comments

- c7e0792a took rig, writing, loader and camera. The name-list join lives once in src/operators/text_lists.h, the switch value list is one constant there, format::Encoding got its kCount and names table, and the two string bridges bone_name_list and morph_name_list are gone. The 25 declaration value cells of the built binary are byte-identical to the pre-change binary; one help sentence changed because it now reads the name table.
- 9ddc8c99 took the remaining families. The operator door's own type descriptions were outside that boundary and went to ticket 14, which landed them.
- e23acd74 took the picking and gesture half: every refusal and diagnostic of picture.cpp, gesture_writes.cpp and gizmo_gesture.cpp is one builder expression now. Forty probe calls over pick, render_frame, edit_pose, edit_camera and edit_morph answered byte for byte the same under the old and the new binary, and --api-json is identical whole.
- One box is left open on purpose and handed to the sweep before the lint rule: src/operators/scene_family.cpp still assembles refusal text with plus. So do a few sites in src/session/, which the spec counts as readings assembly.
- The device cell's closed set has no compile-time name table behind it: the renderers are a runtime table filled in when the program is linked, and a build that links no graphics layer carries one value less. An enum for it would be a second source of which renderers exist, so it was deliberately not added; an enum would have to be the registry's own key in cpu_render/renderer.h, which is a different change from this one.

- cbcc6540 is the closing sweep. src/operators/ and src/session/ now hold neither a plus sign nor an accumulation whose right side is a literal: 101 sites rewritten, 7 accumulation joins included, and the scanner reads TOTAL 0 for both directories. 81 probe calls over 28 refusals answered byte identical to the pre-change binary, and no float spelling changed (every std::to_string there was a size_t or an int).
