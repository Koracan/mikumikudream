# 01: 判据对着产品的机读出口说话

**What to build:** 算子面那几列（名字 / 路 / 上下文位 / 逐参数的名字、必填、类型、闭集）的**每一处消费**不再从 C++ 源码文本读，而是问这一版产品自己的机读出口 —— 消费就是"拿它去驱动一条入口"：这条入口收哪几个参数、哪几个必填、在哪几条路上、要什么上下文。对账的那一臂仍然读声明表源码，因为"声明 vs 产品报的"这条等号必须两边各读一次（两边都从出口读，等号永远成立、什么都没判），而 `session_values` 与"没有算子面的行"这两格产品报不出来。表内私有列（这一行属于哪一类、有没有算子面、造不造会话、要什么上下文与能力、这一行的面有几条路）只留一份读法，其余几处读法改成用它。改完之后，改这张表的一列只需要改一处读法。

**Blocked by:** None（可以立刻开始）

**Status:** done

- [x] 算子面那几列的**每一处消费**都问机读出口（驱动入口的参数名、必填、路、上下文位）；声明表源码里那段参数文本只剩两处用途，且各自说明为什么只能在声明侧：两向对账的那一臂（`test_124` 的 `face_problems` / `param_ways_problems`）与出口报不出的私有格（`session_values`、"没有算子面的行"）
- [x] 私有列只有一份读法，另三处改用它；并由一条判据钉住「多一份读法就红」
- [x] 判据的结论与改动之前逐字相同（同一次跑里两臂对照，不是与存盘基线比）
- [x] 反证：让机读出口故意少报一格，判据必须红并点名那一格

## Comments

### 做了什么

**1. 算子面那几列：取数口只剩一个。** `tests/api_json_support.py` 加了两个薄函数：
`api_json_payload()`（`mmdm --api-json` 的正文，接在既有的 `api_exit()` 上；出口报的算子表是空的就抛）
与 `operator_face()`（按名字索引一次）。此前这一族各自起 subprocess 的四处（`test_124.api_json`、
`test_126.operators_from_the_exit`、`test_131` 的 `run_cli("--api-json")`、`test_141` 借 `test_132` 的
`api_payload`）全部改成问这一个口。

**消费算子面那几列的地方，全部改问出口**（这是这一票的实际落点）：
* `test_141_the_command_line`：驱动命令行入口的**参数名**（`face_param_names`）与"必填"那一格
  （`face_parameters`）改从出口取；声明表源码里那一段参数文本不再被读，`CONST_TEXT` 也不再从那里 import。
* `test_137`：`required_params_of` 改问出口（"逐参数的必填"是算子面的事实）。
* `test_131`：名字改由 `parse_rows` 交出来（见下）；出口那一份读数走 `api_exit`（顺带一条：这一族从此
  认 `MMDM_EXE`，从前它固定读 `build/mmdm.exe`）。
* `test_126`：`operators_from_the_exit` 改问一个口。
* `test_125_the_readings_are_their_own_operators`：`params_of()` 那一处纯消费（"这条读数要传哪几个参数
  名"，原来用 `re.findall` 在 `row["params"]` 的源码文本上抓）改问 `operator_face()` —— 值怎么填不变，
  四个读数读出来的参数表与改动之前逐字相同（`state`/`evidence`/`appearance` 各 0 个，`digest` 四个）。

**审计：`tests/` 下还有谁在消费 `row["params"]` / `row["facets"]`**（扫描面：
`grep -rn '\["params"\]\|\["facets"\]' tests/*.py`，只列 `parse_rows` 交出来的那些行；其余命中都是
manifest 与 api-json 的正文，不是这张表的行）。逐处判定：

| 处 | 它拿那一格做什么 | 判定 |
| --- | --- | --- |
| `test_124` `face_problems`（无面的行那一臂） | 出口里同名算子的参数表若与这一行相同 ⇒ 它在**冒充**这一行的算子面 | 留：**两向对账**那一臂，一侧是声明、一侧是出口 |
| `test_124` `face_problems`（参数名那一条） | "这条入口报的参数名 == 这一行声明的参数名" | 留：同上，这是本票要保住的那条等号 |
| `test_124` `param_ways_problems` | 名字对齐（前提）+ 逐参数"哪条路会履行它" | 留：一侧声明、一侧出口 |
| `test_124` `two_path_problems` | 逐格的 `spelled` / `session_values` / `required` | 留：`session_values`（交互那条路自己的闭集）与"这一格写出来了没有"**出口里没有**，只能在声明侧读 |
| `test_125` `params_of` | "这条读数要传哪几个参数名"（纯消费） | **改掉**（见上，改问出口） |
| `test_141` 反证臂 3（`faceless["facets"]`） | 造一份"没有算子面的行在出口里冒充成算子面"的假正文 | 留：那是**反证要喂的坏读数**的构造，不是判据的期望值 |
| `test_141` 反证臂 6（`victim["facets"]`） | 把一行声明改成"每个参数只有无头那条路" | 留：反证改的是声明那一侧（出口不动） |
| `test_141` 反证臂 7（`victim["facets"]`） | 找"两条路取值不同"的那一格（`session_values`）再去改出口 | 留：`session_values` 出口里没有 |

