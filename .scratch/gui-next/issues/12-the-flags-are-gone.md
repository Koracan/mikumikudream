# 12: 窗口没有测试用旗子，python 从 stdin 读脚本

**What to build:** 删掉 GUI 的四条测试用旗子（`--call`、`--picture`、`--self-test`、`--smoke-test`），把靠它们的东西改走算子或 `python`；**一条新算子都不加**。顺带让 `python` 子命令支持从 stdin 读脚本。

**Why:** 旗子是第二个入口；而「把一拍走一遍 + 画出来 + 写文件」那种混合逻辑也不该做成一条算子——算子的功能要单一，组合是脚本的事。

**Blocked by:** 11

**Status:** ready-for-agent

## 一、四条旗子删干净

- [ ] `--call`、`--picture`、`--self-test`、`--smoke-test` 连同 `call_entry.*`、`picture_probe.*`、`probes.cpp` 里那两个入口、`--help` 文本一起删。留下 `--api-json`、`--version`、`--help`、`python`、`--port`、`--no-port`。
- [ ] 四条都不再是旗子：`mmdm_gui --call x` 这类行按「没有这个选项」被拒绝。

## 二、不加算子；证据改用现成的单一功能算子

- [ ] **像素证据用 `render_frame`**（`src/operators/picture.cpp`，Visible，早就存在）：基线（756x543，各 1,232,225 B）
  - 空会话：`6dbc050f3c6bb9ffd08ba29edd89a4996167375450fdbee91b9f49d22c592f4a`
  - content-rich + 选骨 #1 + 第 12 帧：`8cad552d22db0dbcd62e17498a64e257069da7da667738b68a52bd4f2f9fb9a0`
  改完必须逐字节不变。
- [ ] `--self-test` 的「整份重算比一次」判据与画得出来检查，**随旗子一起退场**；`MMDM_PUBLISH_READING=1` 这条诊断保留，打印挪到窗口关闭时。
- [ ] 只被 `--picture` 用的死代码（`set_the_picture_canvas`、`the_frame_of_the_picture` 之类）清掉，先 `git grep` 确认无别的读者。

## 三、`python` 从 stdin 读脚本

- [ ] `python - [-- args...]` 两个前端都从 stdin 读整段脚本执行；`sys.argv[0]=="-"`；失败行写 `<stdin>`；退出码与文件那条同一套映射。解析在 `src/host/python_script.cpp` 一处。

## 四、靠它们的东西改走算子或 `python`

- [ ] `tools/check_portable_window.py`：菜单表读改 `python -`；臂③改 `capability_table`（每语言一遍，看 `widgets[].present` 与标签非空）；删掉落临时脚本那套。
- [ ] `tools/portable_common.py` 同理。
- [ ] 迁移后的包内检查必须还能红（弄假一个 `present` 演示一次）。

## 五、账

- [ ] `mmdm.api/4` **不换号**：Visible 表一行没变（不加算子）。
- [ ] `docs/build/portable.md`、`docs/build/qt-gui.md`、`src/gui/interface_help.cpp` 里对这四条旗子的说法删掉；顺手清掉文档里已经不存在的 `--screenshot`。
- [ ] `docs/adr/0020-the-window-is-a-projection.md` 与 `docs/adr/0065-the-window-is-a-projection-not-a-copy.md` 里「全量重算退到自检」那句如实改：判据随自检退场，理由是它只能在产品里留一条「整份重算」的第二条路；现在的保证是「一份纯函数 + 一张派发表」这个结构。

## 六、验收

- [ ] `render_frame` 两条 sha256 与上面的基线相同。
- [ ] 四条旗子被拒；`--help` 不再提它们。
- [ ] `python -` 在两个 exe 上都读通（带 `--` 参数一次），脚本抛异常也有读数。
- [ ] `mise run pack` 绿（含迁移后的包内检查），并给一条「包里 `python -` 读通了」的读数。
- [ ] 七步真窗口 `EXITCODE: 0 (0x0)`；`hang_rate 5 3` → 0/5；快档 + 全量 + lint 绿。

