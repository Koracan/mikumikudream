# 22: 陈旧守卫按二进制分别判定（假红 + 硬阻塞）

**What to build:** 让 `tests/run_all.py` 的「拒绝在陈旧二进制上跑测试」按**被测二进制**分别判定、
输入**从构建图推导**；修掉「改了 `src/gui/main.cpp` 就让整批用例一行都跑不了」的假红，
同时不许把它变成「拿旧 GUI 二进制跑出假绿」的盲区。

**Blocked by:** None (can start immediately)（票 12 合入后就会踩到）

**Status:** resolved（开票时是 open：先复现红、再修、再补这份文件；三者同一个提交）

- [x] 判定改成**按被测二进制**：`--mmdm` + 它同目录下所有 `*.exe`，各自只与**自己的**输入比 mtime
- [x] 「谁喂谁」从**构建图**推导：`ninja -t inputs` ∪ depfile 里的头（`-t deps`）。
      实测 `mmdm.exe` = `src/` 下 77 个文件（43 源 + 34 头），**不含** `src/gui/main.cpp`
- [x] 构建图拿不到 ⇒ **保守**（`src/` 下非文档文件全算输入）+ **打印它试过什么**，与「确认不陈旧」分开说
- [x] `-t deps` **静默为空**（`.ninja_deps` 不在）时也退成保守，不冒充 ok —— 实测 `ninja -t deps` rc=0 但零行，
      那时「头文件归谁」是未知的（这是实现中实测踩到、并专门钉住的一个盲区）
- [x] 目录 census：`SOURCE_DIR_OWNERS` + 用例（`src/` 下出现没归类的目录 ⇒ 红；并与构建图交叉核对不多不少）
- [x] 反证：假红消失（rc=0）；GUI 二进制一存在就红（rc=2）；depfile 的头算输入；图不可用仍保守；真陈旧仍拦
- [x] 现有保证不动：`*.md` 不参与、构建描述 vs `build.ninja`、`--allow-stale-binary` 语义不变；
      原有用例全绿，用例数只增不减（本模块 12 → 19），`skipped` 不增

## 现象（实测复现，票 12 合入 master 之后）

`src/gui/main.cpp` 只有在**设了** `MMDM_QT_ROOT` 时才参与构建（`CMakeLists.txt:47-52` +
`cmake/mmdm_qt.cmake`）。在一台**没装 Qt** 的机器上：

    touch src/gui/main.cpp
    cmd //c "tools\test.bat"
      -> ninja: no work to do + [OK] build/mmdm.exe      （构建系统亲口说：那文件不是 mmdm.exe 的输入）
      -> [FAIL] 拒绝在陈旧二进制上跑测试：...\build\mmdm.exe 比 src/ 里的源码/头还旧：
         exe mtime=... < ...\src\gui\main.cpp mtime=...
      -> tools\test.bat 退出码 = 3，**一行 Ran N tests 都没有**

## 根因

旧守卫的 `is_build_input()` 把 `src/**` 下每个非文档文件都当成**同一个** exe 的输入
（"方向取 fail-safe：宁可让你重建"）。仓库**已经不是单二进制**了：`src/gui` 属于
`mmdm_gui.exe`，而那个目标在这台机器上根本不存在。判定的粒度错了，失败的形态又是**拒绝运行**，
所以是假红 + 硬阻塞（票 13～20 会持续改 `src/gui/**`）。

## 判据（三条，已实现）

1. **按二进制分别算**：每个被测二进制只与**它自己的**构建输入比 mtime。被测二进制 =
   `--mmdm` + 它同目录下的**所有** `*.exe`（`run_all.guarded_binaries()`）。
2. **"谁喂谁"问构建图，不拍脑袋**：`ninja -C <build> -t inputs <target>`（源 + .obj）
   ∪ 这些 .obj 的 `ninja -C <build> -t deps`（depfile 里的**头文件** —— `-t inputs` 只走
   build.ninja 声明过的边，**看不见头**，头必须从 depfile 补）。
   **头的归属只有 depfile 给**：`build/.ninja_deps` 不在时 `ninja -t deps` **rc=0 但零行**（实测），
   那种形态退成保守（不是 ok）——否则改头就是盲区。
   实测（本机 ninja 1.13.2）：`mmdm.exe` = 563 节点 + 34 个头 = src/ 下 77 个文件，
   **不含** `src/gui/main.cpp`；两次调用共 0.33s。
