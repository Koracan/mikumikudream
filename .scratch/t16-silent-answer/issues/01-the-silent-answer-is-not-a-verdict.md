# 01: 一次"判定否"不许什么都不说，而且那句话必须送到

**What to build:** 一条判据读到"判定否"时，它读的只能是**产品自报的答案**：退出码 + 产品自己点名下
那份报告（`gizmo_dump --output`）里的理由。三处一起对齐：

1. **产品负责说的那句话**：`src/session/gizmo.cpp` 的拖拽 deviation 句点名**是哪条注入缝开了这个
   窗口**（`$MMDM_GIZMO_FLIP_AXIS=x` / `$MMDM_GIZMO_IGNORE_CONSTRAINT=1`）—— 它的三个同族
   （拾取 `src/session/selection.cpp:319`、手柄命中 `src/session/gizmo.cpp:622`、写回绕过）早就在
   理由里点自己的缝，只有拖拽这一条没点。名字只有一处来源：读缝的那一处（`begin_drag`）。
2. **产品不许交一次说不出理由的"否"**：`src/operators/registry.cpp` 的 `call_operator()` 是答案
   成形的那一处 —— 一个 `ok=false` 而答案里一行为空的答案，由这一层补一行点名"这个算子的答案里
   没有理由"（它不替算子编理由，它只说这件事）。反证缝 `$MMDM_OPERATOR_SILENT_ANSWER=<算子名>`
   只把那个算子的答案行剔掉（只开窗口、不改任何别的格、缺省不存在）。
3. **产品不许交一次送不到的"否"**：`src/cli/main.cpp` 的 `run_operator_command()` 印完答案只看
   `std::cout` 的状态就返回退出码 —— 写不出去时它会**静默地**判 1。`--data-dir` 那一支早就不许这
   样（`the_answer_went_out()`），算子这一支跟上：送不出去 ⇒ 具名拒绝（rc=2，理由点名"答案没能写
   到 stdout"）。反证缝 `$MMDM_OPERATOR_ANSWER_FAULT=drop|drop-late`，与
   `$MMDM_DATA_DIR_ANSWER_FAULT` 同形。

判据那一半：`tests/test_16_selection.py` 里那些"注入必须被抓住并点名"的臂改成读**报告里的理由**
（跑之前那份落点先删掉 ⇒ 跑完之后它在，只能是这一跑写的），"什么都没回来"记**判不了**
（`NotJudged`），既不是绿也不是产品红。

**Why:** 现场 `20261017T164309Z-fast-j14` 的第 1543 行：`test_ignore_constraint_injection_is_caught_and_named`
红在 `AssertionError: 'MMDM_GIZMO_IGNORE_CONSTRAINT' not found in ''` —— 退出码 1（判据自己校验过）
而 stdout、stderr **两路都是零字符**，耗时 0.076 s（同一颗 exe、同一天，别的全量里同一个用例
0.140~0.736 s，最小值 0.140 s）。这条用例断言的字符串当时只存在于**转录**那条通道上
（`begin_drag` 的 WARN note → `run.log` → `gizmo_run_summary` → stdout），答案里没有它。于是
"产品否了但没点名"与"这一跑根本没有答案"在判据这一头是**同一件事**，而它们该有的结局差别很大：
前者是产品红，后者是这一趟没判。

**Status:** done

- [x] 拖拽 deviation 句点名注入缝（名字只在 `begin_drag` 出现一次）
- [x] `call_operator()`：判定否而答案一行都没有 ⇒ 补一行点名（+ 反证缝 `$MMDM_OPERATOR_SILENT_ANSWER`）
- [x] `run_operator_command()`：答案送不出去 ⇒ 具名拒绝 rc=2（+ 反证缝 `$MMDM_OPERATOR_ANSWER_FAULT`）
- [x] `test_16_selection.py` 的"抓住并点名"臂读报告里的理由；没答案 ⇒ `NotJudged`
- [x] 反证臂各自有判据（缺省不存在 / 只开窗口 / 弄坏就红）
- [x] `mise run test --pattern 'test_16*' -j 14` 连跑三次绿；全量快速档绿；`--pattern 'test_140*'` 绿

