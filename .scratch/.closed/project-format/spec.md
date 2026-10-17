# 工程文件格式（方案 v1）

## 约束

- 文本 JSON：人类可读、可 diff、可被脚本读写。
- **引用式**：PMX、动作、音频、控制骨架都是外部文件，工程只存相对路径。
- **不存求值结果**：物理状态与蒙皮结果只活在缓存里；烘焙产物是可丢弃的 sidecar。
- 未知字段**原样保留**（前向兼容），与我们对 PMX/VMD 的态度一致。
- **永不写 `.pmm`**（ADR-0006）。

## 文件布局

```
<project>.mmdm.json      工程：场景、对象、相机、音频、物理设置
<motion>.motion.json     动作：完整精度关键帧，可被多个工程复用、可单独交付
<rig>.rig.json           控制骨架：控制器 + 约束图
<bake>/                  烘焙缓存（可丢弃）：产物 + manifest
```

## 坐标系与单位

内部一律使用 **MMD 的坐标系与单位**（左手系、Y-up、1 单位 ≈ 8cm），只在导入/导出的边界做转换。这是一条独立决策，见 **ADR-0008**。

## 工程 schema

```json
{
  "format": "mmdm-project",
  "version": 1,
  "scene": {
    "timeline_fps": 30,
    "frame_range": [0, 518],
    "physics": { "enabled": true, "gravity": [0.0, -9.8, 0.0], "profile": "stable" },
    "audio": { "path": "audio/那份第三方动作见证.wav", "offset_frames": 0, "gain": 1.0 },
    "camera": { "motion": "camera.motion.json" },
    "active_object": "obj-1"
  },
  "objects": [],
  "unknown": {}
}
```

`objects[]` 有序。`type` 目前只有 `model`，为将来的配件预留（CONTEXT.md 的「场景对象」）：

```json
{
  "id": "obj-1",
  "type": "model",
  "name": "WitnessModel",
  "source": { "path": "../那份第三方模型见证/那份第三方模型见证", "（摘要值按政策移除）": "..." },
  "transform": { "position": [0, 0, 0], "rotation": [0, 0, 0], "scale": 1.0 },
  "visible": true,
  "physics_enabled": true,
  "motion": { "path": "motions/那份第三方模型见证.motion.json", "start_frame": 0 },
  "control_rig": { "path": "rigs/那份第三方模型见证.rig.json" }
}
```

## 动作 schema

```json
{
  "format": "mmdm-motion",
  "version": 1,
  "bones": [
    { "name": "センター",
      "keys": [
        { "frame": 0,
          "translation": [0.0, 0.0, 0.0],
          "rotation": [0.0, 0.0, 0.0, 1.0],
          "interpolation": [[20,20,107,107],[20,20,107,107],[20,20,107,107],[20,20,107,107]] }
      ] }
  ],
  "morphs": [ { "name": "まばたき", "keys": [ { "frame": 12, "weight": 1.0 } ] } ]
}
```

时间永远是**整数帧号**，不用秒（见 CONTEXT.md 的「时间轴」）。插值的表示见下节。

## 控制骨架 schema

```json
{
  "format": "mmdm-rig",
  "version": 1,
  "controls": [ { "id": "ctl-ik-leg-l", "kind": "ik_target", "bone": "左足首", "position": [0,0,0] } ],
  "constraints": [ { "kind": "ik", "target": "ctl-ik-leg-l", "chain": ["左足", "左ひざ"],
                     "iterations": 40, "angle_limit": 2.000001, "pole": "ctl-pole-knee-l" } ]
}
```

`kind` 的取值一一对应 MMD 自己的求值语义：`ik`、`append`（付与親）、`rotate_append`（付与）、`limit`（轴固定）、`local_axis`（ローカル軸）。

## 烘焙缓存

`bake/<manifest-hash>/`，内含 `manifest.json`（输入资产的哈希、物理 profile 名与版本、子步数 N、Bullet 版本、产物路径）与实际产物。缓存不进 diff、可随时删除、删掉只损失时间。

## 版本与迁移

`version` 单调递增，配套一张 v(n) → v(n+1) 的迁移表。读到比本程序更新的版本时**拒绝并提示**，不猜测。

## 已定的三个格式决定

1. **插值用 VMD 原生的 8 位整数**（4×[x1,y1,x2,y2]，取值 0–127），不用浮点拟合。这样 VMD → 工程 → VMD 精确往返，也不会对外承诺一个下游根本消费不了的精度。**代价（已接受）**：曲线编辑器只能在这条 8 位格子上工作。
2. **相机保留 MMD 语义**（距离 / 眼位置 / 旋转 / FOV / 透视开关），因为相机要走 VMD 进出。**代价（已接受）**：我们的相机 UI 迁就 MMD 的「轨道相机」模型，而不是自由的变换矩阵。
3. **编辑器 UI 状态不进工程文件**（面板布局、展开状态放用户配置）。
