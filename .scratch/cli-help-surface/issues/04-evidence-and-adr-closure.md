# 04: 对照证据与 ADR 收尾

**What to build:** 用动手前的快照做一次逐算子对照，证明"只是把文本改短、参数集合没动"；并把 ADR 里那句"这一批现在不动"收尾。

**Blocked by:** 01、02、03

**Status:** done

- [x] 逐算子对照：改后的算子帮助与实施前快照比参数名集合与必填、取值与否，逐条相等
- [x] 所有算子名一个不少；附全局帮助与 GUI 帮助的行数与字节数前后对比
- [x] 对照结果与快照的 sha256 一并写进票面（一次性证据，不进套件）
- [x] ADR-0019 决定第 4 条那半句"`--help` 那一批另行重构，现在不动"改成已完成的说法（不留时限陈述）
- [x] 全量档跑一次，贴结果文件路径与计数
- [x] 复核一遍：本规格没有新增任何文本判据，留下的帮助相关判据只有"无副作用、参数名集合、面板与 stdout 一致"这三类

## 为什么

这一批改动**故意**删掉了所有文本判据，所以"参数集合没有被动过"必须由一次对照来证明，而不是靠承诺；而 ADR 里那句"现在不动"在改动落地后会变成误导。

## Comments（证据页）

### 分支与基线

* 分支 `impl/help-surface`（worktree `.dsh/wt/t-help`）。
* 基线 `master @ d8f7b9b95f86208c56076b2a377acfa50f3be4fa`。
* 实现 commit `22667c5c83ff7c3cf51c5874b79882b15b4ca086`；本票面 commit 就是包含这份 Comments 的那个提交。

### 快照（唯一的安全网，动手前抓、改完再抓）

命令（两次都用同一个脚本；两次的 exe 分别是"动手前的源码"与"改完的源码"构建出来的）：

```
python .dsh/cli-help-surface/snapshot.py .dsh/wt/t-help/build/mmdm.exe .dsh/cli-help-surface/pre
python .dsh/cli-help-surface/snapshot.py .dsh/wt/t-help/build/mmdm.exe .dsh/cli-help-surface/post
```

快照内容 = 每个算子 `--help <算子>` 渲染出的 `params:` 表（参数名 + 必填与否 + 取值与否，canonical JSON 按名字排序），外加每份完整帮助文本与行/字节数；`.dsh/` 不进仓库。

```
（动手前）operators=21 params=164  global lines=242 bytes=48852
          canonical sha256 = e10f74bf4a0cfbf50208b6ff2d71a7c4b7ff48045f930456592ab1be58efc80c
          global help sha256 = e1e9d207c3ddcd96e56f1dc1fe43a60c6edd397979c696955431bbb5b5d94210
（动手后）operators=21 params=164  global lines=57 bytes=3254
          canonical sha256 = e10f74bf4a0cfbf50208b6ff2d71a7c4b7ff48045f930456592ab1be58efc80c
          global help sha256 = 9291f6f855686b1264e312ee531fca9da9796964360b76bd5e94724914575e1a
```

**两个 canonical sha256 逐字符相同** ⇒ 参数名集合与"必填、取值与否"一条都没动（文本可变、集合不可变）。

对照脚本（`compare.py`）的输出：

```
operators: pre=21 post=21
missing operators: []
new operators: []
per-operator param sets identical: True (21 operators, 164 params)
global help: 242 -> 57 lines, 48852 -> 3254 bytes
operator help bytes: 47397 -> 30498
operator help lines: 291 -> 291
global sha256: e1e9d207c3ddcd96e56f1dc1fe43a60c6edd397979c696955431bbb5b5d94210 -> 9291f6f855686b1264e312ee531fca9da9796964360b76bd5e94724914575e1a
canonical sha256: e10f74bf4a0cfbf50208b6ff2d71a7c4b7ff48045f930456592ab1be58efc80c -> e10f74bf4a0cfbf50208b6ff2d71a7c4b7ff48045f930456592ab1be58efc80c
forbidden hits: 0
```