3. **构建图拿不到 ⇒ 保守，而且要说清**：没有 ninja / `build.ninja` 读不了 / 目标不在图里 ⇒
   src/ 下非文档文件**全部**算作输入（宁可拦），并把"试过哪些 ninja、跑过哪些命令"打出来 ——
   **与"确认不陈旧"分开说**（`mode=conservative` vs `mode=graph`）。

另外：`SOURCE_DIR_OWNERS`（`src/` 下每个目录归哪个二进制）+ census 用例（`src/` 下出现
**没归类的目录**就红，并与构建图交叉核对不多不少）—— 后缀 census 之外补上目录那一半。

## 反证设计（每条都有会失败的路径）

* **假红必须消失**：合成树 + 假 ninja（`tests/fake_ninja_for_tests/fake_ninja.py`，不依赖本机装没装
  Qt/ninja）：`src/gui/main.cpp` 比 `mmdm.exe` 新、而 `build/mmdm_gui.exe` 不存在 ⇒ rc=0 且真跑用例。
* **不许变成盲区**：同一个文件，一旦 `build/mmdm_gui.exe` 存在 ⇒ **rc=2**；删掉它又回到 rc=0。
* **depfile 静默为空不是盲区**：合成图上目标有 `.obj` 而 `-t deps` 零行 ⇒ 必须退成保守并说清原因。
* **头文件不是盲区**：`-t inputs` 看不见头 ⇒ 合成图上"被 depfile 指到的头"必须红；
  "没有任何 obj 依赖的头"不许红。
* **构建图不可用**：`build.ninja` 改名 ⇒ 必须红（保守）+ 打印试过的候选与命令；
  而"图不可用但确实没有更新的文件"不许拦（保守 ≠ 一律拦）——通过时必须**明说**是保守判定。
* **真陈旧仍然拦得住**：`touch src/core/scene.h` ⇒ 直接跑入口 rc=2（一个用例都没跑）；
  跑 `tools\test.bat` 会先重建，然后绿。

## 票 13（GUI 消费者）需要做什么

**不需要手改任何开关**：`mmdm_gui.exe` 一旦出现在 `build/` 下，`guarded_binaries()` 自动把它
收进判定，构建图会给出它自己的输入（届时 `src/gui/**` 就归它了，`SOURCE_DIR_OWNERS` 里已经登记）。
**唯一需要人工的一步**：如果票 13 新增的消费者**不是** `build/*.exe`（例如某个 `.dll` 或放在别处的
可执行文件），必须在 `run_all.guarded_binaries()` 里显式加一行 —— 那是"显式约定"，不是遗漏。

## Comments

### 实现（分支 `impl/t01b-stale-guard`）

* `tests/run_all.py`：新增 `find_ninja` / `ninja_node_path` / `is_under` /
  `BuildGraph`（`-t inputs` + `-t deps`，失败记账进 `tried`）/
  `guarded_binaries` / `iter_source_files` / `newest_file` / `check_binary_staleness`；
  `check_stale_binary()` 重写成按二进制；`SOURCE_DIR_OWNERS` 登记目录归属。
  构建描述那条规则（`CMakeLists.txt` vs `build.ninja`）与 `--allow-stale-binary` 语义未动。
* `tests/fake_ninja_for_tests/fake_ninja.py`：测试替身（只实现 `-t inputs` / `-t deps`）。
* `tests/test_run_all_stale_guard.py`：+7 条用例（合成树 5 条 + 真仓库 2 条），原有用例全部保持绿。

### 第二种假红：foreign target（分支 `impl/t22b-stale-guard-foreign-target`）

