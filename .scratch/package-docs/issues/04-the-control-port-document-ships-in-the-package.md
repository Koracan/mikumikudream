# 04: 那份文档进包（包内清单、白名单、反证）

**What to build:** 便携包里真的多出那份控制端口文档：随包文本那张表加一行（带理由），包内清单、必需项清单、部署白名单与行尾规则全跟着动；全量档新增一条同形判据（包内字节等于渲染、集合双向、有 CR 即红）与一条反证（拿掉白名单那一行、或把那份文档删掉 ⇒ 红并点名改坏的是哪一样）。构建说明里那份包内布局与「包内文档是生成的」两节同步。

**Blocked by:** 03

**Status:** done（2026-10-08 实施并合入 master；分支 pkgdocs/control-port，提交 e48ed60，验收证据见文末 ## Comments）

## 验收清单

- [x] 解开的包里多一份控制端口文档（与另两份文档同层）
- [x] 随包文本那张表多一行：包内路径、来源（生成物）、组件、以及为什么它该在包里
- [x] 包内清单的 files 与 text_files 两处都有它（含大小与 sha256）
- [x] 必需项清单认它（少了就红）
- [x] 包内那份与渲染结果逐字节相同；含 CR 即红；行尾规则落在暂存根那条规则下
- [x] 部署白名单两个方向都判：白名单有而包里没有 ⇒ 红；包里有而白名单没有 ⇒ 红
- [x] 反证：拿掉白名单那一行 ⇒ 红并点名；删掉那份文档 ⇒ 红并点名；复原后转绿
- [x] 构建说明里那份包内布局表与「包内文档是生成的」那一节同步，并且提到这份新文档
- [x] 包仍然逐字节可复现（同一份源码打两次，字节相同）

## Comments

**2026-10-08 收账（tech lead）。** 实施分支 `pkgdocs/control-port`，提交 `e48ed60`，合入 master `4311731`（工作树 `.dsh/wt/pkgdocs-control-port`）。

整个计划在收账那一天的整跑读数：全量档 `mise run test --tier full` = **passed 2486 / failed 0 / errored 0 / skipped 0**（elapsed 429.2s；含包判据、净化环境那几族与 `test_86` 的重复链接）；自检档 `mise run test --tier self-test` = **passed 217 / failed 0**。

**落地**：`tools/portable_common.py` 的 `PACKAGE_TEXT_FILES` 加一行（`docs/CONTROL-PORT.md` / `generated:control-port` / `component=docs` / 带理由）；`tools/pack_portable.py` 的 `place_text_files()` 加那一支（与另两份**同一趟、同一个出口**，复用缓存 payload，每趟只跑一次 `--api-json`）；`tools/check_portable.py` 新 `check_control_port_doc()` 并进 `check_tree()`；`docs/build/portable.md` 的布局表补上新文档、并把漏掉的 `docs/SKILL.md` 一起补齐，那一节改成「包内那三份文档都是生成的」。

**我复验的读数**（主检出）：包内那一份 `docs/CONTROL-PORT.md` 与用**包内那个 exe** 的 `--api-json` 渲染出来的那一份**逐字节相同**，`control_port_doc_problems()==[]`，无 CR；`manifest.json` 的 `files[]`（15816 字节 / `component=docs`）与 `text_files[]`（`origin=generated:control-port`）两处都有它；`docs/` 下三份同层；`mise run pack` 两次 zip 的 sha256 相同（同一棵树）。
**反证（实施者跑的手工 + 判据 proof_j/k/l/m）**：拿掉白名单那一行 ⇒ `[FAIL] the package has docs/CONTROL-PORT.md and the deployment whitelist does not list it`；从包树副本里删掉那一份 ⇒ `check_text_files` / `check_required` / `check_control_port_doc` 三条各自红并点名；复原转绿。

**留给后面（本计划范围外，需裁决）**：
- 散文里有两个「实现里有、出口没带」的名字：`control-port.json`（端口文件，票 03）与 `mmdm-mcp.py` / `mmdm-mcp` / `mmdm-mcp.ps1`（客户端那三个文件，票 06）。它们今天由散文如实写着，但**没有判据**钉着「散文与实现不漂」——改实现的名字时判据会红（`test_92` 找 `control-port.json`），改散文不会。想让它可判就要把 `control_port_published_file_name()` / `MCP_FILES` 也放进出口，那超出本计划给出口那一块写定的内容。
- 跨构建树的 exe **不是**逐字节相同的：实测两棵树里**每一个 `.obj` 都不同**（调试信息里带的是那棵树自己的绝对路径），于是两个树的 zip sha 也不同。同一棵树里两次链接 / 两次打包逐字节相同（`/Brepro` 有效，全量档 `test_86` 绿）⇒ 「包逐字节可复现」的口径仍然是**同一棵树**，跨树比较会看到不同的 sha。