`forbidden hits: 0` 是拿 `ADR-[0-9]` / `ticket|票 N` / `test_[0-9]|tests/` / `rc[=!]|exit code|non-zero` / `a::b` / `*.h` / `docs/|票面` 扫**渲染出来的**全部帮助（全局 + 21 份算子帮助）的结果。

逐算子（改后的 `--help <算子>` 渲染出的参数条数）：

```
abc_selftest 4 | bake 11 | camera_dump 7 | collapse 6 | dump_bones 9 | eval_probe 12 | export_abc 10
fk_to_ik 9 | generate_fixtures 1 | ik_graph_from_model 2 | ik_takeover 7 | ik_takeover_probe 8
inspect 3 | internal_ik 10 | motion_delete_key 5 | motion_restore_record 5 | motion_set_key 7
physics_probe 14 | physics_selftest 2 | report 32 | version 0      合计 164
```

### 行数与字节数（`wc -lc`，同一量法，含行尾 CR）

| 出口 | 前 | 后 |
| --- | --- | --- |
| `mmdm --help` | 242 行 / 48852 字节 | 57 行 / 3254 字节 |
| `mmdm_gui --help` | 168 行 / 18124 字节 | 49 行 / 11506 字节 |
| `mmdm --help bake`（新增的第二段） | —（原来就是这张表） | 17 行 / 1930 字节，三种写法同 sha256 `4a8d04079da42342…` |

### 三条反证（红 → 还原 → 绿，都是真跑）

① 让全局帮助里重新出现 `params:` 小节（往 `src/cli/main.cpp` 的算子循环里塞回一行）⇒ 结构判据必须红：

```
BUILD rc=0 [OK] ...\build\mmdm.exe
--- test_27_invalid_params_exit_code.HelpSurfaceTest.test_the_global_help_lists_every_operator_and_renders_no_parameter_table rc=1 ---
        read, verify, compare or write a manifest.json (the record of what a bake read and wrote)
        params:
          --manifest <value>  required
  version
        print the tool version, the compiler it was built with, and the physics engine version
Ran 1 test in 0.084s
FAILED (failures=1)
BUILD rc=0 [OK] ...\build\mmdm.exe
--- 同一条 rc=0 ---
Ran 1 test in 0.088s
OK
COUNTER PROOF OK: mutated rc=1 (must be non-zero), restored rc=0 (must be 0)
```

② 让帮助执行一次算子（在裸 `--help` 那条路里真的跑一次 `generate_fixtures --output-dir .`）⇒ 无副作用那条必须红：

```
BUILD rc=0 [OK] ...\build\mmdm.exe
--- test_27_invalid_params_exit_code.HelpSurfaceTest.test_help_never_executes_an_operator_and_leaves_no_file rc=1 ---
AssertionError: Lists differ: ['append-chain.pmx', 'append-chain.vmd', '[1027 chars]vmd'] != []
First list contains 46 additional elements.
 : ('--help',) 在空目录里产生了文件
Ran 1 test in 0.117s
FAILED (failures=1)
BUILD rc=0 [OK] ...\build\mmdm.exe
--- 同一条 rc=0 ---
Ran 1 test in 0.407s
OK
COUNTER PROOF OK: mutated rc=1 (must be non-zero), restored rc=0 (must be 0)
```

③ 让面板与 stdout 差一个字节（`printUsage()` 打用法文本时多一个空格）⇒ 面板一致性那条必须红：

```
BUILD rc=0 [OK] ...\build\mmdm.exe
--- test_67_help_is_visible.TheUsageTextHasOneSourceTest.test_the_usage_payload_is_byte_identical_to_the_command_line_help rc=1 ---
AssertionError: "Help → 用法 的载荷与 mmdm_gui --help 的 stdout **不是同一份**：第 50 行起就漂了 ——
  --help 是 ' '，窗口里是 ''（载荷 7549 字节 / --help 7550 字节）" is not None
Ran 1 test in 1.027s
FAILED (failures=1)
BUILD rc=0 [OK] ...\build\mmdm.exe
--- 同一条 rc=0 ---
Ran 1 test in 0.970s
OK
COUNTER PROOF OK: mutated rc=1 (must be non-zero), restored rc=0 (must be 0)
```

