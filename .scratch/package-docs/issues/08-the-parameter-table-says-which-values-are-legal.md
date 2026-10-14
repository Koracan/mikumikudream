# 08: 参数表补上取值那一栏

**What to build:** 机读出口早就在给参数声明合法取值（今天五个参数有闭集：姿态分量七个、预览两个、摘要作用域三个、摘要那一份预览三个、导出格式两个），而包内那份文档的参数表一格都没写过它 —— 读的人拿到一句一个名字都没写的 help，只能试错。这一票把**取值那一栏**补回参数表（位置紧挨类型那一栏：两栏一起回答"这个参数收什么"）：那一栏逐格来自出口声明的取值、顺序相同；没声明闭集的参数写散文源里那一句（那句"任意值"从生成器搬进散文源，成为它的一部分）。渲染器**不替任何类型推断取值**：开关那十一条参数那一栏就照"任意值"那一句读，与类型那一栏一起读。

**Blocked by:** 07

**Status:** landed（落地：main `d0b07e3c`，集成后 main = `f77ac1c0`，一笔 —— 分支 `docs/08-the-parameter-table-says-which-values-are-legal`；实施读数见文末 ## Comments。**包内文档的文本形状变了（参数表多一栏）**，其余产物字节零变化）。tech lead 复核——按**分节**读（不按行名）把 **189 行可见参数**逐行与出口那一格比：只有 `physics_probe --bones` 那一对重复行是「两行」（既有事实，见票 03），其余逐行**名字与顺序全同**；五个闭集的名字与顺序逐名逐序相同；11 条开关参数那一栏一律读作那句「任意值」；反证我另跑过两条（出口去掉 `rw` ⇒ 点名 `edit_pose --component`；整栏删掉 ⇒ 188 条判词）；SKILL 的字节一个没动。集成：[RUN] tier=full jobs=8 elapsed=506.2s cases=3022 pass=3022 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125508Z-full-j8.txt`，`[STAGE] name=package ran=1 rc=0`）、[RUN] tier=self-test jobs=8 elapsed=95.5s cases=260 pass=260 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125745Z-self-test-j8.txt`）。

## 验收清单

- [x] 参数表五栏：`parameter / required / type / values / help`，取值栏紧挨类型栏
- [x] 出口声明了闭集的每一个参数在那一栏逐个列出，名字与顺序与出口相同
- [x] 没声明闭集的参数那一栏是散文源里那一句，而且那一句只住一处
- [x] 渲染器不从类型名字推断取值（开关那十一条参数那一栏保持"任意值"那一句）
- [x] 双向判据：出口报了闭集而文档那一栏不一致 ⇒ 红并点名哪个算子哪个参数；文档那一栏列了出口没报的名字 ⇒ 也红
- [x] 反证：把某个参数那一栏的名字改掉或删掉 ⇒ 红并点名那一条
- [x] 包内那份文档的字节判据按新形状重锚，并保留它的反证臂（把那一栏从文档里删掉仍红）
- [x] 同一出口渲染两次逐字节相同、恒 LF、没有时间戳与绝对路径
- [x] 产物语义：只有那份随包文档变了，其余产物字节零变化

## Comments

**2026-10-14 落地。** 改了三样：渲染器 `tools/api_doc.py`（参数表从四栏变五栏，多出**取值那一栏**，紧挨类型那一栏）、两份判据（`tests/test_84_api_json_exit.py` 与 `tests/test_84b_packaged_api_doc.py`）、以及本票面。**散文源 `tools/api_doc_prose.md` 一个字节都没动**：票 07 已经把那句 `<!-- values/open: (any value) -->` 放进了它，这一票是那句话的第一个读者。

### 取值那一栏的形状（渲染侧）

