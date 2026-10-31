# 04: 动作落到当前模型那一份

**What to build:** 装一份动作是把那些键装进当前模型那一份的动作里，不再"按模型路径 + 动作路径把整个会话重开一遍"。换 profile 也不再重开。一份同时带骨键与镜头键的 VMD，这里只取骨键与形态键，丢掉的那半按条数报出来。

**Blocked by:** 00, 03

**Status:** resolved

- [x] 两份模型的场景里装一份动作：模型数仍是 2，当前模型那一份的动作换成导入的，另一份逐字节不变
- [x] 从工程文件打开的会话里装动作不再被拒成"还没有模型"；0 份模型的场景里拒绝说的是"这个场景里没有可挂动作的模型"
- [x] 换 profile 不塌场景：两份模型、两份动作、身份都在（就地换，撤销栈与选择也留着）
- [x] 混合 VMD 丢掉的那半在答案里按条数点名
- [x] 装完之后当前模型仍是同一份实例（按身份认，不按位置认）
- [x] 撤销栈不因为装动作而增长（今天也不增长，本张不改这条）
- [x] 反证：把装载目标换成 `scene_.models[0]`，同模块 3 条必红

## 今天的样子

装动作走的是"模型路径 + 动作路径重开"，会话里有两份模型时这一下塌成一份、工程里编辑过的东西一起没；它开头还要求会话上那格模型路径非空，所以从工程文件打开的会话里导入动作会被按名拒成"还没有模型"。换 profile 走同一条重开。"把一份动作装进一份模型"这条路早就存在，各处算子都这么用——缺的只是把它接到当前模型那一份实例上。

## 判不了什么

镜头那一半是下一张。动作进不进撤销栈不在本张（先得定"装动作算不算一次编辑"）。


## Comments

落地：main `22f33999` 合入之后的 `c1b1b3d4`（分支提交 `22f33999`，起点 `5f43c586`，7 个文件、+224/−78）。

### 改了什么

- `TimelineSession::load_motion_into` 只往指定的那一份装骨/形态键：不再把 VMD 的镜头半抬进场景，不再写
  `camera_source_` / `meta_.camera_track_source` / `meta_.camera_keyframes` / `meta_.motion_path`，并返回
  装进去的条数与丢掉的镜头条数。carrier 的逐字节复现仍用文件自己那半镜头键（判的是"这个文件能不能被原样写回去"）。
- `do_open_motion` 拆成两句具名拒绝（没有会话 / 场景里 0 份模型），答案点名 bone / morph 条数与丢掉的镜头条数。
- `reload_with_profile` 一律走 `session_->switch_profile`：**换 profile 不再重建会话**；`switch_profile` 不再清
  撤销栈、不清手势，游标留在原帧。

### 原始读数（主控独立复核）

    装一份动作（collision-pair.vmd 装到 #1 上）
      [OK] … frame 0..30 (31 frames; the end frame is the LIVE range); bone keys 2 / morph keys 1 landed on that model;
           the 3 camera key(s) in the file were NOT loaded (a camera track belongs to the scene, not to a model,
           and this door does not touch it); the other 0 model instance(s) keep their own motion
      读数：instances=1 #1 undo_depth=0（装动作不是一次编辑）
    换 profile（两份模型的场景：none -> stable）
      答案："… the switch was made IN PLACE: the 2 model instance(s), their motions, their identities, the scene order,
              the undo stack (depth 1, cursor 1) and the selection stayed exactly as they were, and the cursor stayed on frame 0."
      读数 前/后：instances 2/2，model_order ['#1','#2'] 同，model_index 1/1，model_identity #2/#2，
                  undo_depth 1/1，undo_cursor 1/1，profile none->stable，physics False->True
    0 份模型装动作
      [FAIL] opening motion …: this scene has no model to hang a motion on (it holds 0 model instance(s), so there is no
             current model either) - a motion belongs to one model instance, so there is nothing here to install these keys into

实施方另记：两份模型的工程里装动作，另一份的段落 sha256 逐字节不变；混合 VMD 丢掉 3 条镜头键并在答案里点名；
场景自己的镜头轨（setup 里只留 frame 77 一条）前后都是 [77]。反证（把装载目标临时换成 `scene_.models[0]`）
同模块 `cases=6 passed=3 failed=3`，红的是"装到 model 1"那三条。

### 这一刀留下的红（都是真红，各有归属）

改完在 main 上跑快档：`cases=2120 passed=2114 failed=6 => not green`。逐条归属：

- `test_153` 两条（"两帧画出了同一片像素"）与 `test_156` 两条（蓝轴只剩 45/41 像素）、`test_190` 一条
  （相机行不是盘上镜头轨的那几帧）：这五个模块的 setup 一直靠"装一份动作顺手把镜头轨抬进场景"来造差异，
  镜头半不再进场景之后它们没有轨可看。归票 05（镜头轨自己的门）：那些 setup 该走镜头门装轨。
- `test_210` 一条（"undo_cursor 从 '1' 变成 '2'，一次编辑该只涨一条"）：它的绝对撤销读数建立在"换 profile 会把
  撤销栈清空"这个旧前提上。归票 09（门之后的绝对撤销读数）。
- `test_63`（全量档）一条：`write_motion_bytes` 出的是"动作 + 场景镜头轨"，镜头半不再进会话；导出那一侧归票 08。
