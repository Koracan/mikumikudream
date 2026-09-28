# 25: 采集语义落地 —— 把本轮实测出来的四条 + 一条纪律写进采集器 / 清单 / 文档

**Status:** resolved（本轮落地；证据、取舍、未证项都在下面）

## 这一票要解决什么

本轮排查（plan §15.2 第 3 条、§21.4、§21.5；recon2 对账）暴露出**四条语义/纪律**，它们当时只存在于
当场的分析过程与 `notes` 散文里 ⇒ **下一轮采集会重复同样的歧义**。这一票把它们落到工具与清单本身。

| # | 事实（已实测，不重新论证） | 落到哪里 |
|---|---|---|
| 1 | **顶点流比骨骼流晚 1 帧**：三份带顶点的真值都满足 `V(f) = skin(A(f-1))`（残差 8.14e-08 / 7.19e-08 / 1.35e-07），按同帧读差 2.6e-02…4.95e-01 | `provenance.vertex_stream.lags_bone_stream_by_frames = 1`（机器可读） |
| 2 | **起始帧可能是坏样本**：`ik-vertex-window` 首帧 f=15 不匹配任何姿态（最好 0.468，疑似导出前缓冲区残留）⇒ 顶点窗口的第一个采样丢弃 | `provenance.vertex_stream.first_sample_is_garbage = true` + `first_sample_frame`；清单写明「属正常」 |
| 3 | **帧 0 是历史量**：`pendulum-free` 帧 0 已带 −1721 单位/s（隐含 a ≈ −80.2）；`single-body-drop` 帧 0 已落地静置 | 清单写死「reset 物理 → 播到第 0 帧 → 再导」+ 具体按键路径（清单 §7.4 / refresh §3.3） |
| 4 | **开关值必须机器可读**（分析方要求）：原来只有 `notes` 散文 | 配置新增结构化 `switches{physics_enabled, morph_weights, ik_tracks}`，采集器**原样**抄进 provenance；没写记 `null` + WARN |
| 5 | **模型动作与相机动作分开**（用户裁决）+ 非空相机段会让 MMD 读不到其后的段 | 清单新增纪律（§7.5）+ 列出 9 份带相机段的样机 VMD 与**受影响的 3 行采集**（#2 #3 #5） |

## 落地了什么

* `scripts/mmd_oracle_collect.py`：provenance 新增 `switches`（**原样复制**配置，绝不推断）、
  `vertex_stream`（只与 `vertices` 块同门槛出现）、`schema` 升到 **`/2`**；向后兼容（老配置照跑，缺字段记 `null`）。
* `tests/test_25_collect_semantics.py`（新，14 个用例）：开关值逐字复制 / 缺字段与写坏 ⇒ `null` 且不崩 /
  `vertex_stream` 两个事实如实出现 / 默认路径一个顶点字段都不多 / 12 份历史记账恰好 `/1` / 读侧两代兼容 + **四组反证**。
* `tests/oracle_common.py`：新增 `provenance_schema` / `provenance_switches` / `provenance_vertex_stream` /
  `check_provenance_schema`，`check_all_provenances()` **同时接受 `/1` 与 `/2`**；`/1` ⇒ `UNKNOWN` 哨兵。
* `assets/oracle/provenance.template.json` 升 `/2`（`switches` 每份必填、`vertex_stream` 采了顶点就必有，
  后果写在 `_template_note` —— JSON 没有注释）。
* `.dsh/ground/collect/README.md`：新增 §7「采集语义须知」（四条 + 纪律 + 9 份配置的 `switches` 表 + 相机段清单），
  §2 三行打上 ⚠相机段，§3 通用步骤插入 reset 物理 / 播到第 0 帧，§6 补 `switches`。
* `.dsh/ground/collect/**/mmd_oracle_collect.config.json`（9 份）：补 `switches`（值 = 本轮实际：物理演算开、
  形态权重 0；`ik_tracks` 按每份实情 on / off / untouched）。
* `docs/mmd-oracle-refresh.md`（对外采集指南）：新增 §3「分析时必须遵守的三条」，配置样例加 `switches`，
  采集步骤加「0 相机键 + reset 物理 → 播到第 0 帧」，产物说明补 `/1` 与 `/2`，故障表补 5 行。
* `assets/oracle/README.md`：使用须知里新增「★★ 分析时必须遵守的三条（票 25）★★」与「provenance 的两代形状」。

## provenance 新增字段（样例）

```json
{
  "schema": "mmdm.oracle.provenance/2",
  "switches": {
    "physics_enabled": true,
    "morph_weights": 0,
    "ik_tracks": "on"
  },
  "vertex_stream": {
    "lags_bone_stream_by_frames": 1,
    "first_sample_is_garbage": true,
    "first_sample_frame": 15,
    "note": "顶点流比骨骼流**晚 1 帧**：三份带顶点的真值满足 V(f) = skin(A(f-1))（残差 8.14e-08 / 7.19e-08 / 1.35e-07）…"
  }
}
```

* `switches`：**每份 `/2` 产物都有**，三个键永远在（配置没声明 ⇒ `null`；配置里多写的键也原样抄）。
* `vertex_stream`：**只在采了顶点时出现**（与 `vertices` 同一道门槛）—— 默认路径的 provenance
  一个顶点相关字段都不多（`tests/test_09_oracle_vertices.py` 的负例钉着这条）。

## 能红用例的三态（`tests/test_25_collect_semantics.py`）