- 那一格由 `param_values_cell(param, prose)` 一个人算出来：出口的 `values` 非空 ⇒ `API_DOC_VALUES_SEPARATOR`（`", "`）把那些名字**照出口的顺序**连起来；空 ⇒ `open_values_sentence(prose)` 读散文源那一行。
- 渲染器里没有**任何**取值名字：`param_values_cell` 与判据那一边（`_param_values_problems`）读的是**同一个函数**，所以"渲染器悄悄替某个类型推断取值"在这里不可能发生 —— 开关那 11 条参数（`abc_selftest --flip-winding`、`bake --physics`、`bake --stamp`、`collapse --pmx_ik_fold`、`eval_probe --corrupt_rest`、`internal_ik --pmx_ik`、`physics_probe --corrupt_rest`、`physics_probe --corrupt_nan`、`report --require-h2`、`report --absolute-speed`、`report --stamp`）那一栏读到的就是那句"任意值"，与它们 type 那一栏的 `switch` 并排读。
- 那句人话**只住一处**：`open_values_sentence` 走 `held_sentence(HELD_OPEN_VALUES_KEY, prose)`，散文源里那一行只出现一次，渲染器源码里 grep 不到那句话的文字（`test_the_open_values_sentence_lives_in_exactly_one_place` 两条一起判）。
- `prose` 那一份**跟着这一趟渲染读的那一份走**（`doc_lines` → `_expand` → `_marker_lines` → `_operator_section_lines`）：判据拿"给定散文"渲染时，那一格读的也是给定那一份（反证不必去改磁盘上那份散文）。

### 判据（双向，读法住 `api_doc.py`）

- `api_doc_sections` 每个参数读成三格（required / type / **取值那一栏的原文**），那一格整格比 —— "这一格少了"与"这一格写着别的名字"于是不是同一件事。
- `_param_values_problems(op, param, declared, expected, cell)` 两个方向都判，两条都点名**哪个算子的哪个参数**，且期望与实际都打出来：
  - `param-values-drift`：出口声明了闭集而那一栏与它不一致（少一个名字 / 换一个名字 / 顺序不同 / 那一栏整个不在），或者出口没声明闭集而那一栏不是散文源里那一句；
  - `param-values-extra`：那一栏列了出口没报的名字（闭集里没有的，或出口整个没声明闭集）。
- 一条**形状**上的最小补丁：`_rows_of` 除那几个字面量之外，还按形状认一次分隔行（`_is_rule_row`，每一格只有横线）。理由就是本票那条反证 —— 把某一栏整栏删掉之后，分隔行不再是渲染器写的那一串，不认它就会被读成一条数据行（`--` 开头），判词里于是多出一堆读表头读出来的噪声。这一条票面没写，是那条反证逼出来的。

### 读数（全部来自真跑）

```
$ mise run build; echo rc=$?
[INFO] configure D:\Koracan\source\cpp\mmdm-wt\pkgdocs -> D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build
[INFO] build
[OK] D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\mmdm.exe
rc=0

$ python .dsh/tmp/accept_a.py                       # 同一份出口渲染两次 + 恒 LF + 无时间戳/绝对路径
run 1 sha256: 18164bbbbf1a69f400fc20fc62b78276e8e7e91b6f7ebe33dcaafc86d47a10d3 54469 bytes
run 2 sha256: 18164bbbbf1a69f400fc20fc62b78276e8e7e91b6f7ebe33dcaafc86d47a10d3 54469 bytes
byte identical: True | lines: 812
CR bytes: 0 | BOM: False
machine path needles (10) found in the document: []
date / time-of-day hits: []
api_doc_problems: []

$ python .dsh/tmp/accept_b.py                       # 五个闭集：出口与文档逐名逐序
the exit declares 5 closed sets:
   digest --scope = ['edit_data', 'viewport_batch', 'frame']
   digest --preview = ['export', 'real-time', 'None']
   dump_bones --format = ['json', 'csv']
   edit_pose --component = ['px', 'py', 'pz', 'rx', 'ry', 'rz', 'rw']
   set_preview --name = ['export', 'real-time']
the document shows 5 closed sets:
   digest --scope = ['edit_data', 'viewport_batch', 'frame']
   digest --preview = ['export', 'real-time', 'None']
   dump_bones --format = ['json', 'csv']
   edit_pose --component = ['px', 'py', 'pz', 'rx', 'ry', 'rz', 'rw']
   set_preview --name = ['export', 'real-time']
every name and its order identical, both ways: True
document side extras (in the document, not the exit): []
exit side missing (in the exit, not the document): []

$ sed -n '/| --component |/p;/| --physics |/p' .dsh/tmp/rendered-api-doc.md   # 两条读法各一条原文
| --physics | no | switch | (any value) | on (default) or off: off drops the physics stepper, so the baked motion carries the FK/IK pose only |
| --component | yes | text | px, py, pz, rx, ry, rz, rw | which pose component of the selected bone to set |

$ python .dsh/tmp/accept_c.py                       # 形变核对：文档多一栏（行长变了），SKILL 字节一个都没动
build/mmdm.exe:
   document: 812 -> 812 lines, same bytes: False
   document sha before 014fff3722c916b4770dc43881e52393c4dd16e72459722e21ad9e89f9de40ed / after  18164bbbbf1a69f400fc20fc62b78276e8e7e91b6f7ebe33dcaafc86d47a10d3
   SKILL:    same bytes: True | sha 8eec8817643e760e99f7337cdeed2417075a232ecdff925af9e93d6664beccae
   api_doc_problems (after renderer): []
build/mmdm_gui.exe:
   document: 865 -> 865 lines, same bytes: False
   document sha before fc4fb3828518df09147009d585c3f90f6acdd3b63b27d74432d850fa391c8287 / after  a4b08b6195700bd32ac8e772107377b35f344ec0063448084823f44944ba966e
   SKILL:    same bytes: True | sha a7a336d7c8a4a99e4a8562f315f56101f469211c7489078b74d6455c096616e0
   api_doc_problems (after renderer): []
（包内那份文档 53961 -> 57075 字节；SKILL 13960 -> 13960 字节，逐字节同 —— SKILL 数的是行号，多一栏不加行。）
```