**现象（tech lead 三步实测，原始日志 `.dsh/t22_probe.out` / `t22-a-build-qt.log` / `t22-b-noqt.log` / `t22-c-qt.log`）**：

    A: MMDM_QT_ROOT=<Qt> cmd //c "tools\build.bat"        rc=0  -> build/mmdm_gui.exe 出现（29184 B）
    B: touch src/gui/main.cpp ; （不设 MMDM_QT_ROOT）cmd //c "tools\test.bat"
       rc=3  ← 假红
       [FAIL] 拒绝在陈旧二进制上跑测试：...\build\mmdm_gui.exe 比它的构建输入还旧
              （**构建图不可用 ⇒ 保守判定（src/ 下非文档文件全部算作输入）**：
               graph_status=unknown-target ninja: error: unknown target 'mmdm_gui.exe'）
              exe mtime=16:46:36 < ...\src\gui\main.cpp mtime=16:46:37
    C: 同一次 touch，（设 MMDM_QT_ROOT）cmd //c "tools\test.bat"   rc=0 / Ran 565 / OK (skipped=5)

**根因**：`build/mmdm_gui.exe` 是**上一次带 Qt 配置**留下的产物；这次配置 GUI 是 OFF，它在构建图里
根本不是 target（`ninja -t inputs mmdm_gui.exe` 报 `unknown target`）。旧判定把 `unknown-target`
并进了"构建图不可用 ⇒ 保守"，于是"src/ 下非文档文件全部算作它的输入"，`src/gui/main.cpp` 一被 touch
就判它陈旧 ⇒ 拒绝运行整套用例。后果：同一棵树"带 Qt 建过一次、之后不带 Qt 跑"就**永久**被挡住
（除非每次设 `MMDM_QT_ROOT`），而票 13～20 天天要动 `src/gui/**`。

**判据（把"我不知道"和"确定的事实"分开 —— 三态）**：

| 构建图问下来的结果 | 怎么办 |
|---|---|
| `-t inputs <exe>` **成功**（target 在） | **照旧守卫**：比它自己的输入（盲区保护不变） |
| 报 **unknown target**，而图里**有别的节点** | 这个 exe **不属于这次配置** = 确定的事实 ⇒ **不守卫**，但**必须**打一条 `[WARN]` 点名文件与原因（**绝不静默忽略**） |
| 构建图**真不可用 / 不完整**（`build.ninja` 不在、`-t deps` 零行…） | **保守**（src/ 下非文档文件全算输入）+ 打印试过的一切 |
| 报 unknown target，而图里**一个节点都没有**（build.ninja 是空的 / 被改坏） | 不是"确定的事实"而是"我不知道" ⇒ **保守** |

**实现**：`BuildGraph.inputs_for()` 的三态判定；`check_binary_staleness()` 的 `mode` 从两态变
`graph / foreign / conservative`；`FOREIGN_WARNING` 由 `main()` 打到 stderr（拒绝时也打）；
"构建描述 vs build.ninja"那条规则只跟**受守卫**的二进制比（foreign 的不是这次配置的产物）。
另加 `BuildGraph.target_nodes()` / `mentions()`（`-t targets all`）：兜"目标名不是 basename"
的形态（图里有同名节点但 `-t inputs` 认不出 ⇒ 退成保守，盲区优先），并用来区分"图是空的"。
还顺手滤掉 `cmd.exe` AutoRun（本机 `chcp 65001`）塞进 stdout 的 `Active code page:` 噪声行 ——
真 ninja 是 .exe 不会被塞，测试替身是 .cmd 会被塞，不滤的话它会被当成**一个节点**（把空图变成"非空图"）。

**反证（合成树 + 假 ninja，不需要 Qt；同一棵树跑"旧实现 / 新实现"）**：

* `ev-foreign`（`mmdm_gui.exe` 在盘上、**不在图里**）：旧实现 `rc=2`（假红，正是 lead 的 B 形态）；
  新实现 `rc=0` + `Ran 1 test` + `[WARN] ...mmdm_gui.exe **不是当前构建图的 target**（ninja: error: unknown
  target 'mmdm_gui.exe'）... 不参与陈旧判定`。
* `ev-blindspot`（`mmdm_gui.exe` **在图里**且比输入旧）：旧 `rc=2` / 新 `rc=2` —— 盲区保护没松。
* 另有用例钉住：foreign 不许**遮蔽**别的二进制的真陈旧（`rc=2` 且仍打 WARN）；图"一个节点都没有"时
  不许叫 foreign（保守 + 说清）。
