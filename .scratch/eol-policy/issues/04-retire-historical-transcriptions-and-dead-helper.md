# 04: 收掉历史转抄与一处死代码

**What to build:** 把"没有任何代码读、却记着某串字节"的历史值标注清楚，并删掉一处没有调用点的摘要函数。

**Blocked by:** 01（标注的话术引用票 01 的政策与 ADR）

**Status:** ready-for-agent

- [ ] 四处历史转抄，逐处核对上下文后标注为**历史值、不是判据**（或按判据销掉）：
  - `profiles/stable.json` 的 raw 值 `c2731818…`：`.scratch/cli-bake-pipeline/issues/08-manifest-report-determinism.md:134`
  - `src/eval/camera_dump_operator.cpp` 的 raw 值 `f1a57b2d…`：`.scratch/gui-motion-editing/issues/24-camera-rewrite-through-file-level-read.md:107`
  - `src/gui/screenshot.cpp` 的 raw 值 `9657984b…`：`.scratch/gui-motion-editing/issues/28-window-screenshot-for-eyeballing.md:289`
  - `tools/fk_ik_edit_pipeline.py` 的 **LF 归一化**值 `3be3a8e4…`：`.scratch/gui-motion-editing/issues/11-cli-and-operator-closure.md:111`
  ★ 注意：这四处**两种口径并存**（前三处是 CRLF 时代记的 raw，第四处是归一化后的值）——标注时要写明这一点，它是本轮问题的化石 ★
- [ ] 先跑 `tools/check_purged_summaries.py`，改完再跑：`.scratch/**` 在它的判据面上，**以判据为准**（它可能要求"销掉"而不是"标注"）；它红了就按它说的做，不要改判据
- [ ] 删掉 `tests/test_31_fold_boundary.py:101` 的 `sha256_of`（全文件无调用点；删之前用一次全量搜索确认）
- [ ] 不要提交

## Comments

**不要顺手扩大**：本票只动上面这几处。其他"文档里出现十六进制"的位置属于 `tools/check_purged_summaries.py` 的登记面，不归本票。

## 实现轮回报（2026-09-30）

**四处历史转抄都标了"口径"**（08-manifest-report-determinism.md 的 profile_sha256、24-… 的
camera_dump_operator.cpp、28-… 的 screenshot.cpp、11-… 的 fk_ik_edit_pipeline.py）：
前三处写明是"**当时的检出字节**（CRLF 时代）—— 历史转抄、不是判据"，第四处写明它是 **LF 归一化之后**的、
与前三处**不是同一把尺子**（两种口径并存 = 这一轮的化石）。

**死代码**：tests/test_31_fold_boundary.py 里的 sha256_of 删掉（全仓 git grep test_31_fold_boundary 只有票面
提到它，没有调用点；顺带删掉因此不再使用的 import hashlib），read_bytes 仍被用（保留）。

**判据的原始输出（改前 → 改后）**

       改前：「tools/check_purged_summaries.py」rc=1，红 5 条。
       改后：rc=1，红 **5 条（同 5 条、逐条相同）** —— 即这四条标注**没有新增红**。

   ★ 这 5 条**开工前就在**、且与票 04 的四处无关 ★：全部落在上一轮（便携打包）的产物里 ——
   docs/build/portable.md（2 条"未登记的长十六进制摘要" + 1 条"许可见证"行的比率形状）与
   .scratch/portable-zip/issues/04-vc-runtime-app-local.md（2 条同形状）。
   证据：那两份文件与 HEAD **逐字节相同**（「git diff --stat HEAD -- <paths>」空），且红名单里没有本轮的任何一个文件。
   修法（谁的地盘谁修，本轮不动上一轮的产物）：给 docs/build/portable.md 的 CPython 归档摘要与"逐字节可复现"
   那一处加 DECLARED_DOC_CATEGORIES 的**类别**登记，并给"许可见证"那三行加一条 DECLARED_MEASUREMENTS 例外
   （「VS 2026 / 14.51」是**产品版本号**，不是分数形状的测量）。

**补记（退役，后一轮）**：本票 Checklist 里「先跑 `tools/check_purged_summaries.py`」那条判据已**退役并删除**
（它不是本票的判据；退役裁决与最终输出见 `.scratch/verify-suite/issues/01-retire-the-purge-judge.md`）。
本票自己的四处历史转抄标注与死 helper 清理见上面的实现轮回报，不受影响。