### 反证（真跑真撤）

树里的两条注入住在 `.dsh/tmp/counterproof08.py`（scratch，不入库）：改 `tools/api_doc.py` 那一行的渲染，跑完**立刻按备份还原**，最后打印还原后的 sha256 与 `git status --porcelain`。

```
$ python .dsh/tmp/counterproof08.py
tools/api_doc.py sha256 before the injections: 20fd1fb081495e0878571fb427a92c85bbebc23abd18afdb3d4fdeed507c6ffb
--- control arm (nothing injected) ---
problems: 0
--- arm 1: the last declared name of every closed set dropped from that column ---
problems: 5
   param-values-drift: digest --preview is documented with the values 'export, real-time', expected 'export, real-time, None' (that cell holds the values this exit declares, in the order it declares them)
   param-values-drift: digest --scope is documented with the values 'edit_data, viewport_batch', expected 'edit_data, viewport_batch, frame' (that cell holds the values this exit declares, in the order it declares them)
   param-values-drift: dump_bones --format is documented with the values 'json', expected 'json, csv' (that cell holds the values this exit declares, in the order it declares them)
   param-values-drift: edit_pose --component is documented with the values 'px, py, pz, rx, ry, rz', expected 'px, py, pz, rx, ry, rz, rw' (that cell holds the values this exit declares, in the order it declares them)
   param-values-drift: set_preview --name is documented with the values 'export', expected 'export, real-time' (that cell holds the values this exit declares, in the order it declares them)
   restored; sha256 now: 20fd1fb081495e0878571fb427a92c85bbebc23abd18afdb3d4fdeed507c6ffb
--- arm 2: that column deleted from the table (the rows lose their fourth cell) ---
problems: 188
   param-values-drift: abc_selftest --expected-file is documented with the values '', expected '(any value)' (that cell holds the values this exit declares, in the order it declares them)
   param-values-drift: abc_selftest --flip-winding is documented with the values '', expected '(any value)' (that cell holds the values this exit declares, in the order it declares them)
   param-values-drift: abc_selftest --model is documented with the values '', expected '(any value)' (that cell holds the values this exit declares, in the order it declares them)
   param-values-drift: abc_selftest --output is documented with the values '', expected '(any value)' (that cell holds the values this exit declares, in the order it declares them)
   param-values-drift: bake --end is documented with the values '', expected '(any value)' (that cell holds the values this exit declares, in the order it declares them)
   param-values-drift: bake --gravity is documented with the values '', expected '(any value)' (that cell holds the values this exit declares, in the order it declares them)
   restored; sha256 now: 20fd1fb081495e0878571fb427a92c85bbebc23abd18afdb3d4fdeed507c6ffb
tools/api_doc.py sha256 after both injections and their reverts: 20fd1fb081495e0878571fb427a92c85bbebc23abd18afdb3d4fdeed507c6ffb
git status --porcelain:
 M tests/test_84_api_json_exit.py
 M tests/test_84b_packaged_api_doc.py
 M tools/api_doc.py
```

