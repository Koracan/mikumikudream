# 以 MIT 发布，并在 GitHub Release 分发二进制

MikuMikuDream 以 MIT 许可发布，并在 GitHub Release 上分发二进制包。选宽松许可是为了让 PMX/VMD 读写器与物理烘焙器能被其他工具复用——本项目的价值不在独占实现，而在把 MMD 兼容的可复现烘焙做出来。**因为这个项目要分发二进制，Qt 6 必须动态链接**：LGPLv3 要求终端用户能够替换 Qt 库，静态链接即违反该条件。Bullet（zlib）与 saba（MIT）只要求在第三方声明中保留出处。

## Consequences

- **任何静态链接 Qt 的做法都是发布阻断项**，包括把 Qt 打成单一可执行文件的分发方式。
- 发行包必须附 `THIRD_PARTY_NOTICES`，至少覆盖 saba（MIT）、MikuMikuFormats（CC0）、Bullet（zlib）、Qt（LGPLv3），以及 saba 内 vendored 的 glm / spdlog / sol2+lua / imgui / stb / tinyxfileloader 等。
- 只允许引入 LGPLv3 兼容的 Qt 模块；GPL-only 的附加模块不得进入依赖。
- 依赖必须可复现地钉死（aqtinstall 的 Qt 版本、Bullet 2.89 的 sha256、MSVC 工具集），否则"分发的二进制"与"仓库里的源码"会对不上。
- 模型与动作资产（含任何测试用模型）一律不进仓库、不进发行包。

## 修订（2026-09-28）：必备清单以 `THIRD_PARTY_NOTICES` 为准，saba 与 MikuMikuFormats 移出

**与原文冲突的地方**：上面 Consequences 的**第 2 条**要求发行包附的 `THIRD_PARTY_NOTICES`「至少覆盖
saba（MIT）、MikuMikuFormats（CC0）、Bullet（zlib）、Qt（LGPLv3），以及 saba 内 vendored 的
glm / spdlog / sol2+lua / imgui / stb / tinyxfileloader 等」。这条清单**已经不成立** ——
它假定的依赖树里 saba 是我们的库、而且我们会分发它。
**原文一个字都不删，以此修订为准**（写法照 ADR-0002 的「修订」段）。

**触发这条修订的新事实**：

- **ADR-0002 已于 2026-09-28 修订**：IO 的**读侧**交 vendored **nanoem**（MIT，commit 钉死
  `30acffaa29f5d2eb9e997d69418f2e4b97b5894f`，只取上游 `nanoem/` 子目录），**写侧自研**。
  「求值器以 saba 为起点改写」这一点未变，但 **saba 本身不再是一个被 vendor、被链接、被分发的依赖**。
  证据链：ADR-0002 的「修订」段、`.scratch/cli-bake-pipeline/recon/nanoem-recon.md`、
  `third_party/nanoem/PROVENANCE.txt`。
- **saba 现在只是测试期 oracle**：一个**跑在我们仓库之外**、**不随我们分发**的独立可执行文件
  （`saba_dump.exe`，由 oracle 流程手工调用；见 `.scratch/cli-bake-pipeline/plan.md` §12）。
  本仓库里没有任何 saba 源码。既然我们自己不分发它，它的许可（以及它自己 vendored 的
  glm / spdlog / sol2+lua / imgui / stb / tinyxfileloader）就不产生我们的分发义务。
- **MikuMikuFormats 只是只读参考**：读的是 MMDBridge 里**别人目录**下的
  `MikuMikuFormats/{Pmx.h,Pmx.cpp,Vmd.h}`，用来交叉核对字段顺序与分支条件；
  **从未 vendor、从未链接**，且 `src/io/README.md` 记着「没有直接复制代码」。CC0 本身也不要求署名。
- **实际 vendored / 链接的第三方变成了另外四个**：Bullet 2.76（zlib）、nanoem（MIT）、
  Alembic 1.8.12（BSD-3-Clause，**不是** MPL）、Imath 3.2.1（BSD-3-Clause，Alembic 的硬依赖，关不掉）；
  GUI 里程碑再加 Qt 6（LGPLv3）。
- **本 ADR 另有两处过时**，一并作废：引言里「Bullet（zlib）与 saba（MIT）只要求在第三方声明中保留出处」
  的 saba 半句；Consequences **第 4 条**里的「Bullet **2.89** 的 sha256」——
  实际钉的是**官方 2.76 源码 tarball，零补丁**（pin 见 `third_party/bullet-2.76/README.md`）。

**决定：必备清单不再写死在本 ADR 里，以仓库根的 `THIRD_PARTY_NOTICES` 为唯一出处。**

- 该文件按「名称 + 版本 / commit pin、SPDX 标识、许可证文件的仓库内路径 + **真算出来的 sha256**、
  额外条款」四个字段逐条列，并**自带全部 license 正文**，所以发行包只附它一份就够。
- 当前条目：**Bullet 2.76（`Zlib`；其中 GIMPACT 是三方许可，我们选 zlib/libpng）、
  nanoem（`MIT`，只取上游 `nanoem/`）、Alembic 1.8.12（`BSD-3-Clause`，含
  `ALEMBIC ATTACHMENT A` 整段）、Imath 3.2.1（`BSD-3-Clause`）**；
  另有一节「将来会加入」记 Qt 6（LGPLv3）。
- **nanoem 的 `emapp/` 是 MPL-2.0，且没有被 vendor**（ADR-0002：只作行为参考，不复制其代码）。
  只要守住这个边界，仓库整体仍是 MIT；**一旦引入 `emapp/` 或任何 MPL-2.0 文件，就必须按 MPL 的
  文件级 copyleft 重新决策**——那不是「补一条 NOTICES」能解决的。
- **不背书**：Alembic（ILM / Lucasfilm / Sony Pictures Imageworks）与 Imath（OpenEXR Project）
  都适用 BSD-3 第 3 条，`THIRD_PARTY_NOTICES` 里已写明不得用其名号暗示背书。
- **未变的部分**：本节之外的全部判断仍然有效 —— 以 MIT 发布、在 GitHub Release 分发二进制、
  **任何静态链接 Qt 的做法都是发布阻断项**、只允许引入 LGPLv3 兼容的 Qt 模块、
  模型与动作资产不进仓库也不进发行包。
