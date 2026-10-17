# 重建由世界输入决定（T12）：读数与配方

出处：T12 执行者的回报 + 判官的独立复验。票面 `.scratch/physics-structure/issues/12-A-rebuild-by-world-inputs.md`。

## 缝

`physics_probe --inject_input_change <none|gravity|substeps|profile-identity> [--inject_input_frame N]`：
在第 N 个可见帧先走一次正常的 `begin_frame()`，**不改帧号**换一处世界输入，再对**同一个帧号**调一次。
缝自己打一条 WARN（"deliberate injection … NOT on any production path"）与一条 INFO
（`mode=… frame=… world_digest_before=0x… world_digest_after=0x… world_rewound=…`）。
与 `--inject_substep` **拒绝叠加**（两条缝都改"这一次运行意味着什么"，叠起来红臂无法归因）。

## 手工读数（chain-clean / 5 帧 / N=2 / 注入帧 2）

| 模式 | 水印前 | 水印后 | world_rewound | stepper_steps | 轨迹 |
|---|---|---|---|---|---|
| `none` | `0x9c148420f365a0da` | 同前 | 0 | 230 = 220 + 5×2 | 与"完全不给缝"的对照组 **逐字节相同** |
| `gravity` | `0x9c148420f365a0da` | `0x2b1d01a5979acf02` | 1 | 226 = 220 + (5-2)×2 | 帧 [0,1] 与对照组逐位相同、[2,3,4] 不同 |
| `substeps` | 同上 | `0x550941c2397e97c1` | 1 | 同上 | 帧 [2,3,4] 不同 |
| `profile-identity` | 同上 | `0x539246a95e7be1da` | 1 | 同上 | **相同**（身份本身不进数值：判据只要求"必须重建 + 水印变了"，理由写在用例里） |

## 红臂（先红 → 还原 → 转绿）

1. 执行者：把 `begin_frame` 的三条谓词改回"只看帧号" ⇒ `test_77` 31 通过 / **3 失败**，
   关键读数是 `assertEqual(seam["rewound"], "0")` 得到 `'1' != '0'`，那一跑的
   `before == after`（水印没变）却 `rewound=1` —— 一眼看得出"把同一帧再来一次当成了回溯"。
2. 判官（独立做的一次）：把 `rewound_inputs` 那一行改成 `false` ⇒ `test_77` 32 通过 / **2 失败**
   （`test_a_changed_world_input_rebuilds_the_world_while_the_frame_number_stands_still`、
   `test_every_seam_mode_that_changes_an_input_rebuilds_the_world`），还原后 34/34。

## 合并时判官做的语义裁决

T12 的基点是 `b9f12c8`（没吃到后并的 T07），两边都改了 `src/physics/physics_inputs.h`。解法：
保留 T07 的有效重力字段与 `resolve_physics_inputs()` 的重力覆写形参，水印**在重力定下来之后**算，
并把水印里混的那一格从 `profile.gravity` 改成 **`inputs.gravity`** —— T07 之后重力可能来自工程文件
里那一格，拿 `profile.gravity` 会让"用户改了工程重力"看不见（那正是本票要修的那一类漏重建）。
今天两条路等价（会话把有效重力放进交给步进器的那一份 profile），但耦合的方向必须是
"水印覆盖世界真的用的那一格"。

## 墙与判据

- A 类成立：改前 / 每一步 / 红臂还原后 / 最终树 都是 `17 条产物 0 条不同`。
- `tests/test_77_physics_invariants.py`：`TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest`（6 条行为）
  与 `TheRebuildRuleIsWrittenOnTheWorldInputsTest`（2 条形状，把"只看帧号"写回真实文件文本必须点名）。
