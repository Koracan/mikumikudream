# 01: 「进度是流出来的」那条判据的上界左手是个时长读数，与自检档那条守卫冲突

**What to build:** 让 `tests/test_68_export_progress.py` 的 `assert_responsive` 与 `tests/test_140_the_criteria_take_no_time.py` 的规则对齐 —— 二者今天互相否定，自检档因此常年一条红。

**证据**

- 红的那句（`mise run test --tier self-test`，本机）：`[FAIL] test_140_the_criteria_take_no_time…: [CEILING] tests/test_68_export_progress.py:154: assertLessEqual puts an upper bound on the duration-shaped reading 'first_ms'`。
- 冲突的两侧：
  - `tests/test_68_export_progress.py:154`：`assertLessEqual(first_ms * 2, op_ms, …)` —— 判的是「第一次进度事件落在这次烘焙的一半之前」，即**同一次跑内两个时长之比的形状**（流出来 vs 憋到最后一次性抖出来）。它没有绝对的墙钟上界。
  - `tests/test_140_the_criteria_take_no_time.py`：`assertLessEqual` 的左手只要是时长形状就红（`b536f289` 把「只认左手」那条口子写成了这条规则的实现）。左手是 `first_ms * 2` 这样的算式照样被读成时长。
- 与渲染系统那八张票无关（这两份文件都不在它们的改动范围内），是既有红：在一份 `git archive 88fbf3e1` 的干净导出里跑同一条用例，同一句话红。

**Blocked by:** None

**Status:** ready-for-agent

两条候选（择一，写清理由）：

- [ ] 甲：守卫认得「同一次跑内两个时长相比」这种形状 —— `assertLessEqual`/`assertLess` 的两侧都是时长读数时不算上界（那是一个比例，不是天花板），并补一条自检：只有一侧是时长时仍然红。
- [ ] 乙：判据改写 —— 把「第一次事件落在烘焙一半之前」表达成一个非时长形状的读数（例如产品自己报「第一次事件在第几帧之前就到了」），守卫一个字不改。

- [ ] 无论走哪条，`mise run test --tier self-test` 整跑必须绿，且「绝对墙钟上界」这类写法**仍然**红（补一条反向自证）。
