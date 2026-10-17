# 03 票 01 删掉那条判据之后，几处「指着它」的文字成了假话（src/ 一句 + 生成物 + docs/tools）

## 为什么（票 01 如实记下的欠账）

票 01 删掉了三条「仓库那份 == 采集现场那份」的比对（现场不存在了，它们永远比不出东西）。
其中一条被**别的文件里的文字点名**，于是那些文字现在说的是假话。假话比缺话更坏：下一个人会照它去找一条不存在的判据。

## 要做的

1. **`src/fixtures/fixtures_operator.cpp:550`**：那句「tests/test_fixture_channel_discipline.py 里有一条断言直接拿这两份真值文件与仓库样机逐字节比」
   —— 那条断言已经不存在了。改成**实话**：说清同一件事现在由谁判（`tests/test_28_clean_ik_truth_ingest.py` 的 `FullTruthPinTest`：
   读 `assets/oracle/<run>/provenance.json` 里采集当时记下的 `motion.sha256`，正控 + 翻一位红），或者如果那里本来就不需要提判据，就删掉那半句。
2. **`assets/fixtures/README.md` 是生成物**（`tests/test_02_fixtures.py` 断言「提交的字节 == 生成的字节」）⇒ 改完 `src/` 必须**重新生成**，
   不许手改生成物。**注意那个生成器会顺手重写 9 份冻结的 `.vmd`**（上一轮 ★ 清理时踩过）—— 生成完把那些 `.vmd` 还原回提交里的字节。
3. `src/` 下的字符串字面量若有 CJK：`tools/check_cjk_literals.py` 是**两个方向**的判据（未登记的红、登记了却不再匹配的也红）⇒
   照 `tools/cjk_literal_allowlist.jsonl` 的规则同步（这一票很可能不需要动它，先跑一遍看）。
4. `tools/dsh_root.py` 的表格/契约里点着被删的那半（`:15` 的 consumer 行、`:21` 的 `GroundTruthBroken`/`GroundTruthUnavailable`）—— 改成实话。
   **`SUB_GROUND` / `$MMDM_GROUND_DIR` 本身留着**（实现还在、还有消费者），只改**说它是什么**的文字。
5. `docs/agents/test-disciplines.md:25/41/42` 与 `docs/agents/dsh-layout.md:11/25` 里同源的几处一起改（docs 保持极简，不记历史）。

## 验收

`test_02_fixtures.py` 绿（生成物 == 提交物）、`test_02_dsh_root.py` 绿、`test_82_i18n_catalog`/CJK 那两条绿、快档绿；
`git diff` 里**不该出现**那 9 份 `.vmd` 的改动。


6. **票 02 留下的死代码 / 重复文字**（技术负责人裁决，一并做掉）：
   `src/gui/control_port.{h,cpp}` 里的 `control_port_notices()` + `ControlPortNotice` + 它读的那张 `kNotices` 表 ——
   删掉帮助那一段之后它们**没有读者**了，而且那三句英文与 `i18n/catalog.tsv` 的 en 列是**同一件事的两份**、
   没有任何判据再比对它们（这正是「搬进目录」要消灭的东西）。**先 grep 证明没有读者再删**。
   一并删掉两个同样没有读者的导出：`control_port_request_fields()` / `control_port_response_fields()`。
   **保留** `request_fields()`（端口自己的校验在用，`control_port.cpp:814/821`）与 `response_fields()`
   （响应契约的唯一一份声明；若确认它也没有读者，就在提交信息里写清「单份契约、故意留着」，不要删掉唯一一份声明）。
   判据：`test_92` 行为那 134 条、`test_93`、`test_15`、`test_84b` 必须照样绿；`--port`/`--no-port` 两行仍在 `--help` 里。

## 边界

只改**文字**（注释 / 文档 / 生成物的源），不改任何判据的语义、不改 `dsh_root` 的行为。
