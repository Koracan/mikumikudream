# 14: 读数自带完整性检查（help 页那一族）

**What to build:** `--help <算子>` 那一族的判据**在让读数决定判决之前，先验证读数自己的形状**。今天它们把「一次子调用回来的 help 页」当成完整事实：短了一截（甚至 0 字符）时，判词直接说「产品没有渲染那个参数 / 那段帮助是空的」—— 把一次**读数事故**说成了**产品缺陷**。

**现场（census 的「含糊处」那一节）**：两趟集成读数各一次、复现不出来、形状同一个 —— `20261016T173554Z-fast-j8.txt`（`mmdm --help ik_takeover_probe -> rc=0 (stdout 0 characters in all)`）与 `20261016T174502Z-fast-j8.txt`（`the help of collapse does not render the parameter pmx_ik_fold at all`，该例 0.003 s ⇒ 读数在 `setUpClass` 里一次读完）。排除项与量过的对照都在那一节里。

**Blocked by:** 无（独立小票）

**Status:** ready-for-agent

- [ ] `test_132_typed_operator_parameters.py::TheHelpRendersTheTypeTheExitDeclaresTest` 与 `test_84_api_json_exit.py::TheDeclaredSetsAreTwoWayTest`（以及同一族的读法）：读回一份 help 页之后先判**这份读数自己**是否成形 —— rc、非空、以及**该有的那几行**（例如每个算子至少一条参数行、`params:` 那一段在）⇒ 不成形就点名「**这一次读回来的 help 页短了一截**」（算子 + 拿到多少字符 + 缺了哪些行），**不**说产品坏了。
- [ ] 不成形**不等于红**：那一格是「这一次判不了」—— 按本 feature 的口径落 `undetermined`（`tests/run_all_collect.py` 的码表：没有 fail/error 而有 unknown ⇒ 整跑 rc=3 / 入口 7），不是判产品为否。
- [ ] 反证（红 → 绿，两条）：①把「成形检查」拿掉、喂一份**截短的** help 页 ⇒ 判词回到「产品没渲染那个参数」（这就是今天的样子）；②把检查装回去 ⇒ 同一份截短的读数被点名成「这次读回来的短了一截」而不是产品缺陷。
- [ ] 覆盖不变薄：完整读数下这两条判据今天判的每一件事都要照旧判（参数集合、必填/带值、类型名与出口一致），full/self-test 都不掉例。
- [ ] 窄 pattern 跑绿：`mise run test --no-build --pattern 'test_132_typed_operator_parameters|test_84_api_json_exit|test_84_api_json_documents'` + 两条自检守卫。

**为什么不是「重试就好了」**：重试是这一族明令禁止的（红的判据不许靠重跑收），而这里真正缺的是「读数自己有没有成形」这一步 —— 它是**判据的前提**，不是产品的事实。