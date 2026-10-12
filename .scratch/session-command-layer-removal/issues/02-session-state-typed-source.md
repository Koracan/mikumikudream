# 02: 会话状态那一份有类型的来源

**What to build:** 会话状态那一份（有没有会话/模型/动作、它们的路径与名字、当前帧与帧范围、选中的骨、撤销深度与游标、物理 profile 与子步、预览那一格…）由一个**有类型的来源**给出：一份结构与枚举，加**唯一**一个"结构 → 数据文本"的序列化点。旧的那处手拼作废，交出来的文本逐字不变。

**Blocked by:** 01.

**Status:** landed（落地：main `4074b3c`；本票一笔 `f497b1c`。tech lead 复核：自跑一遍快档 2406/0；另拿 main 的 mmdm_gui.exe 与这边的 exe 跑同一条 window_probe，KEYS 顺序 / VALS / evidence / appearance / digest / window 六处逐行相同 ⇒ 文本逐字不变这条我自己验过，不只靠既有判据。验收帐见 Comments）

- [x] 那份数据的形状只写在一处（结构 + 枚举）；从结构导出文本只有一个点。
- [x] 同一条请求交出来的文本与改动前**逐格相同**。
- [x] 读这份文本的既有判据全绿（它们读的还是同一份文本）。
- [x] 那处手拼不再存在，也没有第二处拼同一份数据的地方留下。

## Comments

票 02（分支 `sclr/impl`）—— 会话状态那一份有了一处**有类型的来源**，交出来的文本逐字节不变。

### 落地形状

* **新文件** `src/operators/session_state.h` + `.cpp`：一份结构（`SessionState` = 信封三格 + 会话自己那 22 格 + `SessionEvidence/Appearance/Digest` 三族）、一个枚举（`SessionCell` 给每一格一个身份）、一张**声明表**（`session_state_cells()`：名字 + 时机，顺序就是键序），以及**唯一**一个"结构 → 数据文本"的序列化点（`session_state_text()`）。序列化点**照声明表**逐格走（`cell_is_there` 判时机、`cell_value` 给值），所以手加一格是加不进去的（要加就得动声明表，而那张表与文本两向被判据对账）。
* **住哪一层**：住算子层。这份数据说的是**会话**的形状，而算子层持有会话与全部实现、四类前端都是它的读者；住 src/gui 会把形状关进一个不链 Qt 就用不了的单元（`mmdm.exe` 与算子层的判据读不到它），住 src/cli 等于让一个前端拥有所有人共用的形状。这一点是**链接期**说了算的：票 02 的器械二进制只链 `mmdm_operators`（不链 Qt），谁把它搬进 src/gui，那条目标就编不出来。
* **窗口那一侧**（`src/gui/session_executor.cpp`）：`session_state_json()` 变成"现读 + 填空 + 交给那一个序列化点"，那条 `field/flag/num/real` 手拼链整条删掉；`WindowSessionBinding::state_json()` 的 **no-session 答案**（只有信封那三格）也走同一个点 —— 那份答案的文本在器械里逐字节钉住（`{"surface":"probe","has_window":true,"has_session":false}`）。
* **点名要的那三族**不是那 25 格的一部分：它们各有类型，没被点名时对应的指针是空的，那几格**缺席**（不是空串、不是 -1），而且**每一族各判各的指针** —— 时机分族正是下面那件事的修法。

### 一条真红（开发中被快档抓住的）

第一版把三族合成一个"点名才给"的时机：`cell_is_there` 只判"有没有人点过名"，于是**只点名外观**的那一份答案被当成"证据那两格也在"，去读了没被点名那一族的指针 ⇒ 窗口进程访问违例（`rc=3221225477`），`tests/test_92 / 102 / 104 / 105 / 115 …` 一整批红（`ConnectionResetError`）。修法是把时机按族分开（六个值），并且**判据按族各单独驱动一次**：只点名一族时，别的族一格都不许有（`test_a_reading_nobody_named_is_absent_and_the_ones_named_are_there`）—— 这条红正是它要钉住的坏法。

### 判据

* 新器械 `tests/test_123_session_state_shape.cpp`（目标 `session_state_shape_test`，只链算子层）：把七份填好的结构喂给那个序列化点（常规 / 无会话对象 / 三族各单独一份 / 三族齐 + 关于某一帧 / 三族齐 + 与帧无关），文本原样打出来。
* 新判据 `tests/test_123_session_state_shape.py`（12 条）：声明表**从产品源码里读**（与 `read_declared_session_commands` 同一种读法，且"解析器跳过一行"要红），与七份文本逐格对账（两向 + 顺序）；25 格 / 信封 3 格 / 三族 2+5+3 格；前端那个文件里不再有那些格子名（反证：往一份副本里塞一格必须被点出）；反证常驻（少声明一格 / 多声明一格 / 换序 / 把一族声明成"永远在"）。
* **逐字节不变**由既有判据作证（它们读的就是这一份文本，且一条都没改）：快档 2402 条全绿；`tests/test_105` 那一跑打出来的常规答案键集就是那 25 格。

### 验收

```
mise run build            -> [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\sclr\build\mmdm.exe
mise run test --tier fast
[RESULT] passed 2402, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 397 cases (run them with: mise run test --tier full); self-test tier 260 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
```

（快档收集集 2390 → 2402，多出来的 12 条正是新模块那 12 条。）

另外两条（因为动了测试机器那两张表）：`mise run test --tier self-test --no-build` ⇒
`[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0`；`mise run portable-build` ⇒ `[OK]`（新目标在便携构建里也编得过）。全量档没跑（本次验收不要求；它跑的是同一份代码 + 便携那份产物）。