（③ 那条判词里的两个数其实是**字符数**：同一份用法文本是 11457 字节 / 7549 字符。判词把字符数写成"字节"是既有措辞，本票没动它。）

### 三类判据的原始输出

```
python -m unittest test_27_invalid_params_exit_code
Ran 18 tests in 9.148s
OK
```
（这一份里就是"无副作用"+"参数名集合"+"三种写法同字节"三类；全部 21 个算子、每条都以进程为单位真跑。）

```
python -m unittest test_27_invalid_params_exit_code test_01_cli test_11_cli_closure test_29_silent_flags test_23_report_flag_scope test_40_ik_graph_from_model
Ran 88 tests in 22.139s
OK
```

```
python -m unittest test_67_help_is_visible test_28_gui_screenshot
Ran 45 tests in 15.873s
OK
```
（这一份里就是"面板与 stdout 逐字节一致"+"关于里点名的许可路径都在包里"。）

手工取证（同一台机器，改完的 exe）：

```
--help bake  rc=0 sha256=4a8d04079da42342 bytes=1913
bake --help  rc=0 sha256=4a8d04079da42342 bytes=1913
help bake    rc=0 sha256=4a8d04079da42342 bytes=1913
files left in an empty cwd after the three forms + bare --help: []
operators listed in the global help: 21
params rendered across all operators: 164
sentinel probe: rc=2  [FAIL] operator 'bake' has no parameter --zzz_not_a_parameter
```

### 删掉 / 保留的措辞断言清单

删掉（判措辞的）：

1. `tests/test_cli_operator_help.py`（整份退役，6 条）：全局帮助里必须出现 `<value>` / `required` / `optional` 与两段逐字的 start 说明；每个块必须有 `params:` 小节；三种写法必须出现同样的句子；dump_bones 自己的 start 措辞。它的**结构意图**改成集合/行为判据搬进 `test_27`。
2. `test_29_silent_flags.HelpStatesTheConstraintTest`（3 条）：某条参数行里必须出现 `--output` / `--physics on` / `--profile` / `NO effect`。
3. `test_23_report_flag_scope`：帮助里必须出现 `only honored by --artifacts <manifest.json>`（1 条），以及另一条里同一句的断言。
4. `test_08b_fk_to_ik_snapshot`：帮助里必须出现 `COUNTER PROOF` / `--initial`（1 条，只有文档半边 ⇒ 整条删）。
5. `test_10_whole_motion_fold`：删掉 `--pmx_ik_fold` / `COUNTER PROOF` 的两句帮助断言，**保留**行为半边（非法取值 ⇒ 非零码 + 点名文本），用例改名。
6. `test_28_gui_screenshot`：删掉"帮助里必须写出默认尺寸 `%dx%d`"与"帮助里必须说清不是验收"两句。
7. `test_14_viewport`：把测试注入开关名从"帮助里必须出现"的 needle 串里删掉。
8. `test_62`：删掉 `要真窗口`；`test_64`：删掉 `不是判据`。
9. `test_67`：删掉"载荷必须超过 100 行"的长度探针（保留字节下限与 flag needle）。
10. 搬过来的无副作用那条里唯一的措辞探针 `assertNotIn("wrote", …)`（新的 `report` 摘要里就有 `wrote` 这个词）。

保留（判集合 / 退出码 / 字节一致性的）：

* `test_01_cli.HelpTest`（rc=0 + 算子名）、`test_11_cli_closure`（三个算子名都得在全局帮助里）。
* `test_14` / `test_18` / `test_62` / `test_64` / `test_65` / `test_66` 的 GUI needle 串，收窄成**flag 名与 op 语法**（`--viewport-render`、`export-baked-vmd:<path>`、`view-mouse:press` …）。
* `test_67` 的面板与 stdout 逐字节一致、载荷 sha256 自洽、关于必须点到包内那几份许可正文。
* `test_27` 的 `HelpSurfaceTest`：无副作用；全局帮助的算子名清单与"没有参数表"；每个算子的参数名集合（params 表 == usage 行 + 全部渲染名都真的在注册表里）；"某算子不许有某参数"的集合 + rc=2 点名拒绝；三种写法同字节；未知算子名 rc=2。
* `test_40` 的 `{model, bindings}` 集合 + `--motion` / `--output` 的点名拒绝（从原来的"usage 行里不许出现"改写而来）。

