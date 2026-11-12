# 12: 影子树跑一次（工具票，不是判据）

**What to build:** 一支器械，链接新层三个目标，把新层真的跑一遍：开一份会话、按名字调几条已经在新树上的读数、走一次"写视图 → 落地 → 再读"的回路、让口在最外层收尾时结算存储，每一步自报成机读行。

**Blocked by:** 无（新层已经有四条读数与口）

**Status:** done

- [x] 器械 exe 链接 `mmdm_session_next`/`mmdm_operators_next`/`mmdm_host_next` 三个目标，编得过、跑得起来
- [x] 打印机读行：每条读数一行（名字、形状、答案里的关键格）、落地前后视图身份各一行、存储结算一次一句
- [x] 退码照器械约定（0 跑完、2 自报失败）
- [x] **不进 fast/full/self-test 任何一档**，不进 `tests/run_all_collect.py` 与 `window_ledger.py` 的任何登记表
- [x] 不新增判据（没有 Python 判据读它的行）

## Comments

为什么不是 gtest：这一轮判据面刚被清空（271 模块 → 77），而影子树缺的不是判据是一次执行。器械复用仓库已有的形状（`tests/test_*.cpp` + `mmdm_apply_common_settings`），不引依赖、不进档位，票 11 时删掉或改造成新层的第一个真判据。

影子树今天的射程：四条读数（`state`/`phases`/`appearance`/`evidence`）、口与注册表、落地、派生存储、`State`。行模型、摘要、两台机器都还没搬，所以这支器械只跑已有的那部分——它跑得起来，比它跑得多更重要。

器械与读数：上一级目录的 `12-report.md`。
