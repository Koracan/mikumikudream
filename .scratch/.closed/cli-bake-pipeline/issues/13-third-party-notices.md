# 13: 第三方许可与分发义务（`THIRD_PARTY_NOTICES`、ADR-0005）

**What to build:** 把 ADR-0005 要求的**分发义务**落成可核对的文档：仓库根一份 `THIRD_PARTY_NOTICES`，
逐条列出我们**真的** vendor / 链接 / 分发（以及**语义参考**）的第三方，每条给 pin、SPDX、
许可证文件的仓库内路径与**真算出来的 sha256**、额外条款；许可证原文必须在树里；并修正 ADR-0005 里
被 ADR-0002 修订（2026-09-28）**改过的那句话**。

**说明：本票是事后补的。** 这项工作最初**没有票据认领**（它是 ADR-0005 的遗留义务，
由 tech lead 直接派发）。补一张票只为让证据与偏离留痕，便于交接。

**Blocked by:** 无（纯文档；不依赖任何构建）

**Status:** done

- [x] 仓库根 `THIRD_PARTY_NOTICES`：四条主条目 **Bullet 2.76（`Zlib`）/ nanoem（`MIT`）/
      Alembic 1.8.12（`BSD-3-Clause`）/ Imath 3.2.1（`BSD-3-Clause`）**，
      另有一条**语义参考**条目 **saba（`MIT`，未 vendor / 未链接 / 未分发）**
- [x] 每条：名称 + pin（照抄 `third_party/<lib>/PROVENANCE.txt` 或 `README.md`）、SPDX、
      许可证文件的**仓库内路径** + **sha256**、额外条款 / 边界
- [x] 许可证**正文**自带在 `THIRD_PARTY_NOTICES` 里（含 Alembic 的 `ALEMBIC ATTACHMENT A` 整段），
      所以发行包只附这一份文件
- [x] 许可证原文文件都在树里：`third_party/{bullet-2.76/LICENSE, nanoem/LICENSE.MIT,
      alembic/LICENSE.txt, imath/LICENSE.md}`；缺的补齐且**字节与原上游副本一致**
- [x] ADR-0005 加「修订（2026-09-28）」段：原文要求 NOTICES 覆盖 saba / MikuMikuFormats 的那句
      **与 ADR-0002 修订冲突**，必备清单改为以 `THIRD_PARTY_NOTICES` 为准（**原文不删**）
- [x] ADR-0005 再加「修订（2026-09-28，之二）」段：按 tech lead 裁决把 saba **加回** NOTICES；
      写明与上一修订段的冲突、`saba ↔ src/eval` **未做逐行比对**这一未收口项，
      并明确**不改变二进制分发的结论**
- [x] 边界写清：nanoem 的 `emapp/` 是 **MPL-2.0 且未 vendor**（一旦引入必须按 MPL 重新决策）；
      Bullet 的 **GIMPACT 是三选一许可**（我们选 zlib/libpng）；**不背书**（BSD-3 条款 3）

## Comments

**分支 / commit**（`t-notices`，worktree `.dsh/wt/notices`）
- `be598be` 首版：`THIRD_PARTY_NOTICES`（四条 + 边界 + 前瞻）+ ADR-0005 修订（之一）；
  同时补 `third_party/alembic/LICENSE.txt`、`third_party/imath/LICENSE.md` 与两处 `.gitattributes`
- `cd5d239` Bullet 逐字节复核后的真实文件计数（295 = 115 `.cpp` + 173 `.h` + 7 构建文件）
- `a6074f3` 修正 saba 措辞（代码里唯一命中是 `src/core/scene.h:466` 的旁证注释）
- 以上三个已由 tech lead 合入集成分支；`6f17723` 由 tech lead 追加了 §1.2（**实测 GIMPACT 未进产物**）
- 本票最后一笔（A3 裁决）：saba 单列为 §5 + ADR-0005 第二修订段 + ADR-0002 交叉引用 + 本票面

**与 plan 的偏离（四处，都是主动报备过的）**
1. **补了两份许可证原文 + 两处 `.gitattributes`**：第一版建树时集成分支还没有
   `third_party/{alembic,imath}`（t07 未合），按「缺谁补谁」补正文；`.gitattributes`（`* -text`）
   是为了让记录的 sha256 在检出后仍成立（`core.autocrlf=true`）。四个文件都与 t07 的同名 blob
   **逐字节相同**，所以合并时被 t07 的版本覆盖成同一个 blob，**没有重复也没有冲突**。
2. **saba 一度被移出后又加回**（ADR-0005 两个修订段都留着）。最终状态：单列 §5，**语义参考**身份，
   明确「未 vendor / 未链接 / 未分发」，且**不声称代码没被复制**（没做过逐行比对）。
3. **多了两条内嵌组件条目**：nanoem 自带的 **Parson** 与 **khash.h**（都是 MIT，随 nanoem 参与链接），
   单列为 §2.2 并给出各自版权行与 sha256。
4. **新建了本票（13）**：原任务没有票，为留痕补建。

**验收命令与实测结果（全部只读，可复跑）**
- 逐条重算 NOTICES 里的 `路径 = sha256`（8 条）：对 `git cat-file blob HEAD:<path>` 的字节算 sha256
  → **8/8 一致**（因为四棵 vendored 目录都有 `* -text`，blob 字节 == 检出字节）
- Bullet「零补丁」：拿 `bullet-2.76.tgz` 与 `third_party/bullet-2.76/src/**` 全量比对
  → **295/295 逐字节一致，MISSING/DIFFER/EXTRA 全 0**；tarball sha256 复算一致
- Alembic / Imath：复算 manifest sha256 → `1071653c…e33a`(275 文件) / `b6f8f4f6…69df`(56 文件)
  与 README 声明一致；tag commit 复算匹配；集成树对上游 tag **0 MISSING / 0 DIFFER / 0 EXTRA**
- nanoem：`PROVENANCE.txt` 列的 **69 个文件 sha256 逐个重算 → 69 OK / 0 differ**
- saba：`48` 行命中（`git grep -c -i saba -- src/eval src/physics` 求和）；
  上游 `LICENCE` 提交内字节 sha256 = `11a52e2589953f2ac9b552aefb4630a0a940d0472dd2dc04a39287fe111e2a32`

**未收口 / 没能核实的（留给下一段）**
1. **`saba ↔ src/eval` 的逐行 / 结构比对 —— 从来没做过。** 所以 NOTICES §5 只记来源与边界，
   **既不声称抄了、也不声称没抄**。要做就做这一次比对并把结论写回 §5。
2. `MikuMikuFormats` 同理：NOTICES §8 只引用 `src/io/README.md` 的自述（「没有直接复制代码」），
   **没有独立复核**，也没有 MMDBridge ↔ `src/io` 的逐行比对。
3. 本票**没有做构建、也没有对最终 `mmdm.exe` 做依赖扫描**；「哪些库进了产物」来自读源码与 CMake
   源集合（GIMPACT 那一条由 tech lead 用 RTTI 类型名实测补上了，见 NOTICES §1.2）。
4. 校验是在**提交对象**（`git cat-file blob`）上做的，**没有另建 detached worktree** 复跑（plan §7 的口径）。
   `git check-attr` 已确认四棵目录 `text: unset`，等价性由它兜底。