## Comments

### 机制（一句可证伪的话）

> **这条红读的是转录，而转录是这一跑唯一会"整段没到"的通道**：判据断言的
> `MMDM_GIZMO_IGNORE_CONSTRAINT` 只出现在 `src/session/gizmo_session_ops.cpp:128-130` 那句
> WARN note 里（→ `run.log` → `src/session/gizmo_run.cpp:473-476` 的 `gizmo_run_summary` →
> `src/cli/main.cpp:189-192` 的 stdout），而**答案**（那份 JSON 报告，`src/session/gizmo_run.cpp:351-352`
> 的 `error`/`violation`）里没有这个词 —— 因为 `src/session/gizmo.cpp:329-337` 的 deviation 句
> 只写"请求的数学 vs 实际用的轴/约束"，不点名是哪条缝（同族的 pick / hit / edit-bypass 三条都点名）。
> 于是当那一次子进程在把答案印出来之前就没了（-j 14 下真的发生过），判据拿到的三格
> （rc=1、两路零字节、几乎不耗时）与"产品判定否且一个字都没说"**逐格相同**，它就把"这一趟没有
> 答案"读成了"产品没有点名"。

可证伪：**同一颗 exe**，把进程在它印答案之前收掉（`proc.terminate()`），三格与那次红逐字同形 ——
实测 0.02 s 收掉：`rc=1 stdout=0 chars stderr=0 chars`；0.06 s 收掉：
`rc=1 stdout=0 chars stderr=0 chars elapsed=0.072s`（那次红是 0.076 s）。反过来，
`gizmo_dump` 今天**没有**任何一条"判定否而 stdout 为空"的出口（实测三种失败形状：模型文件不在 /
不给 --model / --output 落到不存在的盘 —— 全是 rc=1 且 stdout 341~6921 字节），所以产品那一侧
"说出了一次空话"这条路不存在，"答案整段没到"是唯一活下来的解释。

### 三个方向各查到底

- **(a) 产品交了一次"什么都没说的判定否"：不成立。** `gizmo_dump` 的 `execute`（`src/session/gizmo_dump_operator.cpp:305-385`）
  每一条出口在返回前都至少 push 一行：报告写失败有 FAIL 行（:325-329）、写成了有 "the JSON landed"
  （:336）、`!run.ok` 有 `run.error`（:366-369，而 `run.ok=false` 只在 `run.error` 非空时出现 ——
  `src/session/gizmo_run.cpp:178-181`；会话开不起来那条路也一定带前缀，
  `src/session/gizmo_session.cpp:512-517`）。refuse 那一档是 rc=2 且走 stderr，与 rc=1 不同形。
  实测三形状（见上）全部有 stdout。**这条路的结论：产品行为在这条用例上不坏，坏的是"一次判定否
  必须说得出理由"这条不变量没有被任何一层钉住**（所以照 (a) 的处方补上，见 What to build 2/3）。
- **(b) 答案产出了但被判据丢了：这一半是真的。** `run_cli`（`tests/test_16_selection.py:76-93`）
  用 `capture_output=True` 收两路，把 `returncode` 当判定、把 `stdout+stderr` 当理由。管道本身不会
  丢字节（`communicate` 边读边收，7367 字节照收），但**产品印答案时从不核对它出去了没有**
  （`src/cli/main.cpp:189-192` 只 flush、不查 `std::cout`），所以"答案没到"在产品这一侧也没有一句
  话 —— 这是同一个洞的另一半，一起补（What to build 3）。
- **(c) 判据的启动臂换了行为：不成立。** `env` 是 `dict(os.environ)` 加上 PATH，注入名单逐条 pop
  再按本次实验重设（:83-91）；`cwd` 固定 `ROOT`；落点是 `build/test-tmp/t16-selection/`（每模块一份，
  `tests/tmp_root.py:24-33`），同名文件是**上一趟**的残留 —— 它只影响 `data`，不影响被判的两路文本；
  `require_miku()` 返回的那份 pmx 只读不改。同一模块里前一条用例（flip）在同一份环境里 0.230 s 正常
  回来，说明启动臂本身没换。