### 计数账（`countTestCases()` 口径）

全量发现到的用例数：**1613 → 1608（净 −5）**，逐模块：

| 模块 | 前 | 后 | 差 | 说明 |
| --- | --- | --- | --- | --- |
| `test_cli_operator_help` | 6 | 0 | −6 | 整份退役：3 条措辞判据随之删，"帮助无副作用"搬进 `test_27`，"未知算子名 rc=2"也搬进 `test_27`，两条结构判据换成 `test_27` 的集合版 |
| `test_27_invalid_params_exit_code` | 12 | 18 | +6 | 搬进 2 条（无副作用、未知算子名）；新增 4 条（全局结构、21 个算子的参数名集合+注册表交叉验证、`不许有某参数`的集合+拒绝、三种写法同字节） |
| `test_29_silent_flags` | 22 | 19 | −3 | 三条只判帮助措辞的用例 |
| `test_23_report_flag_scope` | 10 | 9 | −1 | 同上 |
| `test_08b_fk_to_ik_snapshot` | 34 | 33 | −1 | 同上（只有文档半边） |
| `test_10` / `test_28` / `test_40` | — | — | 0 | 只改名，用例数不变 |

净变化 −5 = 因为判据的增删，没有别的理由；新增的判据全部落在"无副作用 / 集合 / 退出码 / 字节一致"四类里。

### 没做成的事（如实记）

1. 判据 ② 的方向性：`test_27` 现在证明的是**帮助 ⊆ 注册表**（把渲染出来的每个参数加一个哨兵一起传进去，拒绝点名哨兵 ⇒ 每一个渲染出来的名字都真的被注册表认得），加上"params 表 == usage 行"。反方向（注册表 ⊆ 帮助：注册表里有的参数一个都没漏渲染）**没有**逐个参数去探：那要对每个算子把 164 个候选名逐个试一遍（几千次进程），其中一部分探测会真的把算子跑起来（有副作用），与"帮助无副作用"这条纪律冲突。历史性的"集合没动过"由快照对照负责（这是规格指定的分工）。
2. 关于文本里那句"许可信息记在文档里"的承诺**在本票之前就已经不在了**（上一张字符串票把它换成了 `licenses/Qt-SOURCE-OFFER.txt`）。本票做的是**复核**：`src/gui/app_session.cpp` 与渲染出来的关于载荷里没有任何指向 `docs/` 的许可话，点名的路径全部是包内文件。所以这一条没有"删掉一句话"的 diff 可看。
3. 机器上另有 agent 在同时跑（正在改测试 runner），所以本票**没有**拿秒数当证据：所有结论都是功能与集合层面的（用例数、集合对照、逐字节 sha256、退出码）。计时只在反证里出现过（`Ran 1 test in …`），那不是判据。
4. `test_67` 的判词里把字符数写成"字节"（`载荷 7549 字节`）：既有措辞，本票没动（措辞不归本票）。
5. 重写后的用法文本里，`src/gui/*_cli.cpp` 里的 C++ 字面量排在列 0（渲染出来的文本与原来逐字符一致）：纯源码排版，没花时间对齐缩进。

### 全量档输出行

先跑 `MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=<仓库>/.dsh/qt/6.11.2/msvc2022_64 cmd /c "tools\pack.bat --build-only"`，再跑同一前缀的 `tools\test.bat`（它自己会再 build 一次），日志留在 `.dsh/cli-help-surface/full-suite.log`（`.dsh/` 不进仓库）。

```
PACK rc=0
[INFO] 陈旧检查通过：每个**受守卫**的被测二进制的构建输入都不比它新（构建图（ninja -t inputs + -t deps）；检查了 mmdm.exe、mmdm_gui.exe、mmdm_io_selftest.exe、
  motion_edit_invoke_identity_test.exe、motion_sampler_key_order_test.exe；只对 src/ 下的文件负责；文档 *.md 不参与判定，构建描述已被 build.ninja 消费）
[INFO] mmdm = D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-help\build\mmdm.exe
Ran 1608 tests in 1533.525s
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[OK] 1608 个用例全部通过
TESTBAT rc=0
```

