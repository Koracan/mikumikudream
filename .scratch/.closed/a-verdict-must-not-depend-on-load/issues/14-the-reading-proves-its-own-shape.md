# 14: 读数自带完整性检查（help 页那一族）

**What to build:** `--help <算子>` 那一族的判据**在让读数决定判决之前，先验证读数自己的形状**。今天它们把「一次子调用回来的 help 页」当成完整事实：短了一截（甚至 0 字符）时，判词直接说「产品没有渲染那个参数 / 那段帮助是空的」—— 把一次**读数事故**说成了**产品缺陷**。

**现场（census 的「含糊处」那一节）**：两趟集成读数各一次、复现不出来、形状同一个 —— `20261016T173554Z-fast-j8.txt`（`mmdm --help ik_takeover_probe -> rc=0 (stdout 0 characters in all)`）与 `20261016T174502Z-fast-j8.txt`（`the help of collapse does not render the parameter pmx_ik_fold at all`，该例 0.003 s ⇒ 读数在 `setUpClass` 里一次读完）。排除项与量过的对照都在那一节里。

**Blocked by:** 无（独立小票）

**Status:** landed（5e2b5366）

- [ ] `test_132_typed_operator_parameters.py::TheHelpRendersTheTypeTheExitDeclaresTest` 与 `test_84_api_json_exit.py::TheDeclaredSetsAreTwoWayTest`（以及同一族的读法）：读回一份 help 页之后先判**这份读数自己**是否成形 —— rc、非空、以及**该有的那几行**（例如每个算子至少一条参数行、`params:` 那一段在）⇒ 不成形就点名「**这一次读回来的 help 页短了一截**」（算子 + 拿到多少字符 + 缺了哪些行），**不**说产品坏了。
- [ ] 不成形**不等于红**：那一格是「这一次判不了」—— 按本 feature 的口径落 `undetermined`（`tests/run_all_collect.py` 的码表：没有 fail/error 而有 unknown ⇒ 整跑 rc=3 / 入口 7），不是判产品为否。
- [ ] 反证（红 → 绿，两条）：①把「成形检查」拿掉、喂一份**截短的** help 页 ⇒ 判词回到「产品没渲染那个参数」（这就是今天的样子）；②把检查装回去 ⇒ 同一份截短的读数被点名成「这次读回来的短了一截」而不是产品缺陷。
- [ ] 覆盖不变薄：完整读数下这两条判据今天判的每一件事都要照旧判（参数集合、必填/带值、类型名与出口一致），full/self-test 都不掉例。
- [ ] 窄 pattern 跑绿：`mise run test --no-build --pattern 'test_132_typed_operator_parameters|test_84_api_json_exit|test_84_api_json_documents'` + 两条自检守卫。

**为什么不是「重试就好了」**：重试是这一族明令禁止的（红的判据不许靠重跑收），而这里真正缺的是「读数自己有没有成形」这一步 —— 它是**判据的前提**，不是产品的事实。
### 授权与裁定（2026-10-17，lead 收进票面）

开工时作者发现一处**口径缺件**并报上来：**判据没有「我这一条不判」这个出口**。一条用例的判决只有 pass / fail / error / skip / unknown 五种，而一条用例变成 unknown 只有「它所在的块/模块结论作废」这一条路（`run_all_report.classify` 的 worker rc≠0 / drift / mismatch / unattributed、`module_void_note` 的声明坏了 / 冷启超预算、以及停滞检测杀块）。判据模块自己说不出一句「这一次我判不了」。

所以本票的授权扩到**那份 per-case 未判定出口**（作者估约 10 行，三份 `tests/run_all*.py`），按**第二笔提交**落地（与本票的读数成形检查分开）：

- 出口要**具名**：判据走一条点名 API（抛一个具名异常 / 调一个具名函数），理由串**进那条 `[CASE]` 行**（`status=unknown` + reason），于是整跑按 03 的码表落 `no verdict`（rc=3 / 入口 7）—— 不新造第二条交账通道。
- **只给「这次读数不可信」用**，不许给「产品看着不对但我不确定」用：判据知道产品错了就必须判红。这一条写进出口自己的注释里，review 时按它查。
- 反证两向：①走这条出口 ⇒ 那一条记 unknown 并带上理由、整跑 no-verdict；②真判据与真产品较劲时照旧红（不许被这个出口吃掉）。
- 与 11 / 15 的分工：11 加的是 `SELF_TEST_ONLY` 那一行、15 动的是「收整棵进程树」，都在 `run_all*.py` 上，但落在不同 hunk；本票先落，15 排在它之后。

