# 01: dump_bones 进对外承诺，表号加一

**What to build:** `dump_bones` 从内部提为对外承诺：`--api-json` 里它的 `visible` 变成 true，包内 Python API 文档因此多一条；`mmdm.api/*` 的号加一——这一轮只加这一次，覆盖本轮全部可见形状改动，包括后面几张票新增的条目、`render_frame` 的新参数与那一格新参数类型。这一票不改变任何行为。

**为什么它是真事：** 后面每一张票都要读这张表，而号是唯一能说"形状变了"的东西，它一轮只能加一次，所以先落。而 `dump_bones` 已经是脚本作者唯一真正用得上的出口，藏着它，每个人就都去自己解析一遍资产。

**Blocked by:** 无（可以立刻开始）

**Status:** done

- [x] `--api-json` 里 `dump_bones` 的 `visible` 是 true，`schema` 的号变了；本轮收尾再看一次，号只变过这一次。
- [x] 包内 Python API 文档多出这一条，它的散文与 `--api-json` 的声明同源，不手抄。
- [x] data-drift 自检绿；没有界面层那一版里表照旧完整。
- [x] 反证：把 `visible` 改回 false 重新取表，判据必须红并点名是哪一条不见了。

## Report

### 改了什么（逐个文件）

- `CMakeLists.txt`：`set(MMDM_API_VERSION 45)` → `46`。号的唯一定义处，`cmake/mmdm_version.h.in` 从它派生 `MMDM_API_SCHEMA`，两份可执行文件的 `--api-json` 读的都是那一格。
- `src/operators/rig_family.cpp`：`register_rig_family()` 最后一条 `dump_bones` 的可见性 `OperatorVisibility::Internal` → `Visible`。summary、三个参数、`declares_data` 一个字没动，所以包内文档里那一节是从表里长出来的。
- `tests/test_100_the_visibility_sweep_turns_sixteen_names.py`：`dump_bones` 从 `TURNED_INTERNAL` 挪进 `TURNED_VISIBLE`（这条判据钉的就是这两张名单，可见性一翻它会自己红，红的时候点名 `dump_bones`）。`DECLARED` 与调用臂一个字没动：它钉的是实答的键，而 `dump_bones` 的答案没变。三处带死数字的散文（模块 docstring、两行名单注释、`DECLARED` 那行）改成不带数字的说法，两个用例名从 `the_nine_..._the_seven` 改成 `the_visible_..._the_internal`——名单变成十条 / 六条之后那些数字就假了。文件名的 "sixteen" 仍然成立（10 + 6）。
- `tests/test_169_the_render_device_is_a_cell.py`：与本票无关，是跑快档时撞到的既有红。模块的 scratch 目录只在窗口臂里建，于是在 `.tmp/test-tmp` 干净的第一跑里，字母序第一个用例（无窗口那一臂）拿到一张不可写的路径，`render_frame` 具名拒绝。把建目录抽成一个 `the_scratch()`，两条臂都先调它。
- `docs/agents/operator-usage.md`：第 60 行那句"自检路径（`MMDM_DATA_CHECK`）……"是过期副本；那个开关随 `data_cell.*` 在 `ca966399` 就删了，全仓只剩这一句散文。改成现在的事实：声明就是答案自己的 writer，声明与答案之间没有第二份事实可对；渲染出来的文档与声明一致与否由 `api_doc_problems` 对账。只改了这一句。

没有新增注释；改动的注释都是既有注释里过期的数字与名字。也没有新的英文串面：产品侧改的是一个枚举值与一个数字（`dump_bones` 这个串面本来就在），测试侧只是把已有的名字从一个名单挪到另一个名单。

### 反证

我是怎么发现的：这条判据不是新写的，就是 `test_100`——它把 `dump_bones` 钉在 `TURNED_INTERNAL` 里。所以反过来验：产品先翻成 Visible，判据自己红（红的时候点名 `dump_bones`）；把名单适配到产品，绿；再把产品改回 Internal、重编、取表，判据重新红并点名；最后改回来、重编，绿。

改回 `Internal`、重编（`touch` 不必：`edit` 会更新 mtime，ninja 重编了 `rig_family.cpp` 那一个 TU），取表：

```
build/mmdm_gui.exe | schema= mmdm.api/46 | visible= 71 / 115 | dump_bones= [('dump_bones', False)]
build/mmdm.exe | schema= mmdm.api/46 | visible= 62 / 79 | dump_bones= [('dump_bones', False)]
```

跑判据：

```
[RESULT] passed 2, failed 2, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_100_the_visibility_sweep_turns_sixteen_names.TheVisibilitySweepTurnsSixteenNames.test_the_package_document_holds_the_visible_ones_and_none_of_the_internal: AssertionError: '### dump_bones\n' not found in '# MikuMikuDream Python API\n\nGenerated from this mmdm_gui\'s --api-json; every name comes from that bi
[FAIL] test_100_the_visibility_sweep_turns_sixteen_names.TheVisibilitySweepTurnsSixteenNames.test_the_visible_ones_are_visible_and_the_internal_ones_are_not: AssertionError: False is not true : dump_bones
counts: cases=4 passed=2 failed=2 errored=0 skipped=0 unknown=0 => not green
[FAIL] tests failed (exit 1)
```

两条红的失败消息都点名 `dump_bones`：一条说表里它不 visible，一条说可见的那份包内文档里没有它自己的一节。

改回 `Visible`、重编：

```
build/mmdm_gui.exe | schema= mmdm.api/46 | visible= 72 / 115 | dump_bones= [('dump_bones', True)]
build/mmdm.exe | schema= mmdm.api/46 | visible= 63 / 79 | dump_bones= [('dump_bones', True)]
[RESULT] passed 4, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green
```

