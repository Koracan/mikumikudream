# 12: 面板字段与编辑阶段的闭集

**What to build:** 属性面板驱动的那些字段名（七个姿态格、形态权重、相机那十个格）与编辑阶段（六个）目前在声明里写一份取值清单、在实现里再写一遍字面去比，还各自有一个字符串清单。六个阶段里 toggle 没有任何发起点（透视那一格走的是 commit），这条算子是 Internal，所以把它删掉不破任何承诺。改成：字段与阶段各有 enum 与名字表，声明里的取值清单由名字表生成，入口解析一次，之后一律按 enum 走；曲线段落的两档阶段同样处理。

**Blocked by:** 01

**Status:** resolved

- [x] 字段名与阶段在声明里只出现一次，且由名字表生成
- [x] 界面层内部不再按字段名或阶段名的字面分支
- [x] 闭集外的字段名与阶段名仍然被拒，措辞点的是那个值
- [x] 闭集加一个值时，声明、名字表与穷尽的渲染处对不上就编译不过

## Comments

- be4b680d the panel field set is the union of two tables that already owned the same facts (kPoseComponentNames in src/eval/pose_components.h and kCameraComponentNames in src/eval/camera_components.h, the second of which already carried camera_perspective), so no third table was made. EditPhase keeps five values: toggle had no sender and is gone, and properties_field is Internal, so nothing was promised. The curve section two-phase set is hold/drop. The 18-name component cell of the declaration is byte-identical to before; the phase cell lost exactly toggle.

- One wording change worth knowing: a call naming an ik cell as the field used to be refused by the field-family check ("is not one of the seven pose cells") and is now refused by the declaration parse ("is not a field of the panel"). Same refusal, same exit code, different sentence, because ik cells are panel cells that properties_field never declared.
