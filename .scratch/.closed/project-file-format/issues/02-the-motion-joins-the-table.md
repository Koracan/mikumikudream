# 02: 动作进表，一份完整工程往返

**What to build:** 五类轨——骨、变形、IK、控制器、相机——与她们的键进表：帧、平移与旋转、四通道插值曲线、`physics` 标志、`file_record`、以及不是合法 UTF-8 的名字走 `_hex` 旁路的那条映射规则。做完之后，一份真正载入过、带关键帧的工程存成文本、读回，会话读数相同；写死文本工程文件名的那些既有判据在这一张里跟着产品改。

**Blocked by:** 01

**Status:** done

- [x] 一份带骨键、变形键与相机键的真实工程文本存开，会话读数相同（实例数、相机键数、起始帧、最大键帧、每条轨的帧与值）
- [x] 四通道曲线、`physics` 标志、`file_record` 逐键往返
- [x] 不是合法 UTF-8 的名字与路径经 `_hex` 旁路往返，字节不变
- [x] 含 `ik_graph` 的旧成员仍被点名拒绝，拒绝句说明它为什么不存在
- [x] 身份必须是正整数、不超过上限、在数组内唯一；reference 非空；fps 必须等于 30；camera_aspect 大于 0——这些具名拒绝仍生效，且路径点名到成员
- [x] 多模型工程的 transform 成员不再互相串味（一份文档级的桶写进每个模型的缺陷随未知成员机制一起消失）

## Comments

01（f37494fa）落地时，下面这些判据的主语还活着，只是"含键的工程还写不出文件"这一条缺口够不到它们，于是被删或被砍。这一张把动作收进表之后，把它们照原样接回来（观察面回到存盘文件，或改读会话读数都行，但条目本身要回来）：

- tests/test_123_the_pmm_project_becomes_the_scene.py 整个模块：pmm 的模型按文件序落地、相机轨、物理开关、脏会话的工程路径、点名拒绝读不到的引用。
- tests/test_125_the_pmm_motion_lands_with_its_curves.py 整个模块：骨键的值与曲线、IK 开关、名字装不下的骨、morph 权重。
- tests/test_126_the_pmm_placement_is_the_centre_bone.py 整个模块：两份模型各自的位、中心骨那块键、实例变换与位不一致的拒绝。
- tests/test_101_the_graph_leaves_the_edit_data.py 的 test_a_cold_start_solves_the_chain_and_the_fold_writes_that_pose：冷启动解链与折出来的键重放。
- tests/test_81_the_max_key_frame_is_the_last_key.py 的 test_a_hundred_thousand_keys_read_like_ten 与 test_a_reading_that_grows_with_the_key_count_is_red。
- tests/test_94_the_switch_drives_a_chain.py 的 test_only_the_switch_moved_not_one_bone_key。
- tests/test_49_a_saved_project_opens_on_its_own_identity.py 里靠动作形状分段的那几臂（motion 存开、改写一个键的探针）。
- tests/test_85 / test_95 / test_96 里从存盘文件读骨轨、IK 轨、控制器轨的那几处断言。

已经作废的不必接回：test_82 整个模块（动作来源已退役）、时间轴 end / end_live 的两臂、未知成员桶与 note 成员的两臂、以及任何以"旧根形状还要能读"为主语的条目。

## Report

- 落地：五类轨与她们的键进表（帧、平移与旋转、四通道曲线、`physics`、`file_record`、`_hex` 映射走文本编码的 `text` 接缝）；`Motion::max_frame` 与 `target_model_name` 不进表（读完由键算出 / 已退役）；票 01 留的临时 `refuse_keys` 删除。
- 读数（我自己复核过）：一模型 + 运动 + 相机轨、起点 10，存文本再读回 `digest(edit_data)` 逐字相同（`e670fa67…`），`max_key_frame` 40、`camera_keys` 3，同会话再存一次字节逐字节相同（3756 B）；键的四个通道曲线、`physics`、`file_record` 逐键往返；`80 81 "tail"` 的轨名经 `name_hex` 往返字节不变；多模型工程的 transform 各自独立。
- 接回：Comments 一节列的判据全部回来并绿（三份 pmm 模块、冷启动解链、十万键两臂、开关臂、`test_49/85/95/96` 的骨轨断言）。相对改动前净减 18 条（428 → 410），全是主语已退役的那几类。
- 提交 `50ba0b60`。