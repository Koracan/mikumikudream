# 12: 窗口没有测试用旗子，python 从 stdin 读脚本

**What to build:** 删掉 GUI 的四条测试用旗子（`--call`、`--picture`、`--self-test`、`--smoke-test`），把靠它们的东西改走算子或 `python`；只补两个算子（`picture`、`self_test`）。顺带让 `python` 子命令支持从 stdin 读脚本。

**Why:** 旗子是第二个入口。这一层的一切问题都该由算子回答；能由算子回答的却做成旗子，就是给同一件事留了两条路。`python` 也从 stdin 读，工具就不必为了交一段代码而落临时文件。

**Blocked by:** 11

**Status:** ready-for-agent

## 一、删掉四条旗子

`src/gui/main.cpp` 里 `--call`、`--picture`、`--self-test`、`--smoke-test` 四条连同它们的实现（`call_entry.*`、`picture_probe.*`、`probes.cpp` 里那两个入口）一起删干净，`--help` 文本同步。留下的是 `--api-json`、`--version`、`--help`、`python`、`--port`、`--no-port`。

- [ ] 四条都不再是旗子：`mmdm_gui --call x` 之类的行要按「没有这个选项」被拒绝，而不是被当成别的东西。

## 二、补两个算子（只两个）

- [ ] `picture`：把这个窗口这一拍的批次离屏画成 PNG。参数 `path`、`canvas`（`WxH`，省略就用视口自己的像素对）；答案带 `path`、`bytes`、`sha256`、`width`、`height`、`frame`、`instances`、`draws`、`backend`、`adapter`、`devices`、`targets`、`pipelines`、`static_geometry_uploads`——就是被删的那条旗子印过的那一组。
  必须与它逐字节相同：`--canvas 756x543` 的两例仍是 `7e45e55a…` / `8ad0c1cb…`（各 1,232,225 B）。
- [ ] `self_test`：整份投影重算一遍并与已发布的那份比（「无未发布差量」那条判据），外加这一台机器画不画得出来的检查与发布读数；`ok` 反映判据本身。
  **要能变红**：故意让派发表漏一行，`self_test` 必须判否并说出是哪一格；改回来再判是。
- 不新增 `smoke_test`：包里那条「控件树建得起来」改由 `capability_table` 的 `widgets[].present` 与菜单行文本算出来（见第四节）。

## 三、`python` 从 stdin 读脚本

- [ ] `mmdm_gui python - [-- args...]` 与 `mmdm.exe python - [-- args...]` 都从 stdin 读整段脚本并执行；`sys.argv[0]` 是 `-`，`--` 之后的仍是脚本自己的参数；退出码与文件那条同一套映射；失败行写 `<stdin>` 而不是 `-`。
- [ ] 解析在 `src/host/python_script.cpp` 的 `the_script_this_line_names` 一处，两个前端因此说同一句话。

## 四、靠它们的东西改走算子或 `python`

- [ ] `tools/check_portable_window.py`：读菜单表那条从 `--call capability_table` 改成 `python -`；臂③那条从 `--smoke-test` 改成 `capability_table`（每个语言一遍，逐条看 `present` 与标签非空）。**落临时脚本那套要删掉**。
- [ ] `tools/portable_common.py` 里生成文档读菜单表同理。
- [ ] 这个工具必须还能红：临时把一个控件的 `present` 弄假（或删一条菜单标签），检查要红，再改回来。

## 五、账

- [ ] `mmdm.api/4` → `mmdm.api/5`（算子表长大了两条），`docs/agents/operator-usage.md` 那个数跟着改。
- [ ] `docs/build/portable.md`、`docs/build/qt-gui.md` 里对这四条旗子的说法删掉/改成算子与 `python -`；顺手清掉文档里已经不存在的 `--screenshot`。
- [ ] `docs/adr/0020-the-window-is-a-projection.md` 里「全量重算退到自检：`--self-test` …」那句改成 `self_test` 算子。
- [ ] `src/gui/interface_help.cpp` 的帮助行同步。

## 六、验收

- [ ] `--api-json` 里两条新算子的声明完整（参数、答案格、说明），`schema` 是 `mmdm.api/5`。
- [ ] 像素基线经**新算子**复现：同一段调用下两例 sha256 与字节数逐字节等于基线。
- [ ] 七步真窗口 `EXITCODE: 0 (0x0)`；`hang_rate 5 3` → 0/5。
- [ ] 快档与全量测试绿、`lint` 绿；`mise run pack` 绿（含迁移后的包内检查），并给出包里那份 `python -` 真的读通了的读数。
- [ ] `mise run pack` 的条目数与改名后那次（299 / 36,060,289 B 上下）的差要能逐条解释。