包里那一条（**在真包的一份副本上**跑真判据，跑完那份副本删掉，原包一个字节没动）：`test_84b` 的 `test_proof_n_the_values_column_deleted_from_the_document_turns_the_judgement_red` —— 表头、分隔行与每一条参数行各少掉第四格，然后跑 `check_portable.check_api_doc`，必须 `rc=2` 且点名那个算子与那个参数，随后未改的副本必须转绿。同一族的另三条（少一个名字 / 多一个名字 / 那一格空了）住在 `test_84` 的 `CounterProofTest` 里，注入的是渲染出来的那份文档、判的是同一份对账。

### 判据与包（真跑）

```
$ MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64 mise run test --no-build -j 4
[INFO] tier=fast jobs=4 pattern=test_*.py elapsed=454.7s perf=7
[RESULT] passed 2588, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 402 cases (run them with: mise run test --tier full); self-test tier 260 cases (…); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
[FILE] D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\test-results\20261014T113632Z-fast-j4.txt
[OK] tests
（快档那一行读数是结果文件第 17 行的 [RUN]：
    [RUN] tier=fast jobs=4 elapsed=454.7s cases=2588 pass=2588 fail=0 error=0 skip=0 unknown=0
  **test_84b 是全量档的模块**（快档那份结果文件把它列在 not-run 那一行里），所以它由 `mise run pack` 与下面那次直接运行判。）

$ cd tests && python -m unittest test_84_api_json_exit       # Ran 99 tests in 12.235s … OK
$ cd tests && python -m unittest test_84b_packaged_api_doc   # Ran 56 tests in 72.470s … OK（包内那份文档的字节与形状，含新反证臂）

$ MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64 mise run pack; echo rc=$?
[OK] the machine-readable exit of the window program: mmdm_gui.exe --api-json (schema mmdm.api/4, 44 operators, 2 module block(s))
[INFO] docs/PYTHON-API.md <- generated:api-json (57075 bytes; the rendered result of that registry exit)
[INFO] docs/SKILL.md <- generated:skill (13960 bytes; the same pass and the same export as docs/PYTHON-API.md, 54 pointers, every range starting on that section's own heading)
[OK] docs/PYTHON-API.md is in the package (57075 bytes): the Python API document inside the package: the rendered res
[OK] the text shipped with the package and the deployment whitelist agree **both ways**: 9 entries -- 2 named one by one at the package root, 7 under docs/, i18n/, mcp/; not one of those directories holds a file the whitelist does not name
[OK] docs/PYTHON-API.md == that exit (byte for byte + both-way set check: 43 visible operators, 189 parameters, 2 module block(s) and not the deleted 'session' block)
[OK] docs/SKILL.md == that exit (byte for byte + the pointers both ways: 54 lines, one per section of docs/PYTHON-API.md, every range starting on that section's own heading)
[OK] docs/CONTROL-PORT.md == that exit (byte for byte + both-way set check: 6 requests, 2 of them control-class, 8 field tables, protocol mmdm.control/5)
[OK] there are no build machine absolute paths in the package (14 needles searched, file by file over the bytes)
[OK] the zip is built: D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\dist\MikuMikuDream-0.1.0-win64-portable.zip
[INFO]   71 entries, 29223982 bytes, sha256=d248c2614644a25063077b8d107efcfa3deaddc58cb74f6a466212501b26cf97
Finished in 104.81s
rc=0
```

### 与票面不一致 / 需要点名的两处

1. **`physics_probe` 一条算子声明了两个同名参数 `--bones`**（出口里可见参数 189 条、188 个名字；arm 2 那 188 条判词就是这件事）。判据两侧都按名字建表，所以那一对里只有一行被比。这是既有事实、不是这一票引入的，记在这里以免下次有人把这 188 与 189 的差当成这一票的漏判。
2. 票面那句"取值栏逐格来自出口声明的取值、顺序相同"判的是**名字与顺序**；名字之间的分隔符与那一栏在表里的位置是渲染器的形状常量（`API_DOC_VALUES_SEPARATOR`、`API_DOC_PARAM_HEADER`），判据按这两个常量把那一格读回来 —— 与"类型那一栏照抄出口那一格"是同一条写法。
