# 08: 随包的三份文本说清两种预览

**What to build:** 面向 agent 的三份随包文本说清：两种预览的分工、怎么切、缺省是什么、"实时那份不可复现"、以及"先切模式再问"是拿一份可复现读数的最短路。

**Blocked by:** 02, 05, 06

**Status:** done（2026-10-10，分支 rtp/08-packaged-texts）

- [x] 三份文本各自说清：两种预览的分工、切换方式与缺省判据、切到导出那一下会发生什么（同步等一次重放）。
- [x] 说清"实时那份不可复现"，以及"要可复现读数就先切到导出预览"。
- [x] 说清编辑在两种模式下语义一致（写出的字节逐位相同），所以实时预览不会污染产物。
- [x] 说清重置物理做什么、不做什么（不动动作、不动帧号）。
- [x] 一条判据把文档里那段示例**逐字**喂给脚本入口跑通，并与同一会话的端口读数对账。
- [x] 这一族不新增第二份真相：文档里的名字与取值与代码里那一处映射一致。

## 落在哪儿

- `tools/api_doc.py`：会话命令那一族的导语（`API_DOC_SESSION_LEAD`）多三段（怎么切与缺省 /
  切到导出那一下 / 编辑与重置物理），并多一段**原样可跑**的示例（读这一格、切两次、各读回来）；围栏块
  读法抽出一层 `_fenced_examples`（那一族的导语现在挂着**两个**块），新增
  `api_doc_session_preview_example()`（第二个块 —— 判据逐字喂给包装程序的 `py` 的就是它）。
- `tools/skill_prose.md`：简介里多三段（同一批句子）。SKILL 仍然只是简介 + 指针，没有第二张表。
- `tools/control_port_prose.md`：那一节里多三段（同一批句子）；散文里仍然一个数字都没有
  （`control_port_doc.prose_number_problems` 照旧空，`control_port_doc_problems` 照旧空）。
- `tests/test_118_the_packaged_texts_say_which_copy.py`（新，12 条）：三层判据（该说的句子在不在 /
  名字不写第二份 / 文档里那段示例真的跑）+ 每层的反证臂。
- `tests/test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py`：那条"每一句话都要在
  三份里都说"的清单从 **6 条加到 13 条**（票 08 那七句进的是**这一族那一份清单**；既有六条与既有断言
  一字未动、严格度没降；推着动过的数只有这一处，7 条）。
- `tests/run_all_collect.py`：一行冷启预算（`test_118` = **1** 次窗口：一台离屏控制端口
  窗口；三份文本与名字对账那两层是命令行进程）。
- **另一个铺路的改动**：`tools/api_doc.py` 的 `_fenced_example` 改成"取第一个块"，新增的
  `_fenced_examples` 是同一份扫描（既有两个取法共用它，不是第二份读法）。

## 实测读数（机器：Windows-11-10.0.29683-SP0 / AMD64 / 14 cpus）

渲染（`build/mmdm.exe --api-json`，三份都走打包那一趟同一份渲染器）：

| 那一份 | 行数 / 段数 |
|---|---|
| `docs/PYTHON-API.md` | 690 行 / 196 段 |
| `docs/SKILL.md` | 122 行 / 15 段 |
| `docs/CONTROL-PORT.md` | 360 行 / 81 段 |

- 每一份文本里 "<名字> preview" 那个形状读出来的模式名：`['export', 'real-time']`（三份都是这两个，
  一个多的都没有）。
- `--api-json` 那一处（判据按**形状**认：一条会话命令、恰好一个叫 `name` 的参数、闭集非空）：
  `set_preview -> ['export', 'real-time']`。
- 文档里那段示例（`api_doc_session_preview_example` 从渲染出来的文档里逐字读出来的）：
  `['import mmdm', '', 'print(mmdm.session.state()["preview"])', 'mmdm.session.set_preview("real-time")', 'print(mmdm.session.state()["preview"])', 'mmdm.session.set_preview("export")', 'print(mmdm.session.state()["preview"])']`。
