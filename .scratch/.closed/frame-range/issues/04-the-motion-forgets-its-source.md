# 04: 动作不再记来路

**What to build:** 工程文件里不再有这份动作来自哪个 VMD，也不再搬 VMD 头里的目标模型名、偏好帧率与原始名字字节；读数里动作路径那一格消失，有没有动作改成动作非空。导入一份为别的模型录的动作时那条警告仍然报；导出 VMD 的头写 PMX 资产自己的名字（CP932，超长截断），镜头那份产物的头留空。

**Blocked by:** 01

**Status:** resolved

- [x] 存盘的动作段里没有动作来源、目标模型名、偏好帧率、原始名字字节这四格
- [x] 读数里没有动作路径那一格；动作非空时有没有动作报真
- [x] 导入一份为别的模型录的 VMD 仍然报那条警告
- [x] 导出的 VMD 头是这个模型资产的名字，不是文件里带进来的那个名字
- [x] 读一份带动作来源的旧工程成功，存回时那一格不见

## Answer

已实现并合并到 main（`381a295d`，分支 `frame-range/04-the-motion-forgets-its-source`，合并提交 `1f35e3fe`）。

读数（main 1f35e3fe）：fast 99 passed / 0 failed，self-test 385 passed / 0 failed，lint 绿；基线 fast 86（此前 01 合并后）。新判据在 `tests/test_82_the_motion_forgets_its_source.py`（13 例）。

五条判据怎么判（全部只走算子调用口）：

1. 存盘后读工程 JSON：模型段只剩 identity / ik_graph / motion / reference / transform，动作段只剩 bone_tracks / camera_keys / controller_tracks / ik_tracks / morph_tracks
2. `state` 里没有 motion_path；无动作 has_motion=false，`open_motion` 之后 true（同一次读里 max_key_frame=40）
3. 导入头里写 another-model、且带一条本模型没有的骨轨的 VMD，答案的 warnings 里有 vmd.target_model_name_mismatch 与 vmd.bone_tracks_not_in_model；原样导入时 warnings 是空数组
4. `export_baked_vmd` 产物前 50 字节：签名 "Vocaloid Motion Data 0002"，20 字节名字域是资产名（实测 "Tda式ミク・アペンド"）；超长资产名按 CP932 截到 20 字节；`export_camera` 的名字域全零
5. 给存盘文件加回 motion_source 与动作段三格后 `open_project` 成功、动作还在，存回时那些成员一个不见

取舍：警告接在 `open_motion` 答案的 `warnings` 一格（每项 {code,message}，无警告时空数组）；`open_camera` 不带这一格（它读文件时没有模型资产，名字/骨轨对不上的警告在那里全是假）。`Motion`（读文件用的交换结构）仍留 target_model_name，只用于比对与文案；动作值里没有它。