`1608` 与计数账一节里的 `countTestCases()` 总数逐字相符；`跳过 0 条` ⇒ 没有新增 skip；没有用 `--allow-stale-binary`（陈旧检查那行就是证据）。


### 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 d8f7b9b；44 文件：19 个算子的文本 + CLI/GUI 帮助面 + 3 处 docs + 11 个测试 + 删 1 份）。

**★ 我先自己核了它的"唯一安全网"**（自己 hash 那两个快照文件）：

```text
canonical.json  pre  = post = e10f74bf4a0cfbf50208b6ff2d71a7c4b7ff48045f930456592ab1be58efc80c（逐字节相同）
逐算子：21 个算子 / 164 条参数；missing=[] new=[]；**声明的参数有差异的算子 = 0**
```
⇒ **参数面确实没动**（这是"只改了文本与全局列表结构"的硬证据，不是承诺）。

**★ 我自己的五个抽查**（重建后，主检出）：

```text
mmdm --help            = 57 行 / 3254 字节        ✔ 与它报的一致（改前 242/48852）
mmdm_gui --help        = 49 行 / 11506 字节       ✔（改前 168/18124）
三种写法 --help bake / bake --help / help bake = 同一个 sha256（我算的 eaaaeb72…）✔
渲染出来的帮助里 票号/docs/ADR/rc=/CONTEXT.md/.scratch 命中 = 0                    ✔
哨兵：bake --zzz_not_a_parameter ⇒ rc=2 且点名该哨兵                              ✔
```

★ **我这两次抽查各错了一次，如实记**：第一次 GUI 那行量到 `0 0` —— 我**没把 Qt 的 bin 放进 PATH**（GUI 起不来）；第二次我在 bash 里写 `PATH=…:$PATH build/mmdm_gui.exe` 得到 `rc=127` —— 还是**我的调用方式**；改成 python 子进程（与本次会话里一直用的方式一致）后 rc=0、49/11506，与它报的**逐字一致**。

**它删/留的判据我认**：删整份 `test_cli_operator_help.py`（112 行）与 test_29/23/08b 的措辞句、以及 test_10/28/14/62/64/67 里判**措辞**的句子；**留**集合 / 退出码 / 字节一致性（test_01/11 的算子名、GUI flag 与 op 语法、test_67 的面板与关于项、test_27 新增的三类、test_40 的 `{model,bindings}` 与点名拒绝）。这正合 spec 与 ADR-0018/0019 的裁决：**判措辞的删、判集合与字节的留**。

**它那三条反证各自打在一条判据上**（这正是我要的形状）：① `params:` 塞回全局帮助 ⇒ **结构**判据红；② 裸 `--help` 里真跑一次 `generate_fixtures` ⇒ **无副作用**判据红（空目录里多出 46 个文件）；③ `printUsage()` 多一个空格 ⇒ **面板字节一致**判据红（第 50 行起差一个空格）。

**全量**：`Ran 1608 / OK / 跳过 0 条`（PACK rc=0）。计数账 1613 → **1608**（净 −5，逐项：`test_cli_operator_help` 6→0、`test_27` 12→18、`test_29` 22→19、`test_23` 10→9、`test_08b` 34→33）；我在合并后的树上自己量了深数 = 1608 / 110 模块 ⇒ **账对得上**。

**我接受的披露**：① 判据②只证"**帮助 ⊆ 注册表**"（反方向要逐名探几千次进程、且会把算子真跑起来）——**历史性的"集合没动"由快照对照负责**，这个分工我认为是对的；② "关于文本里指向文档的许可承诺"在**本票之前就已不存在**（上一张字符串票换成了 `licenses/Qt-SOURCE-OFFER.txt`），本票做的是**复核**（关于载荷只点包内文件、无 docs 指向）⇒ 没有"删一句话"的 diff 可看，如实登记；③ 未用墙钟当证据（机器上有别的 agent）；④ test_67 判词把字符数写成"字节"（既有措辞，未动）；⑤ 重写后的 GUI 字面量排在列 0（纯排版，渲染文本不变）。