- 同一台离屏会话（夹具 `single-joint-pendulum.pmx/.vmd`）：判据先经端口把这一格设到出口声明的第二
  个名字上 ⇒ 示例跑之前端口读到 `'real-time'`；示例印出来 `['real-time', 'real-time', 'export']`；
  跑完之后端口读到 `'export'` —— 三行逐行对上（第一行是**这一台会话**此刻那一格，不是常数）。
- `python tests/test_118_the_packaged_texts_say_which_copy.py`：**12 条全绿**（2.5 s；控制臂与全量
  反证臂都在里面）。
- `python tests/test_108_...py`：**7 条全绿**（13 条 claim × 三份文本 + 两段示例 + 一臂常驻反证）。

## 反证（喂给弄坏的文本 / 弄坏的读数必须红；控制臂先自证真读数本来是绿的 —— 全部在 `tests/test_118` 里）

1. **文本那一层（常驻）**：七条 claim × 三份文本，把满足那一条的那几段整段摘掉 ⇒ 红并点名那条 claim
   （控制臂先自证没摘之前那份文本本来是绿的）。
2. **名字那一层 · 弄坏的文本**：往渲染出来的 `docs/PYTHON-API.md` 末尾塞一句
   `The live preview is the one nobody declared.` ⇒ 红，并**同时**点名 `'live'`（文本写的那个
   名字）与 `set_preview`（它比的那一处声明）。
3. **名字那一层 · 弄坏的读数**：把出口里那个闭集改写成 `live`、用同一批渲染器重渲三份，而散文还写
   着旧名字 ⇒ 红，并同时点名 `'live'`（出口新声明的）与 `'export' / 'real-time'`（文本还写着的）。
4. **名字那一层 · 命令改名**：把出口里那条命令改名为 `set_preview-renamed` ⇒ 红并同时点名两个命令名。
5. **示例那一层 · 弄坏的读数**：把示例印出来的第一行换成出口声明的第一个名字 ⇒ 红并点名它印的
   （`'export'`）与端口读到的那一格（`'real-time'`）。
6. **示例那一层 · 弄坏的文本（印常数）**：把示例第一行换成 `print('export')`，那份**弄坏的文本**原样
   再喂给 `py` 真跑 ⇒ 同一条判据红，点名 `'export'` 与端口的 `'real-time'`。
7. **示例那一层 · 弄坏的文本（切到没声明的名字）**：把示例里的 `set_preview(...)` 换成
   `set_preview('live')` ⇒ 红并点名 `'live'`（出口没声明它）。

## 买下的与没买下的边

- **买下的**：票面六条全部有判据、每条都有反证；三份文本各自在**同一段**里说全那七句；示例从
  **渲染出来的文档**里逐字读出来、经包装程序的 `py` 真跑在**同一台会话**上、与端口读数（之前/之后
  各读一次）对账；模式名与那条切换命令名都不是第二份真相（出口改名、散文没跟着 ⇒ 红）。
- **一条边界（名字那一层读法的形状）**："这份文本用了哪个模式名"读的是 `<名字> preview` 这个形状，
  再减掉一张普通英文词表（`the` / `which` / `that` 那几个）。散文里把模式名换个说法写
  （例如塞进反引号而不带 `preview`）就不在这个形状里 —— 那一条读法读不到它。实际三份文本里每一处
  模式名都落在这个形状里（实测三份都读到且**只**读到那两个名字），所以"出口改名而散文没跟着"照样红；
  改散文的写法时要连那张普通词表一起看（判据自己会把读到的名字印出来）。
- **一条边界（散文仍然写出那两个名字）**：三份文本是给人读的，模式名**必须**写在散文里（ADR-0035
  决定 6）；本票钉的是"写出来的那两个名字 **==** 出口为那条命令声明的那个闭集"，不是"散文里不许出现
  名字"。
