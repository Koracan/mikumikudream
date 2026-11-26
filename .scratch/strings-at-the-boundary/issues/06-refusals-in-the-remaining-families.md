# 06: 算子其余族的拒绝与取值清单文本

**What to build:** 剩下的算子族（导入导出、选路、拾取、手势、帧与游标、历史、算子口自己的类型说明）按同一形状迁移。迁移里遇到"某句拒绝其实在描述一个闭集的取值范围"的地方，把取值清单改成由闭集的名字表生成，句子本身仍经构建器写。

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] 算子层不再有加号拼拒绝文本
- [ ] 描述闭集取值范围的句子与声明里的取值清单说同一件事，且清单只有一处来源
- [ ] 拒绝条件与退出码不变；答复形状自检干净

## Comments

- 9ddc8c99 and 8f852f65 took the families this ticket names. The picking and gesture half landed afterwards on
  strings/readings as e23acd74: every refusal and diagnostic of src/operators/picture.cpp, gesture_writes.cpp and
  gizmo_gesture.cpp is one builder expression now, and the device cell's value list is written by write_joined over the
  renderer table. Forty probe calls over pick, render_frame, edit_pose, edit_camera and edit_morph answered byte for
  byte the same under the old and the new binary, and --api-json is identical whole.
- Still assembling refusal text with plus: src/operators/scene_family.cpp, src/operators/registry.cpp and
  src/operators/values.cpp. The device cell's closed set has no compile-time name table behind it - the renderers are a
  runtime table filled in when the program is linked, and a build that links no graphics layer carries one value less -
  so an enum for it belongs to cpu_render/renderer.h beside the two renderer-name constants, not to the operator layer.