审计的结论：声明侧那段参数文本的用途只剩「对账那一臂」「出口报不出的私有格」与「反证的构造」，
**一处也不是"为了知道这条入口收什么"**。

**2. 私有列只剩一份读法。** `tests/test_124` 的 `parse_rows` 是**唯一**的读法（本票没有搬它的位置：
七个模块 import 的就是它）：
* `test_126` 删掉 `FAMILY_TABLE` / `FAMILY_BEGIN` / `FAMILY_END` / `FAMILY_ROW_START` / `FAMILY_ROW` /
  `family_rows` 那一整套（它自己那 5 条正则），改用 `parse_rows`；反证要弄坏一格时用 `declaration_text()`
  交回来的**同一份文本**。
* `test_131` 删掉 `DECLARATION` / `DECLARATION_BEGIN` / `DECLARED_ROW`（8 个空格缩进那条正则），
  `declared_names()` 改成 `[row["name"] for row in parse_rows()]` —— 名字集合与改动之前**逐字相同**
  （24 行，含没有算子面的 `log`）。
* `test_135` 不再定义那份源码的路径（`TABLE`）；`test_137` 与 `test_141_the_sources_say_it` 因此不再
  自己打开这份源码。
* `test_141_the_command_line` 原来在**声明文本**上自己找"没有算子面那一格写的话"（`CONST_TEXT` 那一处
  正则）—— 那是第二份读法，现在由 `parse_rows` 在唯一那一处解符号、交出**那句话本身**（解不出来就红），
  那边的断言保留（它问的仍是"这句话读得出来吗"）。

**3. 两向对账照旧判，并且多了一条真的算子面等号。** `face_problems` 新判"这条算子报的 `ways`"
（`SessionDeclFaceKind::Interactive` ⇒ `["invoke"]`，`TwoWays` ⇒ `["execute", "invoke"]`），新函数
`param_ways_problems` 判**逐参数**那一格（`kWayInvoke`/`kWayExecute`/`kAsAPinOnTheSessionWay` ⇒
`invoke`/`execute`/`invoke`）。改动之前 `ways` 这一列一条判据都没读（`face_kind` 只被拿去做两个符号的
名字比较）；现在"路"这一列是从出口读的，并且与声明里那一格两向对得上。

**4. 「多一份读法就红」：集合判据。** `tests/test_141_the_sources_say_it.py` 新增
`TheDeclarationSourceHasOneReaderTest`（`declaration_readers` / `reader_problems`）：扫描 `tests/` 下面
**每一个** .py，判"谁带着 `src/session/session_decls.cpp` 这份源码的路径"（`ast` 读字符串常量，docstring
不算 —— 谈论它不等于读它）。两向：白名单里只有 `test_124_session_actions_are_operators`，多一个点名多
那一个（带行号），少一个点名"登记为唯一读者的那个不再读它"，一个都没有也是红（空集什么都没判）。
针本身取自那一处读法的路径（`os.path.basename(TABLE)`），所以判据模块自己不带着一条通往那份源码的路径
—— 否则它自己就是第二个读者。

### 反证（都真的跑了）

**A. 机读出口少报一格**（`test_141_the_command_line ... .test_an_exit_that_under_reports_one_cell_is_named_cell_by_cell`，
喂的是同一份正文的副本，产品不动）：

```
[T124-under] the exit dropped the parameter preview of digest: the operator digest does not carry its
  row's parameters (['scope', 'frame', 'start_frame'] vs ['scope', 'frame', 'start_frame', 'preview'])
[T124-under] the exit dropped the session bit of evidence: the operator evidence reports the context
  requirements ['window']; its row declares Session (which means ['session', 'window'])
[T124-under] the exit dropped the operator state: the row state declares the operator face state and the
  registry does not have it
```

三条都红、都点名了**哪一行、哪一格**（缺的那个参数名 / 缺的那一位上下文 / 缺的那条算子）；三条正控
（这一跑自己那份正文）都是空问题清单。

**B. 多一份读法**（同一个 `reader_problems`，喂一份多出一个读者的扫描面）：

```
the control arm: {"test_124_session_actions_are_operators": [71]}
second reader: ['test_999_a_second_reader reads session_decls.cpp (line(s) 1): the columns of that table
  have exactly one reader (test_124_session_actions_are_operators) -- a second reading of that text is
  how one column becomes two']
one reader stops reading: ['test_124_session_actions_are_operators is registered as the one reader of
  session_decls.cpp and carries no path to it any more (the table moved, or that reader was renamed)',
  'not one module of this criterion half reads session_decls.cpp: this criterion judged an empty set']
```

另有一条盲区臂：一份只在 docstring 里提到这份文件的模块**不算**读者（否则"谈论"与"读"分不开）。

### 两臂对照（同一次工作里跑的两次，不是与存盘基线比）

* 改之前（`build/test-results/20261018T060345Z-pattern-j5.txt`）：`cases=264 passed=264 failed=0
  errored=0 skipped=0 unknown=0 => green`