- **没买下（本机）**：`tests/test_84b_packaged_api_doc.py` 要打包产物，本机没打包 —— 按惯例响亮
  skip，没有为它去 `mise run pack`。
- **没碰的车道**：票 05b 的 `src/gui/timeline.*` / `src/gui/app_session.*` / `src/physics/*` /
  `src/core/physics_stepper.h` / `tests/test_115_*`、票 07 的 `tests/test_117_*` /
  `tests/test_15_*` / `run_all_collect.py` 里 `test_117` 那一行；
  `src/cli/embedded_python.cpp` **一个字都没动**（那两个名字与拒绝文本本来就声明在那里，本票只是把
  它渲染进散文里点名它）。
- `tests/test_15_*` 与 `tests/test_117_*` 不是本票的文件：没跑也没改。

## 本轮跑过的模块（每条都真跑，退出码 0）

| 命令 | 结果 |
|---|---|
| `mise run build` | 绿（`build/mmdm.exe` 落地） |
| `python tests/test_118_the_packaged_texts_say_which_copy.py` | 12 条全绿（2.5 s） |
| `python tests/test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py` | 7 条全绿 |
| `python tests/test_84_api_json_exit.py` | 103 条全绿 |
| `python tests/test_98_mcp_can_act.py` | 33 条全绿 |
| `mise run test --pattern "test_118_*"` | passed 12, failed 0, errored 0, skipped 0（2.7 s） |

## §10 独立复核（tech lead，合并进 main 之后）

* **源码复核**：只动 `tools/*` 与 `tests/*`，**没有**新增/修改任何 `src/` 代码（两个预览名与那条拒绝文本
  本来就声明在 `src/cli/embedded_python.cpp` 里，本票只是把它们渲染进散文）；三份文本仍然是那三份渲染器
  的唯一产物（`--api-json` 那份声明是名字的唯一来源，散文里不出现第二份取值）。
* **我自己跑过的**（车道工作树里）：`test_118` **12 OK**、`test_108` **7 OK**（家族清单 6 → 13 条之后仍绿）、
  `test_84_api_json_exit` **103 OK**、`test_98_mcp_can_act` **33 OK**。
* **我自己读过的**（不用它的判据：把三份文本渲染出来，逐段读"两份预览"那几段）：
  * 分工：实时 = 你看的那一份（世界带着此刻的状态继续走、**擦洗不重置**、不可复现）；导出 = 交付与判据读的那一份
    （从起始帧跑到你站的那一帧、逐位复现）；"先切模式再问"是拿可复现读数的最短路 ✓
  * 怎么切：入口参数 `--preview` / 会话命令 `set_preview`（设值不取反、不认识的名字具名拒绝、不落回缺省）/
    窗口 View 菜单同一条命令 ✓
  * 缺省：真窗口且画得出来的会话开在实时，其余（含无头）开在导出 ✓（PYTHON-API 与 SKILL 第一段那句
    "export is what a session runs unless it is asked for the other" 是粗说法，**紧接的下一段**给出了精确规则，
    所以我按"同一份文档里说清了"收下 —— 记在这里当一条小瑕疵，不挡合并）
  * 切到导出那一下：**同步**重建 + 从起始帧连续跑到你站的那一帧（**含预滚**）、命令答完才算完；
    切回实时什么都不付、来回一趟导出那份读数原地不动 ✓（与票 05 的实现逐字对得上）
  * 编辑两种模式语义一致、字节逐位相同 ⇒ 实时那份进不了产物；`reset_physics` 丢的是世界历史、
    在"你站的那一帧"上重新播种、不动动作、不动帧号、不进撤销栈，只在实时下做事、别处具名拒绝 ✓
* **合并**：`04301a3`。`test_108` 那份家族清单从 6 条扩到 13 条是**加强**（既有六条与既有断言一字没动）。
* 小整跑见下面那一轮（`test_118 / 108 / 84 / 98 / 59 / 87`）。
