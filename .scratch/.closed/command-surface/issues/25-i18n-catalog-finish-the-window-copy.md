# 25 — 语言目录收尾：把窗口控件文案搬进目录，把 app_actions() 那两列死数据处置掉

**Status:** ready-for-agent
**Blocked by:** 无（票 13 的机制已合入；票 23 的整树判据已合入并**正在钉着这一类**）
**来源:** 票 20 的登记 + 票 23 的 %%BT%%gui-widget-copy%%BT%% 类（%%BT%%Blocked by 13,20,21,22%%BT%% 三张票合入后唯一剩下的界面文本）

## 现象：%%BT%%src/%%BT%% 里还剩 49 处中日韩字面量，全是窗口控件文案

票 23 的整树判据（%%BT%%tools/check_cjk_literals.py%%BT%% + %%BT%%tools/cjk_literal_allowlist.jsonl%%BT%%）现在把 %%BT%%src/%%BT%% 下每一处中日韩字面量都钉住了，其中**单独一类** %%BT%%gui-widget-copy%%BT%%：

| 落点 | 条数 | 是什么 |
|---|---|---|
| %%BT%%src/gui/file_dialogs.cpp%%BT%% | 14 | %%BT%%QFileDialog%%BT%% 的标题 / 文件类型过滤器 / 默认文件名（%%BT%%未命名.project.json%%BT%%、%%BT%%未命名_baked.vmd%%BT%%） |
| %%BT%%src/gui/app_session.cpp:239-272%%BT%% | 35 | %%BT%%app_actions()%%BT%% 那张表的 %%BT%%label%%BT%% / %%BT%%what%%BT%% 两列 —— **死数据**：真正的显示文本早已走 %%BT%%i18n::action_label()%%BT%% / %%BT%%i18n::action_tip()%%BT%%（%%BT%%shell.cpp:405/451%%BT%%） |

合计 47 条清单条目 / 49 次命中。

## 为什么这是一张独立的票

它们**既不是数据、也不是接口文本**：不是数据（改了不碰产物字节），也不是接口文本（不是诊断/报告/协议/帮助）。它们是**窗口控件文案** —— 票 13 那条语言目录机制的地盘。票 23 把这一类登记成"应当变空的一类"，双向对它同样生效（翻一条 ⇒ %%BT%%[EMPTY]%%BT%% 红），所以**现在有一个机械保证在等着这件事做完**：做完之后这一类要从清单里**删掉**（不是标成已豁免），否则判据会红。

## 要做的事

1. **那 14 条搬进语言目录**：按票 13 既有机制（%%BT%%i18n/catalog.tsv%%BT%% + %%BT%%tr(key)%%BT%%）给对话框标题、过滤器、默认文件名各一个键，%%BT%%file_dialogs.cpp%%BT%% 改成查目录。**默认文件名**要不要进目录是个判断：它在"另存为"里是预填文本、用户可改，按本仓口径算窗口文案 ⇒ 进目录（写清理由；若判断为"不是给人看的文案"，就在票面 Comments 里写明并把它挪出这一类）。
2. **那 35 条死数据处置掉**（二选一，写清理由）：
   - **删掉** %%BT%%label%%BT%% / %%BT%%what%%BT%% 两列（若确实无人读），或
   - 让它们**真的成为显示来源**（即 %%BT%%i18n::action_label()%%BT%% 从这张表读，而不是另有一份）。
   用户裁定：**不许留"看起来是文案、其实没人读"的第三态。**
3. **把 %%BT%%gui-widget-copy%%BT%% 这一类从 %%BT%%cjk_literal_allowlist.jsonl%%BT%% 里删干净**，并让票 23 的常驻用例 %%BT%%test_the_window_widget_copy_is_its_own_kind_and_goes_empty_with_ticket_13%%BT%% 随之**改成"这一类已经不存在"**（那条用例现在每次都在验"它还在、且要变空"）。
4. 票 23 登记的一处**同源遗漏**：%%BT%%scripts/h2_compare.py:728%%BT%% 的 %%BT%%--window%%BT%% argparse 帮助里还有一句中文。%%BT%%scripts/%%BT%% 不在票 23 判据的射程（票面口径是 src 下 C++ 源与头文件），但它是**接口文本**（帮助），按本 epic 的口径该是英文 ⇒ 本票一起改掉，并把判据的射程扩到 %%BT%%scripts/%%BT%%（或明确写清为什么 %%BT%%scripts/%%BT%% 继续豁免）。

## 硬要求

1. **判据要跟着动**：%%BT%%tools/check_cjk_literals.py%%BT%% 跑出来必须是 %%BT%%[OK] ... 593 - 47 = 546 条清单条目%%BT%%（数字以实测为准），且**这一类消失**（不是空着一条）。
2. **反证**：① 把那 14 条里任意一条改回源码字面量 ⇒ 判据红并点名；② 把 %%BT%%label%%BT%% 列删掉/接上显示来源之后，**窗口那条显示文本的判据仍然绿**（证明显示没丢）；③ %%BT%%test_the_window_widget_copy_is_its_own_kind_and_goes_empty_with_ticket_13%%BT%% 改成"这一类不存在"之后，往清单里**加回**一条同 kind 的条目 ⇒ 红。
3. 两档全绿、0 跳过；用例数在当时的基线上（票 14 还在改 tests/ 的断言消息，基线以你开工时的 master 为准）。
4. 不碰 %%BT%%tests/run_all.py%%BT%% 三张名单、%%BT%%mise*%%BT%%、%%BT%%.scratch/%%BT%%（除了本票的 Comments）。
