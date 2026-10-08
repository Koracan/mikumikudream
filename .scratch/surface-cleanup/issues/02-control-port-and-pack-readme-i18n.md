# 02 控制端口那段文字搬进便携包 README（接入 i18n）；删掉 `control_port_help_section` 与 test_92 里测帮助的那一族

## 为什么（用户裁决）

- 控制端口**不是 .exe 的调用面**（没人拿 argv 去调它）⇒ 它的协议/notice 文字不该印在 `--help` 里；
  读它的人看的是**便携包里的 README**。
- `tools/pack_portable.py` 生成 README 的**散文是写死的中文** ⇒ `README.txt` 与 `README.zh.txt` 两份**形同虚设**（同一段中文）。

## 要做的（按这个顺序落提交，每步一个提交）

### (a) README 的散文接入 i18n

`tools/pack_portable.py` 的 `readme_text(...)` 里那些写死的中文串，以及 `tools/portable_common.py` 的
`WALKTHROUGH_NOTES`（README「怎么用」那一节的逐条说明），改成**按语言取**：
文案住在界面文案目录那一套机制里（`i18n/` + `src/gui/i18n.cpp` 读它，`tests/test_82_i18n_catalog.py` 钉着它的形状）。
于是 `README.txt`（en）与 `README.zh.txt`（zh）**真的是两种语言**，而且与窗口里的菜单名同一份来源。

- 先读 `tests/test_82_i18n_catalog.py` 弄清目录的形状与注册规则，再决定文案怎么进目录（**不要**另起一套）。
- 判据「README 的菜单那一节必须来自二进制自己报的 `app_actions()`」**不许松**（那是票 06 的重点）。
- CJK 字面量：`tools/check_cjk_literals.py` 只管 `src/` 下的字符串字面量；Python 侧的中文按目录规则走，
  必要时登记 `tools/cjk_literal_allowlist.jsonl`（**两个方向**都要成立：未登记的 CJK 红、登记了却不再匹配也红）。

### (b) 控制端口的 notice/协议文字搬进 README（也从目录取）

今天 README 的那一节是**从二进制 `--help` 的 notices 生成**的（`pack_portable.py` 里那两处 `[FAIL] the control-port section of the README has to be generated from the notices this GUI reports itself`）。
改成：那段文字住在**目录**里（两种语言），README 从目录渲染。
`tests/test_93_control_port_notices_in_the_package.py` 必须照样绿 —— 它判的是**包里 README 有没有那些 notice**，
来源换了、判据不松（它 import 的 `NOTICE_IDS` / `set_problems` 留在 `test_92` 里别动）。

### (c) 删掉 `--help` 里的那一段与测它的那一族

- `src/gui/control_port.{h,cpp}`：删掉 `control_port_help_section()`（实现 + 声明）。
- `src/gui/entries.cpp`：删掉那一次调用（include 若因此没人用也删掉）。
- **留着** `--port <n>` / `--no-port` 两行（它们是 .exe 的真参数，在 global flags 那一段里名正言顺）。
- `tests/test_92_control_port.py`：删掉**测帮助的那一族** —— `TheHelpCarriesTheNoticesTest` 整类（6 条），
  以及同模块里**其它以帮助文本为主题**的用例（`grep -n 'help' tests/test_92_control_port.py` 逐条看）。
  **行为那 134 条一条不许动**；`Port` / `NOTICE_IDS` / `set_problems` 留着（test_93/97/98/99 在用）。
- `tests/run_all_collect.py`：只改 `test_92_control_port` 那一条（用例数 140 → 新的数、说明里若提到帮助那一族就改掉）。
  窗口冷启预算表只在**启动窗口数变了**时才动（这一票不该变）。
- `tests/test_59_window_wiring.py` 里若有「控制端口那段文字在帮助里」的判据，一并按新形状改指（别删牙齿）。

## 验收

- `mise run pack` 绿；包里两份 README **语言不同**、且都带控制端口的那些 notice；
  `tools/check_portable.py` 与包验收那几族（`test_84*` / `test_15*` / `test_93`）绿；
- `test_82_i18n_catalog` 绿；`test_92` 剩下的行为用例全绿；快档绿（用例数按你删掉的往下走）。
- 收尾跑 `mise run test --tier full`（打包那一半只有全量档覆盖）。

## 边界

- 不碰 `tests/ground_truth.py`、不碰 `.dsh/ground` 那件事（另一票在做）。
- `tests/run_all_collect.py` 里**只**改 test_92 那一条。
- 不许为了变绿改判据语义；换来源要在提交信息里说清「判的还是同一件事」。
