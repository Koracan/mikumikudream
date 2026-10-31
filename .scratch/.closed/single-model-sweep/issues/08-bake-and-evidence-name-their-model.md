# 08: 烘焙、自证与导出点名它们的模型

**What to build:** 烘焙、自证与导出接受一个模型身份，产物与答案说的都是那一份；镜头轨有自己的出口，产物里不再混进场景的镜头轨。

**Blocked by:** 00, 05, 07

**Status:** resolved

- [x] 烘焙与自证接受一个模型身份，产物与答案说的是那一份
- [x] 两份骨数不同的模型的场景里，点名哪一份就烘哪一份，产物的字节只属于它
- [x] 镜头轨有自己的一道导出门，产物里只有镜头键
- [x] 模型产物的字节里不再混进场景的镜头轨
- [x] src 里"第 0 份"零命中（烘焙 / 自证 / 导出这三处；剩下 51 处在别的射程，逐处点名）
- [x] 反证：把烘焙改回"永远第 0 份"，第一条必红

## 今天的样子

烘焙与自证的说法都是"这个会话的那一份动作"。求值那一侧按第 0 份模型的骨数把每一帧的姿态铺平，产物取自第 0 份；导出把场景的镜头轨焊进第 0 份模型的产物（一份 VMD 里同时有那一份模型的骨与场景的镜头）。VMD 写入器本身是能写镜头键的，所以那不是能力缺失，是归属错位。

## 判不了什么

一次调用烘整个场景出多份产物。镜头轨的编辑。


## Comments

落地：main `901959eb`（分支提交 `d29ecb1a`，22 个文件、+779/−129）。

### 改了什么

- `export_baked_vmd` 与 `evidence` 接受模型身份（`model`，走 `resolve_model_address`；省略 = 当前模型）；产物从那一份自己的动作编码，
  答案点名它编码的是哪一份（下标、身份、骨数、各类键数）；导出交给烘焙算子是**那一份自己的来源文件**，不再是会话的
  `model_path` 那一格（那一格在票 07 里已经不存在了）。
- `write_motion_bytes` / 证据那一侧的编码只编一份模型、镜头轨留空：模型产物里不再有镜头键。镜头键的字节编码收成一处
  （`eval/vmd_draft.h: to_vmd_camera_key`），动作写入器与新的镜头出口共用。
- 新算子 `export_camera(path)`：把场景的镜头轨写成只有镜头键的 VMD（0 骨键 / 0 柔键），不点名任何模型，0 份模型的场景也能用，
  场景里没有轨时按名拒绝且不落文件。
- `evidence` 的答案多了六格（`evidence_model`、`…_model_identity`、`…_bones`、`…_bone_keys`、`…_morph_keys`、`…_camera_keys`）
  —— 属于发布面，票 10 统一重钉。
- 烘焙算子自己那一份单模型场景由算子自己命名（`the_one_model_of_this_bake`），不再读位置 0。

### 原始读数（主控独立复核）

    new_project → import_model(collision-pair 3 骨) → import_model(pendulum 4 骨) → open_camera(camera-only.vmd)
    evidence(#1) -> model 0 identity #1 bones 3 bone_keys … camera_keys 0
    evidence(#2) -> model 1 identity #2 bones 4 camera_keys 0
    evidence(省略) -> 落在 #2（当前模型）
    两份都装上各自的动作之后导出：
      bake #1 -> 4870 bytes sha256 186a6eb6d8edbb62…
      bake #2 -> 9398 bytes sha256 26bce40f68bee1bb…
      export_camera -> 257 bytes sha256 273c33dac8131672… "the keys in it are 3 camera key(s) (frames 0..30) and 0
                      bone keys, 0 morph keys"
    （导出时场景里**正装着** 3 条镜头键，两份模型产物的字节数与实施方"没有镜头轨"那一趟相同 —— 镜头半确实没被焊进去）

实施方另记：两份产物各自的 sha256 = 那一份源 VMD 把镜头段清空之后的字节（期望值从 fixture 字节 + VMD 段布局算出来，不是实现自报）；
反证（两个门都注入 `target = 0`）`cases=11 pass=8 fail=3`，三条正是"答案说它编码的是 model 0 而 #2 站在位置 1"那类，还原后 11/11 绿。

### 判据侧

- `tests/test_63_export_baked_vmd.py` 那条按 test-disciplines **改形不删**：原来判"会话的动作 == 源 VMD 逐字节"（只有在镜头轨
  被焊进模型产物时才成立），现在判"materialised motion == 源 VMD 清空镜头段之后的字节" + "产物里镜头键 0 条"，期望字节来自
  fixture 字节与 VMD 段布局。
- 新增 `tests/test_284_the_product_belongs_to_the_model_it_names.py`（11 条，六个臂）。
- 新判据与 `test_63` 在合并后的 main 上复核：`test_284|test_63|test_248|test_176|test_265|test_283|test_282|test_34|test_103|test_125`
  共 `cases=100 passed=100 => green`。

### 判不了什么

一次调用烘整个场景出多份产物；镜头轨的编辑。
