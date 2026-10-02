# T06 [B] 越权子步数：统一拒绝

**类：** B（会改字节）　**状态：** 押后（等 T01–T03 全绿后开工）
**B 类三件套（每条都要交）：** ① 按 `../bytewall/` 的规矩重新 `--record` 一次基线；② 重锚受影响的仓库内 recorded bytes（逐条写理由）；③ 回答"是否改变已有产物语义"——若是，配一条 ADR 修订。

**档位：** 建议做，B 类第三条　**依赖：** T04（同一条判据的姊妹）　**裁决：** **已定 (a) 统一拒绝**

## 症状与证据
- `bake` 接受 `--substeps 1..1024` 并只发一条 WARN（`src/bake/bake_operator.cpp:540-551`）；probe/eval_probe/export_abc/GUI 一律**拒绝**不在 profile 允许集合里的 N（`src/physics/physics_probe_operator.cpp:471-476`、`src/eval/dump_bones_operator.cpp:211-216`、`src/export/export_abc_operator.cpp:319-324`、`src/gui/timeline.cpp:943-949`）。
- 同一个非法组合在不同入口一个是 rc=2、一个是 rc=0+WARN——每算子的 flag 表是手写的（`src/core/flag_scope.cpp:161-203`、`:205-225`）。

## 它挡住未来哪种改动
"入口之间可以互相替代"这个假设。

## 不变量与主人
- **不变量**：同一组非法参数在所有入口给出同一个结论。
- **产生者**：`flag_scope` 的表 + 各算子的校验。
- **判据**：一条**矩阵判据**（参数组合 × 入口 → 期望结论）。
- **说法**：ADR-0007（算子即 API）的补记。

## 裁决理由
manifest 记了覆写不等于允许造一个"与任何记录过的东西都不可比"的产品（`profiles/stable.json` 自己这么写），而拒绝是唯一能让人当场知道的形状。

## 验收与三件套
- 不改产物字节（只是拒绝）⇒ 字节墙**不需要**重新生成，但 `--check` 必须全绿（证明没有误伤）。
- **受影响的仓库内 recorded bytes**：无产物字节；重锚"某入口接受/拒绝"的断言（`tests/test_29_silent_flags.py`、`tests/test_06_bake.py` 附近）。
- **是否改变已有产物语义**：否（只改 CLI 契约），但要 ADR 修订记这次统一。