总数两头没动（GUI 115、CLI 79），只有 visible 那一侧多一条、internal 少一条：`Registry::add` 静默失败那件事没有发生。

两问：

- 拦的是哪件真实会出错的事：`dump_bones` 是这一层唯一被脚本作者真正用得上的出口，它今天在所有资产读取里都是必经之路。有人为了"内部工具不该露面"把它翻回 Internal，表与包内文档会**一起**变干净——所有既有的对账判据都还是绿的（`api_doc_problems` 比的是两份都变过的形状），于是删掉一项对外承诺这件事不会撞响任何东西，只有等别人的脚本在下一个版本上 `UnknownOperatorError` 才发现。这条判据把"这个出口是承诺"钉在出口本身，翻掉它就红。
- 产品换一种同样正确的写法时它为什么仍然绿：它读的是 `--api-json` 的 `visible` 布尔与渲染出来的文档里那一节的标题，不读源码、不读登记在哪个 family、不看 summary / 参数 / 答案的键。把登记搬去另一个文件、换个 summary、加个参数、改 `declares_data`、换实现、多一个 GPU 成员，都是绿的；只有"这个名字不再是对外承诺"（改名、删掉、翻回 Internal）才红——而那正好是形状变了，该由一次自觉的加号承担，不该被运维顺手做掉。

### 验收

1. 两份 `--api-json`（Qt 进 PATH，脚本见下）：

```
build/mmdm_gui.exe | schema= mmdm.api/46 | visible= 72 / 115 | dump_bones= [('dump_bones', True)]
build/mmdm.exe | schema= mmdm.api/46 | visible= 63 / 79 | dump_bones= [('dump_bones', True)]
```

2. 同一份 GUI payload 渲染包内文档（`api_doc.api_doc_text`）：

```
section heading: '### dump_bones' at lines [273]
problems: []
sections: 72
```

`api_doc_problems(payload, text)` 是空表；`### dump_bones` 自己一节，散文（summary、三个参数、`writes`、`data`）全是注入的，`tools/package_docs/api_doc_prose.md` 一个字没动。

3. data-drift：`grep -rn MMDM_DATA_CHECK` 在本仓只剩 `docs/agents/operator-usage.md:60` 一句（外加主检出里那份副本），`ca966399` 之后那道开关已经不存在。取代它的是"声明与答案走同一段代码"：`dump_bones.declares_data`（`src/operators/rig_family.cpp:922-925`）与答案（同文件 `:827`）调的是同一个 `write_bones_data`。照这条真路径验了一遍：从 `--api-json` 读 `dump_bones.data` 的键树，再真跑一次 `dump_bones` 读答案的键树，两个方向都空。

```
declared key paths from --api-json: ['bones', 'frame', 'outputs', 'outputs.bytes', 'outputs.path', 'outputs.role', 'outputs.sha256', 'path']
answered key paths of a real call   : ['bones', 'frame', 'outputs', 'outputs.bytes', 'outputs.path', 'outputs.role', 'outputs.sha256', 'path']
declared - answered: []
answered - declared: []
same: True
```

四份渲染出来的包内文档的 drift 判读一起跑，都是空表（可见性翻转会让一个名字从一份文档挪到另一份，这四份都要重判）：

```
api_doc_problems           : []
api_doc_internal_problems  : []
skill_doc_problems         : []
control_port_doc_problems  : []
```

4. 反证见上一节：红 → 绿 → 红 → 绿，两次红的失败消息都点名 `dump_bones`。

5. `mise run test --tier fast -j 8`（整档）：

```
[RESULT] passed 667, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 69 cases (run them with: mise run test --tier full); self-test tier 413 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
counts: cases=667 passed=667 failed=0 errored=0 skipped=0 unknown=0 => green
```

读数文件 `build/test-results/20261128T150355Z-fast-j8.txt`。这一跑用的二进制 sha256 是 `dd3969655001a17fe30ae0ecfba24b55e4aca01fd17ff5bb020b3d6983f7e06d`，与最后一次重编出来的 `build/mmdm.exe` 相同（见上一步的 `[OK]` 行与读数文件头），所以绿的就是交上去的那一份。

第一次整档不是绿的：`failed 1`，红的是 `test_169_the_render_device_is_a_cell.test_a_host_with_no_window_is_born_on_the_cpu_raster`，理由是 `render_frame` 打不开 `.tmp/test-tmp/t169-the-render-device-is-a-cell/default.png`。查下来的原因不在渲染，而在那条判据自己：它只在窗口臂里建 scratch 目录，于是 `.tmp` 干净的第一跑里，字母序跑在最前面的无窗口用例没有目录可写。单独跑它绿，是因为上一次跑留下了那个目录。删掉目录就稳定复现（`passed 6, failed 1`）。补了 `the_scratch()` 之后从干净 `.tmp` 起跑是 `cases=7 passed=7`，整档也随之绿。

### 我够不着的文件 / 想改的（没有动）

- `src/host/api_document.h:10` 那句注释带死数字："the table is the only part that differs because the interface layer registers 39 names of its own"。今天实际是 115 − 79 = 36，这一句已经错了；本票只动可见性、不动总数，所以它没有变更错（后面那几张票新增条目时它会变更错）。不在本票产物里，也没有判据看它，留给你收尾统一处理。
- `tests/test_100` 的 `TURNED_VISIBLE` 现在是一张十条名字的清单。这次照既有的做法把 `dump_bones` 加了进去（这条判据原本就是这么用的），但它本质上仍是"把今天的可见集抄一份"的形状；真要收掉它，得换成"可见集与包内文档两边互相覆盖"这类不点名的判法，那是另一件事，本票没有做。
- `.scratch/.closed/**` 里几份旧票面提到这个模块的名字与那两个用例名（如今已改），它们是历史，没有碰。
