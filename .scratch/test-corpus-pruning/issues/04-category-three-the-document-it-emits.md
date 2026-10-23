# 04: 类目三之一：产品自己吐出的那份文档（含随包文本）

**What to build:** 产品有一条命令吐出 API 文档，随包还带几份文本。今天判的是"十节按这个顺序""版本字面量恰好出现一次""没有机器路径也没有日期""每个指针都落在标题上"，以及随包文本"哪一段怎么写"，且同一件事按"每份文档各写一遍"抄了三遍。删掉这些；留下"这条命令吐出它""这一份进了便携包的清单并带着自己的 sha256"。

"随包文本怎么写"那半本来在格式与分发那一票里，挪到这里一起做：同一句判法不该分两处判。

**Blocked by:** 02.

**Status:** done

- [x] 逐节 / 逐句 / 逐指针的结构 pin 消失；同一件判断在每份文档上各写一遍的那一族收成一条
- [x] 随包文本的"某一段怎么写"消失，只剩"这一份该在包里、它在、它的 sha256 被记账"
- [x] "吐出它 / 它进了包 / 它的 sha256 被记账"这三件事实仍有判据，且能红
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档绿，贴一次读数路径

## Comments

落账：分支 `pr/prune-04` 提交 `991f5999`，已合入 main（合并提交 `6c7cdf27`）。快档 3244 → 3145 例 / 221 → 219 模块（本票削掉 8 个模块里的 139 条，整份删 `test_84_skill_pointers` / `test_84_prose_sources`）；全量档窄跑 `test_84b_packaged_api_doc|test_15_packaged_acceptance_extended` 53 例绿。

### 04 实施完成：那三份文档只剩三件事实

分支 `pr/prune-04`（基于 main `13e5a7d8`），本票一个提交。

**三件事实各一条判据，只判一处**：`tests/test_84b_packaged_api_doc.py` 的 `TheShippedDocumentsTest`
对 API 文档 / 技能 / 控制端口文档这三份循环判一次（`DOCUMENTS` 那张表）：

| 事实 | 判据 | 判什么 |
|---|---|---|
| 一、这条命令吐出了它 | `test_each_document_is_the_one_this_packing_run_rendered` | 在包内暂存树里、非空、逐字节就是包内那个二进制 `--api-json` 渲染出来的那一份 |
| 二、它进了包内清单 | `test_each_document_is_listed_in_the_package_manifest` | `manifest.json` 的 `files` 与 `text_files` 两处都点得到它 |
| 三、它的 sha256 被记账 | `test_each_document_s_digest_is_the_bytes_on_disk` | 清单里那个摘要 == 盘上那份字节的 sha256 |

**收拢的那一族**：原来 `test_84b` 里有四份"它在清单里 + 摘要对不对"（catalog / API 文档 / 技能 /
控制端口文档各一份）、四份"部署白名单与包内文本双向对账"、三份"盒内那份文档就是出口渲染的那一份"、
三份行尾规则、三份"没有日期也没有机器路径"；`test_15` 里还有第四份"包内文档就是那个二进制渲染的"
（连逐节、逐参数的名单）与它的两条反证。现在这一族是一张 `DOCUMENTS` 表 + 三条判据，判那句事实只判一处。
逐节 / 逐句 / 逐指针的那半直接不要了（版本字面量、日期与机器路径、只许 LF、参数表逐格、
十节次序、指针落标题、围栏块由哪一节声明）。

**去哪了（不是变哑）**："文档 == 出口"的对账仍在，但它在**打包器自己的判定**里：
`tools/check_portable.py` 的 `check_tree` 走 `check_api_doc` / `check_skill_doc` /
`check_control_port_doc` / `check_text_files` / `check_required`，不合格的包打不出来（`mise run pack`）。
测试不再抄第二遍；这也是"一份文档换一种写法是合法改动"的落点。

**分模块条数（删前 → 删后）**

