# 02: 上传账答出这一拍重建了什么

**What to build:** 每条上传记录多几格：这一拍新建了几个顶点、索引、材质、世界线缓冲，上传了多少顶点与索引字节，以及凭什么跳过；再来一条具名读数把这些格答出来，走已有的那条路。旧格一个都不改义。

**为什么它是真事：** 今天产品里没有任何东西数 GPU 缓冲的创建，也没有东西能回答"没变的东西有没有被重传"。后面四张票（共享几何、按身份跳重建、相机短路、物理少做活）都要靠这几个数证明自己，否则它们只能靠墙钟，而墙钟按纪律只记不判。

**Blocked by:** 无（可以立刻开始）

**Status:** resolved

- [x] 每条上传记录多出上面那几格；旧格（上传次数、首末身份、这一批的顶点字节）一个都不改义——顶点字节照旧是整条流。
- [x] 一条具名读数把这些格答出来（走已有的那条路，不新开一路），并带上"这一批是什么身份"。
- [x] 无头宿主上照旧具名拒绝，不假装有上传。
- [x] 反证：故意把某一格填错，读它的判据必须红并点名读到的数。
- [x] 撞到的既有判据在同一票里改期望并补反证（真窗口那一条解析上传账文案的判据，读数文案变长之后仍要判得出条数）。

## Report

### 建了什么

- 新格住在 `UploadFacts`（src/session/app_session.h）：这一拍新建了几个顶点 / 索引 / 材质 / 世界线缓冲、真的传了多少顶点与索引字节、凭什么跳过。
- 事实只有一处来源：渲染核心（src/gui/render_core.cpp 的 `upload()`）数自己建了几个缓冲、传了多少字节、有什么没有放进去；视口控件（src/gui/viewport.cpp）把它抄进每一条上传记录；窗口那一层（src/gui/shell.cpp）把最后那一条交给会话；会话（src/session/app_session_view.cpp 的 `note_viewport_ledger`）把它答成那句话。
- 具名读数还是那一条路：`upload_ledger` 那条窗口算子的答案（探针里 `ledger` op 的 `message`）。原来的句子后面接一段：`this batch identity=... created_vertex_buffers=... created_index_buffers=... created_material_buffers=... created_world_line_buffers=... uploaded_vertex_bytes=... uploaded_index_bytes=... skipped=...`。
- 旧格一个都没动：条数、首末身份、这一批的顶点字节（仍是整条流）、索引字节、实例数、帧号。
- 无头那一份照旧具名拒绝：`platform=offscreen` 与缺接口层那两句话一个字没改，也不假装有过上传。
- 没有碰本票以外的文件：`MainWindow::ViewportLedger`（src/gui/shell.h）没有加字段——新格跟着最后那一条上传记录一起走，不必再抄一份。

### 判据

tests/test_62_viewport_timeline_binding.py 里加了一条 `UploadLedgerCellsTest`（真窗口那一份）：读 `ledger` op 的答案里那几格，与批身份里的实例数、顶点数、索引数对账；顶点字节那一格另外对一次整条流（顶点数 × 顶点流的步长 32，索引 × 4），证明旧格没改义。反证是喂一份填错的新格（`created_vertex_buffers=99`）给同一个判读函数：它必须红，并点名读到的数。

### 反证：红 → 修好 → 转绿

把渲染核心里那一格故意填错（`created_vertex_buffers += 7`），重编，跑那一条判据：

```
FAIL: test_the_ledger_answers_what_this_beat_rebuilt (test_62_viewport_timeline_binding.UploadLedgerCellsTest.test_the_ledger_answers_what_this_beat_rebuilt)
AssertionError: Lists differ: ['the created vertex buffers cell reads 7, expected 1'] != []
... created_vertex_buffers=7 created_index_buffers=1 created_material_buffers=1 created_world_line_buffers=1 uploaded_vertex_bytes=768 uploaded_index_bytes=288 ...
FAILED (failures=1)
```

改回来（`+= 1`），重编，再跑：

```
test_a_wrong_cell_is_red_and_names_the_number_it_read ... ok
test_the_ledger_answers_what_this_beat_rebuilt ... ok
Ran 2 tests in 2.421s
OK
```

### 验收

- `mise run build` → OK。
- `mise run test -j 4 --pattern test_62_viewport_timeline_binding.py` → 25 cases，0 failed；读数文件 `build/test-results/20261021T162657Z-pattern-j4.txt`（这一模块在全量档名单里，按规矩窄跑它；整档留给收尾）。
- `mise run test -j 4`（快档）→ 3087 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261021T162521Z-fast-j4.txt`。快档不收本模块（它在全量档名单里），所以新格那一条的读数在上面那份 pattern 读数里。
- 没有加任何取钟、等待与时长上界；新格里的数全是产品自己数出来的。

### 给收尾的话

- 控制端口协议号还是 `mmdm.control/6`（src/control/control_port_declaration.cpp，不在本票的文件里）。规格说这一批交付后升到 /7，上传账扩格与相位表变化算同一次交付、票面不各自 bump——那一格留给收尾那张票。
- 新格的结构体住在 src/session/app_session.h（会话那一侧不带 Qt，界面层本来就读这份头）：后来那几张票（按身份跳重建、相机短路）要往同一格里填"凭什么跳过"的理由，就填这一个地方。