| 状态 | 证据 |
|---|---|
| **改前红**（采集器还没加这两个块时） | `Ran 9 tests` / `FAILED (failures=8)`（`switches` 与 `vertex_stream` 都不存在） |
| **改后绿** | `Ran 14 tests` / `OK` |
| **反证红**（4 组，都在用例内自动做，不改仓库文件） | ① 把 `_switches_from_config` 短路 ⇒ 开关值断言红；② `VERTEX_STREAM_LAG_FRAMES = 0` ⇒ `vertex_stream` 断言红；③ 读侧 `/1` 分支换成 `None` ⇒「必须是 UNKNOWN」红；④ 读侧 `/1` 分支拿掉 ⇒「不报错」红 |

反证的做法：把采集器 / `tests/oracle_common.py` **复制**到 `build/test-tmp/t25/mutations/` 下改一处，再用
**同一个检查器**跑同一条断言。若锚点字符串在源码里消失，用例会**明确报错**（而不是静默变成假绿）。

## 边界冲突与取舍（照最小改动做）

1. **要求里的「`schema` 版本号提升」与「别碰别人的测试」冲突**：
   `tests/test_09_oracle.py:160` 用 `assertEqual(provenance["schema"], "mmdm.oracle.provenance/1")` 钉死了那个字符串。
   我先按最小改动写成「`schema` 停 `/1` + 新增 `schema_revision`」并报给 tech lead；
   **tech lead 裁决：不要两套版本轴，升 `/2`**，并一次性授权改 `tests/test_09_oracle.py:160` 与任何钉这个字符串的断言行。
   ⇒ 已按裁决落地：只留 `schema` 一条轴（`schema_revision` 已删除）：
   * 新写入的产物 = `/2`（断言改成「恰好 `/2`」）；
   * **12 份已入库的历史记账留在 `/1`**，用**名字**钉死（4 骨骼级 + 7 顶点级 + `synthetic/`），
     而不是「目录里所有文件都是 /1」——下一轮采集会往同一目录加 `/2` 的新产物，那不是失败
     （票 13 已经因为「钉错对象」假红过一次）；
   * 读侧同时接受 `/1` 与 `/2`；`/1` ⇒ `UNKNOWN`（**不是** `null`）。
2. **采集器签名/调用点只有一处**：`_provenance()` 只有一个定义、两个调用点（`_begin` / `_finish`），
   所以新字段在 `_provenance()` **内部**算（`_switches_from_config(config)` / `_vertex_stream_info()`），
   签名与调用点**一个都没动**。
3. **`tests/test_08_h2.py:224` 写的那份 provenance 保持 `/1`**：它是**合成对照**的手写文件（不是采集产物），
   而且 report 侧（`src/report/h2.cpp`）只读 `provenance.synthetic`、不按版本分支 ⇒ 改它没有收益，
   留着还顺带让「老形状文件」这条读路径一直被走到。
4. **读侧审计（grep 全仓）**：只有 `tests/oracle_common.py` 判形状；`scripts/h2_compare.py` 只是把
   `provenance.json` **原样内嵌**进 `h2.json`（不解读开关值）；`tools/verify_manifest_e2e.py` **不读** provenance
   （读 manifest / `report.json` / `h2.json`）；`src/report/h2.cpp` 只读 `provenance.synthetic`。
   ⇒ 除 `oracle_common` 之外**没有**按 schema 分支的消费点（`src/**` 不在本票边界内，也确实不用动）。

## 未证项（不许当成已证）

1. **「晚 1 帧」的成因分不出来**：是采集器读的时机（`get_vertex` 取的是本帧 finish 的缓冲）还是 MMD 的渲染
   相位，本数据**不能区分** ⇒ 只记事实（`lags_bone_stream_by_frames = 1`），**不写结论**。
2. **「首帧是缓冲区残留」只是疑似**（依据是 best-match 0.468）—— 没有第二个窗口复验过；
   `first_sample_is_garbage` 因此是**采集侧常量**（对「窗口的第一个采样」成立），不是逐次判定。
3. **「reset 物理」目前只是清单里的人工步骤**：provenance **记不下**「有没有 reset 过」，这是已知缺口
   （要补得让采集器/MMDBridge 报物理状态，超出本票）。
4. **帧 0 的口径仍未裁决**：我们这一侧「帧 0 是否从动画姿态起步」是**未决的语义选择**（plan §15.2 第 3 条）；
   本票只保证「采集侧不再把帧 0 当干净初值」，**没有**替任何一侧定口径。
5. `switches` 的三个键是分析方点名的**下限**；`physics_enabled` 对**没有刚体**的样机（`append-translate`、
   `sdef-skin`）没有物理含义，值只是「当时菜单是开的」这一个事实。

## Comments

* 2026-09-28 建档 + 落地（subagent，分支 `collect-semantics`，基于集成分支 6e5c783）：
  采集器 `/2` + `switches`/`vertex_stream` + 读侧两代兼容 + 清单 §7 + 对外指南 §3 + 新用例（含四组反证）。
  绿点：`test_25`(14) / `test_09_oracle`(14) / `test_09_oracle_vertices`(7) / `test_13`(7) / `test_19`(7) 全绿。
* 全量测试：本 worktree 没有 `build/` 产物，借用 integration worktree 的 exe（**它比本分支点新**：
  `impl/cli-bake-pipeline` 已前进到 6094f7b，含 SDEF 与相机插值修正）⇒ 414 个用例 6 个失败，
  全部是「exe / 构建产物与环境」类（`test_02` fixtures 逐字节对不上新 src、`test_04` 蒙皮对不上新 exe、
  `test_12` 与 `test_run_all_stale_guard` 需要本地 `build/` 下的目标），与本票改的文件**无交集**。