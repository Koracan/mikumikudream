# 23: 读侧必须保住 VMD 文件里的键顺序 —— 「载入后未修改即写出」必须逐字节可复现

**What to build:** 把「无损兼容」里那句「**不重排序**」变成真的：`src/io` 的读→写往返必须对**任何**输入文件逐字节相同。

**Status:** open （**阻塞票 10/11**：源文件不可复现时 `collapse` 会正当地拒绝，于是真实动作跑不通）

**Blocked by:** None（`src/io` 与在飞的票 06 不重叠）

**发现于**：票 08 落地后，tech lead 独立普查了全部 12 份样机 VMD 的 `collapse`（不带约束图 = 纯复制路径）可复现性：

| 结果 | 样机 |
|---|---|
| 逐字节可复现（9 份） | single-body-drop / single-joint-pendulum / chain-hang / single-leg-ik / append-chain / append-translate / collision-pair / sdef-skin / pmx21-soft-body |
| **被拒 `collapse.source_not_reproducible`（3 份）** | **pendulum-free.vmd（首差 byte 54）**、**pendulum-tilt.vmd（首差 byte 54）**、**deform-after-physics.vmd（首差 byte 3495）** |

（原始日志：`build/t08verify/{pendulum-free,pendulum-tilt,deform-after-physics}.log`；
普查脚本 `build/t08_probe.sh` 的输出在会话记录里。）

**为什么 byte 54 是决定性的**：`30 字节 magic + 20 字节模型名 + 4 字节骨键数` = 第一条骨键记录从 **54** 开始。
这两份文件各有 **2 条键、2 条轨道、都在帧 0** ⇒ 差在**同帧两条轨道的先后**，不是数值。
算子自己点名了三条成因：「键没有按轨道分组排 / 非零 self shadow 或 light 段 / IK 段的 visible 字节不是 1」。

**为什么这是缺陷而不是口径**：`CONTEXT.md` 的「无损兼容 (Lossless Compatibility)」原文是
「对『载入后未加修改即写出』这一情形，保证语义等价、未识别字段原样保留、**不重排序**」。
读侧（nanoem 的全局排序/重新分组）把顺序丢了 ⇒ 那句承诺现在是**假的**。

**另一处已知的信息损失，同一条根因**：`tests/test_24_camera_interp_byte_order.py` 已经记账过
`cam-authored.vmd` 的相机键在文件里是**乱序**的（`0,15,7,26,30`），读进来再写出去会变成升序。
票 24 只能退而断言「逐键记录相同 + 键集合相同」。本票做对之后，那条限制**应当被撤销并改成整文件 `cmp`**。

## 要做的事

- [ ] `src/io` 的读侧**保住源文件里的键顺序**（骨 / 形态 / 相机 / IK 四类轨道各自的原始出现顺序）。
      **不许**用「按帧号再排一次」绕过 —— 缺陷来自**非稳定排序 + 重新分组**，所以要按**原始字节顺序**修。
- [ ] 写侧按读到的顺序写回（写侧已有唯一实现 `src/io/vmd_file.cpp`，别新造 writer）。
- [ ] **正向验收**：全部 12 份样机 VMD，`mmdm collapse --model <对应 pmx> --motion <f> --output <o>`
      （**不带** `--bindings`）⇒ `cmp` **逐字节相同**、rc=0。给出 12 条的 rc 与 sha256。
- [ ] **真实 MMD 产物也算**：`.dsh/ground/collect2/cam-authored.vmd`（已知乱序）与
      `.dsh/ground/collect2/cam-authored-2.vmd`、`.dsh/collect*/\*/.vmd\` 里能找到的那几份 ——
      读进来经相机写侧、再 `cmp` 整文件。真值现场走 `tests/ground_truth.py`（不许自己拼路径），
      不在本机就按票 01 的 skip 契约（原因 + 全部候选 + 取回命令）。
- [ ] **手工造一份「最坏情况」样机**（不许改既有样机）：两条轨道**同帧**各有键、且轨道顺序与帧号顺序**不一致**；
      范围 0..30；断言读→写逐字节相同。这份文件进 `assets/fixtures/`（新增，别动老的）或放测试自己造
      （二选一，说清理由 —— `assets/fixtures` 的 sha256 被 provenance 钉着，新增要同步 manifest）。
- [ ] **反证**：把「保住原始顺序」改回「按帧号排序后输出」⇒ 上面那条手工样机的用例**必须红**（先红 → 还原 → 绿）。
- [ ] **撤销票 24 的降级断言**（如果本票真的修好了）：把 `cam-authored.vmd` 的整文件 `cmp` 从
      「不可能相同」改成「必须相同」，并在注释里写明这条限制是怎么被撤掉的。**如果做不到，不许改那条断言**，
      要在报告里说清为什么。
- [ ] **不许弄红**：`tests/test_12_key_order.py`（乱序骨轨/IK 轨给 MotionSampler 的那批）、
      `tests/test_03_motion.py`、`tests/test_io_vmd_curve_semantics.py`、
      `tests/test_24_camera_interp_byte_order.py`、`tests/test_08_*_e2e.py` 与所有 bake 的 golden。
      **求值结果一个 bit 都不许变**（键顺序不该影响求值；如果变了，说明求值器依赖了顺序 —— 那是**另一条**要报的发现，
      不要顺手"修"）。
- [ ] 用例数只增不减，`skipped` 不许增（当前基线 5）。

## 边界

- **拥有**：`src/io/**`、`src/core/scene.h`（**只许追加**：若要给 Motion 加"原始顺序"字段）、
  `tests/**`（优先新建模块；允许改 `tests/test_24_camera_interp_byte_order.py` 的那两条降级断言）、
  `assets/fixtures/**`（**只许新增**）、`assets/fixtures/manifest.json`（新增样机时同步）、
  `.scratch/gui-motion-editing/issues/23-*.md`。
- **不许碰**：`src/eval/**`、`src/physics/**`、`src/report/**`、`src/bake/**`、`src/cli/**`、`src/operators/**`、
  `src/gui/**`、`cmake/**`、顶层 `CMakeLists.txt`、`tools/**`、`scripts/**`、`profiles/**`、`docs/adr/**`、
  `licenses/**`、`THIRD_PARTY_NOTICES`、`tests/run_all.py`、`tests/test_run_all_stale_guard.py`、
  `tests/ground_truth.py`、`tests/oracle_common.py`。
  （`third_party/nanoem/**` **不是**你的文件：nanoem 是 vendored 的只读第三方，**不许改**它。
  保住顺序要在**我们的**读侧做 —— 这正是本票的主要难点，报告里要说清你怎么做的。）

## Comments

（待补：12 份样机的 rc/sha256、手工样机的构造、反证的红/绿、票 24 那两条降级断言的下场。）