另一处口径确认（作者问的）：**`--help <算子>` 的 rc≠0 也算「这次读回来的短了一截」**，判词里照写 rc；若产品哪天开始拒 `--help <算子>`，`test_27` 那条「每个算子名都要 rc=0」仍是红并点名它，那条路不会丢。

还有一处我认它的设计：**成形检查用读数自己的自洽**（这一页 usage 行里列的 flags 与 `params:` 段的行必须是同一个集合 —— 渲染器两处遍历同一个 `op.params`，一次**完整**读数里它们不可能不同），而不是拿机读出口当期望值。这才分得开「产品少渲染了一个参数」与「这一次读回来少了字节」。
## tech lead 复核与收账（前两笔 landed；第三笔在飞）

**Status: landed（前两笔）** —— main 上 `24e6c266`（读数成形检查）+ `a861abb5`（逐用例的「这一次判不了」出口）。**第三笔在飞**：把那个信号搬进一个**共用的小家** + 把端到端常驻臂搬进自检档（我拍的，见下）。

- **它建起来的两件事**：①**读数自带成形检查** —— `api_json_support.require_well_formed` 是唯一抛出点，判的是**这一页自己自洽**（usage 行列的 flags == `params:` 段的行；rc / 非空 / 以换行结尾 / 两段都在 / 段里没有读不懂的行），短读时判词逐字是「*the help page this run read back came back short: … this run's reading is what came up short; nothing about the product was judged here*」，把**读数事故**与**产品缺陷**分开；②**逐用例的未判定出口**（`NotJudged`）—— 那一格记 `unknown` 并带**整句理由**（`[CASE] … status=unknown reason=…`）、转录多一组 `[NOT-JUDGED]`、整跑按 03 的码表落 `no verdict`（3 / 入口 7），**没有第二套账、没有新字段、没有格式改动**。
- **我复核了它的三条反证**（它给的是逐字原文）：①剪短一页 ⇒ `unknown=2` + 头部 `verdict = no-verdict` + 入口那句「this run produced no verdict … not 'the tests failed'」，那一格的理由**点名了 census 那条现场的 `pmx_ik_fold`**；②一份**完整**读数里真分歧 ⇒ 照旧 `fail` 并点名参数（**检查不许吃掉真红**）；③拿掉检查 ⇒ 判词回到今天那句「产品没渲染」—— 正是要修的形状。
- **我拍的（它问的四件）**：
  1. **端到端常驻臂归自检档**：`tests/test_84_api_json_exit.py` 是**产品**判据模块，不该住在那里 —— 搬进 `test_run_all_*` 那一族的自检模块（含 `SELF_TEST_ONLY` 行），做成**端到端**形状（假仓库里一条判据抛 `NotJudged` ⇒ 那一条记 unknown 带理由 ⇒ 整跑 no-verdict），不只是路由那一半。
  2. **逐条理由不上 stdout**：理由已经在三处（`[CASE]` 行、转录 `[NOT-JUDGED]`、`[RESULT]` 那句），读者用 `failures` / `modules` 按需打印；stdout 只给摘要与指针（03 特意没让它膨胀）。**不动 `run_all.py`**。
  3. rc≠0 算短读：**确认**（且 `test_27` 那条「每个算子名都要 rc=0」仍在，产品哪天拒 `--help` 它照样红并点名）。
  4. **新引入的依赖方向要改**：判据侧（`api_json_support` 与 `test_84_api_json_exit`）现在 **import 机器那半**（`run_all_collect` / `run_all_report`）—— 箭头指反了：runner 的代码会进产品判据的 import 闭包，机器那半一改就可能弄坏产品判据，而票 11 那张「哪些文件可以取时间」的名单也会跟着糊。改法：给这个信号一个**共用的小家**（只放 API），让机器那半从那里 **catch**、判据从那里 **raise** —— 箭头是「判据 → 共用小家 ← 机器那半」，**没有判据模块 import 机器那半**。第三笔里带证据。
- **集成读数**：见票 11 那一节（同一趟门：自检 `344/0`、快档 `2783/0`）。