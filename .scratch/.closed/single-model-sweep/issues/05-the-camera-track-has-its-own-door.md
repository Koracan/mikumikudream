# 05: 镜头轨有自己的门

**What to build:** 一道只装镜头轨的算子：它把一份 VMD 的镜头键装进场景的镜头轨，丢掉骨键并按条数点名。场景里一份模型都没有时它照样能用——镜头轨不是模型的。

**Blocked by:** 00, 04

**Status:** resolved

- [x] 一道只装镜头轨的算子（`open_camera(path)`），它只碰场景的镜头轨
- [x] 场景里 0 份模型时它能用，装完之后视口与拾取采样的就是这一份轨
- [x] 混合 VMD 的两个门各取一半：两次答案合起来点名了丢掉的骨键与镜头键条数
- [x] 读数的镜头来源那一格说得清这一轨是从哪一份 VMD 来的（`camera(<path>)`）
- [x] 反证：把装动作那道门改回"顺手把镜头轨也抬进场景"，第一条必红

## 今天的样子

装载动作时把 VMD 的镜头键抬进场景，骨键只装进第 0 份模型；镜头来源那一格是一个字符串，说的是"这一轨从哪来"。视口、拾取与打包好的相机都只采场景上那一份轨，模型身上不存它。

## 判不了什么

镜头轨的编辑（今天没有这道门，也没有可拖的镜头控制器）。一份场景允不允许第二份镜头轨：不允，它就是一份场景一份。


## Comments

落地：main `6603a95f`（分支提交 `d4629c8b`，14 个文件、+684/−5）。

### 那道门

`open_camera(path)`：把一份 VMD 的镜头键装进**场景**的镜头轨，骨键与形态键丢掉并按条数点名；不碰任何一份
模型、不写撤销项（装载不是一次编辑）、把 live 末尾推后到这一轨最后一个键（末尾仍是派生量，只推后不提前）。
一次来源：`TimelineSession::load_camera_track`（先在旁边读，坏文件不动场景）、`camera_track_max_frame()`。

### 原始读数（主控独立复核）

    0 份模型的会话：new_project -> {instances 0, has_model False, end_frame 0, undo_depth 0}
    open_camera(camera-only.vmd) -> [OK] 3 camera key(s) landed on the SCENE (frame 0..30; the track is the scene's,
        not a model's, so not one key of the 0 model instance(s) here was touched …)
    之后：{instances 0, has_model False, end_frame 30, start_frame 0, undo_depth 0}

实施方另记（同一份读数，逐条）：两份模型的场景里装轨之后两份模型段落 sha256 逐字节相同、`instances=2`、
`undo_depth` 不变；混合文件走两个门的两句答案各自点名丢掉的另一半（动作门 `the 3 camera key(s) … NOT loaded`，
镜头门 `the 2 bone key(s) and 1 morph key(s) … NOT loaded`，数字来自 `tests/fixture_bytes` 直接读 VMD 字节）；
镜头来源那一格先后说 `camera(camera-only.vmd)` 与 `camera(single-joint-pendulum.vmd)`；窗口那一跑门之后
`assembly = picking = session`、`session_source=camera(…)`。

### 反证

把装动作那道门改回"顺手把镜头轨也抬进场景"：`test_283_the_camera_track_has_its_own_door` 的
`test_the_motion_door_left_the_scene_track_where_it_was` 红（`cases=17 passed=16 failed=1`），还原后 17/17 绿。

### 顺手接回来的五个判据（票 04 弄红的）

`test_153`（两条）、`test_156`（两条）、`test_190`（一条）：它们的 setup 一直靠"装动作顺手抬轨"造差异，
改成走 `open_camera`，判的还是同一条事实（换一帧画面不同 / 轴的像素数 / 相机行的帧）。主控复核
`test_283|test_153|test_156|test_190|test_282|test_60|test_141|test_199|test_84_api_json|test_148`
共 `cases=162 passed=162 => green`。

### 新的判据

`tests/test_283_the_camera_track_has_its_own_door.py`（17 条，六个臂对应上面六组）；`tests/window_ledger.py`
登记了它的一次窗口冷启预算（表的两个方向都校验过）。

### 判不了什么

镜头轨的编辑（今天没有这道门，也没有可拖的镜头控制器）；一份场景允不允许第二份镜头轨（不允，它就是一份场景一份）。