* 改之后（`build/test-results/20261018T061245Z-pattern-j5.txt`）：`cases=270 passed=270 failed=0
  errored=0 skipped=0 unknown=0 => green`
* `mise run readings -- compare` 那两臂：264 条逐个判决没变（同一份 exe-sha256），多出来的只有 6 条新用例
  （`only in b`：本文这一票加的那两条对账用例 + 集合判据那四条），`0 case(s) only in a`。没有一条断言
  被删掉：`test_126` 里那条"账行正文找 `app-session ` 前缀"的断言原样在（票 03 的事）。

**整档验收（第一笔）**：`mise run test --no-build -j 5` → `build/test-results/20261018T061803Z-fast-j5.txt`，
`cases=2852 passed=2852 failed=0 errored=0 skipped=0 unknown=0 => green`（全量档没跑）。

**第二笔（复核回来之后，同一批用例一条没增减）**：窄跑
`test_125*.py|test_141*.py|test_124*.py|test_122*.py|test_126*.py|test_131*.py|test_135*.py|test_137*.py`
→ `build/test-results/20261018T062421Z-pattern-j5.txt`，
`cases=270 passed=270 failed=0 errored=0 skipped=0 unknown=0 => green`；整档
`mise run test --no-build -j 5` → `build/test-results/20261018T062903Z-fast-j5.txt`，
`cases=2852 passed=2852 failed=0 errored=0 skipped=0 unknown=0 => green`。

### 按纪律做的判断（要技术负责人过目）

1. **参数表：消费那一侧全问出口，声明侧那一段只留"对账那一臂"。**（票面 "What to build" 与第一格说的就是
   这一件事。）出口与出口对账是同一份读数的自我等号（两边都从一个地方读出来，那条等号永远成立、什么都没
   判），而且出口**不分路**报 `session_values`（交互那条路自己的闭集），删掉声明侧那一段解析就等于删掉"一个
   名字两条路的行必须逐格写出两条路各一份取值"那条断言 —— 票面第 6 条不许删断言。所以落点在**消费**那一侧：
   驱动入口的参数名、必填、路、上下文位全部问出口（含 `test_125` 的 `params_of`），`parse_rows` 只交出声明
   那一侧，等号两边各是一次读。要"连声明侧也不解析参数组"，得连票 08 那条"逐格写出来"的判据一起删，
   我建议另开一条票。
2. **集合判据放在快档**（`test_141_the_sources_say_it`，它本来就是"读源码的结构判据"那一家）。它判的是
   `tests/`（判据半边），按本仓的分类习惯这种判据归**自检档**（`SELF_TEST_ONLY`）；但那要改
   `tests/run_all_collect.py`（runner 的一份），按纪律得跑整族假仓库，这一票不值得在这个提交里做。
   要搬的话：加 `# SELF-TEST-MODULE:` 标记 + 一条 `SELF_TEST_ONLY` 登记，把它整类搬进新模块。
3. **C++ 器械 `tests/test_32_invoke_identity.cpp` 不动**：它读的是产品里的 `mmdm::SessionDecl` 结构体
   本身（`for (const mmdm::SessionDecl& row : mmdm::session_decls())` + `row.face_note.empty()`），不是
   这份源码文本 —— 那是**被测对象自己**的声明（链接进来的那个值），判据问的就是产品，不是它的一份抄写，
   所以它不是"第二份读法"，也不在这一条集合判据的射程里（那一条管的是 `.cpp` 这份**文本**）。
4. `face_note` 这一格的**取值**含义强化了：`parse_rows` 现在交出的始终是**那句话本身**（符号由唯一那一处
   解），所以"符号在、正文空"这种坏法从"读不出来"变成"红"。两个键名与语义没变（空 = 有算子面）。
5. `parse_rows` 多了一条跳行守卫：读出来的行数必须等于表里 `SessionDeclKind::` 的个数，否则红并说"解析器
   在跳行"（票面第 3 条）。
6. `face_problems(rows, payload, operators_seen=None)` 那个两向参数今天**没有调用点**（`test_141` 只传两格）。
   那不是这一票的射程，我没动；会话这一族的"名字两向"由 `test_122` 的 `product_declarers()`（名字集合）
   判着。相邻缺陷，登记在这里不修。
7. 另一处相邻事实（不修）：`dump_bones` 那一行的参数表在命令行那一侧还有一份声明，安装期的 `same_params`
   要求两半逐格相同 —— 按"一处事实一处来源"，那一份也是一个该收掉的第二处。
8. **复核回来的两笔**：① `test_125` 的 `params_of` 那一处纯消费改问出口（审计表在"做了什么"那一节，
   `tests/` 下其余每一处消费 `row["params"]` / `row["facets"]` 的地方都逐处给了"为什么必须留在声明侧"）；
   ② 票面 "What to build" 与第一格按**实际做到的事**重写了一遍：原来那句"每一处读法都问机读出口"比做到的
   事说得强（声明侧那一段还在，只是不再有人拿它去驱动入口）。一条打了勾却说大话的框比一条精确的框坏 ——
   下一个读这张票的人应当一眼看出"参数表这一格为什么还读源码"。