### 这条红为什么与负载有关（不是"随机的"）

卡的是**两个都只在忙的时候才成立的条件的乘积**，而它俩各自都不该进判决：

1. **一次子进程被收掉**：-j 14 的一趟快速档起 191 个块、几千次短进程（模块自己的窗口/命令行子进程
   与运行时收尾都在里面）。产品印答案的那一句是**最后一步**，前面已经花掉 ~0.18 s（模型读 19.5 ms +
   两遍装配 + 一次 eval）—— 机器越忙这个窗口越长，窗口越长"在答案出去之前被谁收走"的机会越大。
   现场那 0.076 s 正好是"还没走到印答案那一步"：同一颗 exe 在空闲机上跑同一份请求是 0.176~0.184 s。
2. **判据把'没答案'读成'产品否了'**：`returncode == 1` 与"两路零字节"这两格，被杀的子进程
   （内核给 1）与产品的判定否（产品给 1）**逐格相同**。于是第 1 条那个纯机器事件变成了一条关于
   产品的判词。

两个条件去掉任何一个，这条红都不存在：产品侧（理由进答案 + 答案必须送到 + 判定否必须有理由）把
条件 2 从"产品可能什么都不说"变成"不可能"；判据侧（读报告 + 没答案记判不了）把条件 1 从"判词"降级
成"这一趟没判"。**这就是它从此不依赖负载的意思**：负载只影响"这一趟能不能判"，不再影响"判成什么"。

### 反证与证据

- 形状实测：`proc.terminate()` 于 0.02 / 0.04 / 0.06 s ⇒ `rc=1, stdout 0 chars, stderr 0 chars`,
  0.06 s 那一次 elapsed 0.072 s（现场 0.076 s）。
- 产品的三条失败形状实测各有 stdout（341 / 405 / 6921 字节）⇒ "判定否而零字节"在产品侧不存在。
- 反证臂（新）：`$MMDM_OPERATOR_SILENT_ANSWER=gizmo_dump` ⇒ 那个算子的答案行被剔掉 ⇒ 答案里只剩
  registry 补的那一句点名（rc 仍是 1，答案非空）。缺省不设 ⇒ 逐字节不变。
- 反证臂（新）：`$MMDM_OPERATOR_ANSWER_FAULT=drop` ⇒ 答案一个字都印不出去 ⇒ **rc=2 + 具名拒绝**
  （理由里点名"答案没能写到 stdout"），而不是"判 1 配零字节"；`drop-late` ⇒ 前几行到了、最后一行
  没到，同样具名拒绝并点名是最后一行。
- 反证臂（新）：把拖拽 deviation 句里点名缝的那一段删掉 ⇒ `test_16_selection` 的两条"抓住并点名"
  当场红（理由里说报告没有点名那条缝），恢复后绿。

### 同形的读取臂（改了哪一处、还剩哪一处）

`tests/test_16_selection.py` 里六条"注入必须被抓住并点名"的臂**共用同一个读取口**
（`gizmo_dump()` + 从报告里取理由），一处改完全部跟走：pick 两条、drag 拒绝一条、drag 两条注入、
写回绕过一条。它们的产品侧理由今天都已经点名自己的缝（`selection.cpp:319`、`gizmo.cpp:622`、
写回的 `$MMDM_EDIT_BYPASS=direct-write`），所以判据这一侧一改就成立。

同一个形状在别的模块还多（`git grep -n "proc.stdout + proc.stderr\|stdout + proc.stderr" tests/`
数得出来）：它们的判词、产品那一侧该说的那句话与修法**各不相同**（有的根本没有报告可读），
**不在本票射程**。本票只钉住与这条红同源的那一个读取口（`tests/test_16_selection.py` 的
`gizmo_dump()` / `the_answer()`），一处改完这个模块的六条臂全部跟走 —— 别处要抄的是这个形状：
**读产品自报的那份报告，没答案就记"判不了"**，不是"捕获到的那段文本恰好还在"。
