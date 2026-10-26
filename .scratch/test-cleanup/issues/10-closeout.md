# 10: 收尾：§0.3 的全部已清，三档绿

**What to build:** 记录 01-21c 的合并、最终三档读数、与基线的对照、仍按设计不判的边界，以及工作树清理。不再改判据。

**Status:** done
**Type:** closeout

## 范围

- `docs/agents/test-disciplines.md` §0.3：样张 01-09，加上剩余审计 12-18 与抽读 19/21a-c。
- 自检档只按主题移档（票 17），不清理它的判据；C++ 见证只做了 18 的诊断，未改产品常量。
- 未动 `src/`、未新增产品开关、未新增测试文件；删掉的模块/用例在各票的 `## Readings` 里逐条写了覆盖损失与重新立的条件。

## 最终读数（同一棵树、同一份 exe，dirty=no）

- 快档：`20261026T161221Z-fast-j8` @ `0c7622b4`，cases=1649 passed=1649 failed=0 errored=0 skipped=0 unknown=0 => green，203.0s，`-j 8`。
- 全量档：`20261026T161853Z-full-j8` @ `0c7622b4`，cases=1827 passed=1827 failed=0 errored=0 skipped=0 unknown=0 => green，299.0s，`-j 8`；便携构建与打包前置 rc=0。
- 自检档：`20261026T162104Z-self-test-j8` @ `0c7622b4`，cases=393 passed=393 failed=0 errored=0 skipped=0 unknown=0 => green，117.7s，`-j 8`。
- 三档合计 3869 条，无失败、无错误、无跳过、无 unknown。

## 与基线对照

基线：`20261026T124459Z-fast-j10` @ `4d7e8def`，cases=1722 passed=1722 => green。
`mise run readings -- compare`：

- 快档 cases 1722 -> 1649（passed 同步；fail/error/skip/unknown 都是 0）。
- 1633 条用例逐字相同；89 条只在基线、16 条只在这次。
- 67 条随票 17 移到自检档（快档不再收，fast --list 的 not-run 格子点名 43 个自检模块）；其余差异是删掉的重复/自证用例与改名（test_123 的交换反证、test_126 的 2 条账本行、test_210 的 2 条状态行、test_77_audit_text 整份、test_73 并掉的 1 条等），没有产品行为覆盖被静默丢掉。
- 模块级显式变化：`test_02_dsh_root` / `test_02_fixture_provenance_pins` / `test_02_fixtures` / `test_02_python_embed` / `test_02_python_pin` / `test_02_vendor_verify` 移出自检档；`test_05_physics` 12 -> 13（新增两臂重力/镜面关系，删掉实测半周期带）。
- 票 17 的档位账：fast 1715/240 -> 1648/227（-67/-13）；full 1893/258 -> 1826/245；self-test 326/30 -> 393/43（+67/+13）。最终读数在这个基础上随抽读/删除再少几条。

## 这一波关掉的票

| 票 | 内容 | 关键读数 |
|---|---|---|
| 11 | `tests/bone_overlay_pixels.py` 的临时脚本摘要登记进 sha256 guard | 8/8 绿 |
| 12 | 状态表/读数/帮助：删格序、清单数、器械自检，改手抄 per_reading 与 data 计数 | 70/70 绿 |
| 13 | 账本/帮助剩余：删 help 两向、words、整行形状与三模块死代码 | 74/74 绿 |
| 14 | 文本/i18n：删 77_audit_text 整份与各处措辞，test_82/test_64 改同一跑对账 | 126/126 + 48/48 绿 |
| 15a/b/c | §5.2 的散文 needle：三批共删 53 处、改写 9 处 | 187 / 108 / 135 绿 |
| 16 | §7 golden：起始帧、反弹、镜面、重锚、半周期改成规范/两臂关系或删 | 36/36 绿 |
| 17 | §10 移档：13 个机器半模块到自检档；test_101 本来就在 full | self-test 78/78 绿 |
| 18 | test_160/194 见证：前提纠错，test_194 默认 zoom 改成同跑两臂 | 34/34 绿 |
| 19 | §8 抽读 40/207，出 30 条候选 | 研究票 |
| 20 | 删 `capped` / `the_two_faces...` / test_62 的 actions 家族与死 import | 33/33 绿 |
| 21a/b/c | 抽读的 30 条：判据措辞、手抄名单、实测带、窗口/会话/控制口 | 97 / 30 / 92+139 绿 |

收尾补的文档/注释提交：`c19117d3`（test_140 物理步长豁免）、`14bda310`（窗口预算理由）、`a7173563`（sha256 登记）、`38f46903`（dt 事实修正）、`e61c6937`（票 07 四份拷贝）、`0b007756`（benchmark 头注释）、`0453604`（test_160 pixel 注释）。

## 仍按设计不判 / 不做的边界

- `tests/*.cpp` 测试见证、fixture 生成器、自检档的 §0.3 本体：原审计就列为不入镜；票 18 只诊断，没改 `src/` 常量。
- §8 的 207 个"留"是形状清单 + 族理由的裁决；本波抽读 40 个复核，未发现需要推翻整族的证据。不是逐条行读，这是审计方法的边界，不是未执行的候选清单。
- `test_02_python_home` 在树上不存在（票 17 的 Files 笔误）；最接近的 `test_01_python_home` 判便携包产品读数，按主题留快档。
- `test_101` 的 220 s 忙等本来就在 `FULL_TIER_ONLY`，没有重复移档。
- 票 21b 的 test_72 2D 上界、test_73 静置残差不 ratchet、test_10 的 0.5/90 地板：都在票面写了为什么今天只能到这里，产品给出残差/入口格后再收紧。

## 清理

- 票 11-21c 的工作树与分支在收尾时删除；主检出只剩 main 与其它会话的 t01-t07/cjk 工作树。
- 主检出最终 head：收尾提交之后见 `git log -1`；三档读数在 `0c7622b4` 上。
