# 04: 插件随包走

**What to build:** 仓库根的 `plugins/` 是源：构建时整份拷到 exe 旁（与 `python_scripts` 同一条 custom target 的形状），便携包从同一份收进包根。user 模式下数据根搬去用户目录，解析器仍能在 exe 旁找到随包插件。文档写清三个位置：源、构建产物、包内。

**Blocked by:** 01

**Status:** done（2026-11-22，分支 stage3/04-plugins-ship，一个提交）

- [x] `mise run build` 之后 `build/plugins/` 是仓库根的整份拷贝
- [x] `mise run pack` 出来的包里有 `plugins/`，解包后窗口能加载里面的插件
- [x] 用 `MMDM_DATA_MODE=user` 启动时，随包插件仍然被找到（exe 旁那份）
- [x] 数据根与 exe 旁同名时数据根优先，stderr 点名
- [x] 包里文档说清插件放哪、怎么加、为什么改完要重启

## 落地

读数（Windows，本机）：

- `mise run build` 之后 `build/plugins/` 是仓库根的 7 个文件（含 `plugins/.gitattributes`），逐文件 sha256 相同；`mise run test --pattern test_129_the_plugins_reach_the_build_output.py -j 4` => passed 2 / failed 0。
- `mise run pack`：rc=0，130 条 `[OK]`、0 条 `[FAIL]`；归档 361 条、47203425 字节、sha256 `23a57d082585f29263e39e5475a57dd7ef432e8c01c33634759d75d991c18e64`（同一棵工作树打两次，同一串字节；清单里记着 `source.commit`，换一个提交再打是另一串）；包内 `plugins/mmd_pmm/` 6 个文件与仓库逐字节相同，清单 `files[]` 360 个文件、`text_files` 里那 6 条都带 reason 与 component=app；两向文本白名单 31 条（`docs/ i18n/ mcp/ plugins/ python_scripts/`）。
- 解包副本上起三次真窗口：portable 那次只有一行 `mmdm_plugin_row_mmd_pmm_import_pmm`，文字取自包内插件自己的 catalog（en）；`MMDM_DATA_MODE=user`（`LOCALAPPDATA`/`XDG_DATA_HOME` 指临时目录）那次同一条行仍在，而 `--data-dir` 报出的用户数据根下没有 `plugins/`；数据根里放同名插件时它胜出，stderr 说 exe 旁那份 `not loaded` 并点名它的路径。
- 那条全量档模块手工跑了一次（不是全量档）：`MMDM_TEST_PACKAGE_ZIP` / `MMDM_TEST_PACKAGE_STAGE` 指向这次打包，`python -m unittest tests.test_130_the_plugins_reach_the_package` => 4 条绿，7.6 s。
- `mise run lint` 绿。

决定：

- 构建拷贝比 `python_scripts` 多一步 `rm -rf`：`copy_directory` 不删旧文件，改过名的插件目录会留在构建产物里，“整份拷贝”这条就不成立。
- 包内 `plugins/` 与 Qt 的插件目录并列（Windows 在包根，Linux 在 `plugins/` 下），所以打包拒收与 Qt 插件目录同名（`platforms` / `styles` / `imageformats` / `generic` / `tls` / `networkinformation`）的插件目录，`plugins/` 一个文件都没有也拒收。守卫是 `portable_common.plugin_directory_problems`，快档那条判据喂临时目录逐名反证。
- 随包插件文件走 `PACKAGE_TEXT_FILES`（origin `repo:plugins/...`），于是“清单里每个文件都有 reason”“包里多一个文件就红”“两向文本白名单”三处判据自动覆盖它们。点开头的文件与 `__pycache__` / `.pyc` 不随包（`plugins/.gitattributes` 因此不进包）。`check_text_files` 把 Qt 自己的插件文件从文本面排除（Linux 上它们同在 `plugins/` 下）。
- 快档臂与包臂分成两个模块：`run_all_collect` 的不变量要求取 portable 产物的模块落在全量档，所以构建拷贝那一臂是 `test_129…`（快档），包那一臂是 `test_130…`（全量档 [portable] + `PACKAGE_STAGE_CONSUMERS` + 窗口冷启预算 3）。两臂塞进同一个模块会把快档那臂一起推进全量档，等于没有快档。
- 文档：包内 README 的插件一节（`readme.contents.plugins` 与 `readme.plugins.heading/where/add/restart`，en 与 zh 两列）说清放哪、怎么加、为什么改完要重启；仓库 README 两种语言各一节说源 / `build/plugins` / 包内；`docs/build/portable.md` 的布局表两处加重名守卫一句。
- 没做：Linux 打包验证（这一批仍只 Windows）；热重载（不存在）；启用/禁用清单（不做）。