| 模块 | 前 | 后 | 档 |
|---|---|---|---|
| `test_84_api_json_documents` | 51 | 8 | 快（只剩 i18n 目录那一组） |
| `test_84_skill_pointers` | 20 | 0（整份删） | 快 |
| `test_84_prose_sources` | 18 | 0（整份删） | 快 |
| `test_84_api_json_exit` | 40 | 37 | 快 |
| `test_108_…an_ordinary_answer_carries` | 8 | 3 | 快 |
| `test_118_…say_which_copy` | 14 | 4 | 快 |
| `test_84b_packaged_api_doc` | 56 | 23 | 全量 |
| `test_15_packaged_acceptance_extended` | 37 | 30 | 全量 |
| 合计 | 244 | 105 | −139 |

快档读数：`20261023T121027Z-fast-j8` → `verdict = green`，`collected = 3145 cases (tier=fast; 219 modules)`
（基线 3244 / 221，差 −99 / −2，与本票在快档那六个模块里删掉的 43+20+18+3+5+10 逐字相同）。

**三条注入（坏法只落在副本上）**：把那一趟的包内暂存树各复制一份（连它旁边那份 `.gitattributes`），
每份只坏一处，然后用 `MMDM_TEST_PACKAGE_ZIP` / `MMDM_TEST_PACKAGE_STAGE` 的交接把它喂给同一个模块。

- 一（让这一趟写出来的不再是那份东西：把 `docs/PYTHON-API.md` 截成 120 字节，清单记账跟着它走）
  `[FAIL] emitted: docs/PYTHON-API.md is not the one that exit rendered (120 characters on disk, 68946 rendered, first difference at character 121)`
- 二（删掉清单里那一条）`[FAIL] listed: the manifest in the package has no docs/PYTHON-API.md, so nothing accounts for those bytes`
  / `[FAIL] listed: docs/PYTHON-API.md is not in the text_files section of the manifest`
- 三（把盘上那份字节改一个字节）`[FAIL] digest: docs/CONTROL-PORT.md: the manifest records dd896e87…f9c and the bytes on disk are 137740d0…656`
- 干净那份副本：23/23 绿（"the untouched package tree has to turn green" 也在里面）。

**docstring 行**（削过的模块都留了一行，整份删的两个不写）：见 `test_84b_packaged_api_doc.py`、
`test_84_api_json_documents.py`、`test_84_api_json_exit.py`、`test_108_…`、`test_118_…`、
`test_15_packaged_acceptance_extended.py` 各自的模块 docstring（原来判什么 / 为什么删 / 什么条件下该重新立）。

**给票 13 的执行者一句**：包内那三份文档的"这一份该在包里、它在、它的 sha256 被记账"已经由
`test_84b_packaged_api_doc` 的 `TheShippedDocumentsTest` 判一处；13 不要再判同一句（也不必再判
"文档哪一段怎么写"——那是本票删掉的那一半）。13 这一域留的是清单 / sha256 / 白名单两向 / 包内可运行性
与许可证，以及 README 那份随包文本自身的事实。

**判不准的地方**

1. 内部算子那份文档（`tests/test_182_the_internal_operator_list_ships.py`）是**第四份**"包内副本在不在、
   摘要对不对"，本票没有动它：它那一族与"哪些算子是内部的"这件产品面缠在一起，判到哪一半为止要人来定。
   若按本票口径收拢，它的 `TheCounterProofTest` 里那两条（`test_one_changed_byte_in_the_packaged_copy…` /
   `test_the_packaged_copy_missing…`）应并进上面那三条。
2. `tests/test_06_portable_package.py` 的 README 判据（`test_the_user_readme_is_present` 的那五个 needle、
   `test_proof_7_deleting_a_line_from_the_readme_walkthrough…`）读的是"随包文本哪一段怎么写"，
   但它在票 13 的便携包验收域里，本票没有动：13 若按同一口径走，这两条该删（README 只留"它在包里"）。
3. `test_108` / `test_118` 剩下的那七条判的是"文档里那段示例在一个真会话上跑通、读到的就是这一格的
   读数"——那是产品行为，不是措辞，所以留下；它们仍然从文档里取那段示例，文档改了示例它们跟着改。
