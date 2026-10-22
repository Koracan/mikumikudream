# 03: 批次共享资产几何，顶点流原地覆写，交接只移动

**What to build:** 装配多出一个不可变的资产几何对象（索引流 + 材质段），每个资产版本一份、按共享所有权持有；批次里顶点流自有并在会话侧常驻输出里原地覆写；交给窗口时只移动不复制；命令的答案里不再装几何字节。

**为什么它是真事：** 索引流那 1.5 MB 与四十段材质在一个拍里根本不随时间变，现在每拍复制一遍；交接那一下又把这批几何整份复制一次（约 4 MB 每拍）。用户看到的就是"一拍 32–35 ms"里那几毫秒，而它们买不回任何新事实。

**Blocked by:** 01（词先定）、02（"命中/失效"要靠那几个数读出来）

**Status:** done

- [x] 换模型之后新旧资产几何不是同一份（同一个资产版本内是同一份）。
- [x] 撤销一次：索引与材质命中、顶点流失效（用 02 的格读出来）。
- [x] 换动作：索引与材质命中、顶点流失效（用 02 的格读出来）。
- [x] 一次点名请求仍恰有一次交画面（这条读数照旧每拍/每请求一次，去重不许把它吃掉）。
- [x] 外观读数与视口 dump 的记账格含义不变：顶点与索引仍是整条流，材质段仍是首尾相接的一资产一段；身份文本一个字不改。
- [x] 反证：让装配每拍仍复制索引流，上面那条"撤销之后索引命中"必须红。

## Report

### 装配那一侧现在有什么

装配多出一个对象：**资产几何**（索引流 + 材质段，不可变，`std::shared_ptr<const AssetGeometry>` 持有，每个资产版本一份）。批次（`ViewportInstanceData`）不再拥有那两样字节，它**指向**那一份：

- `ViewportInstanceData::geometry` 是那份共享对象（共享所有权）；`indices` 与 `materials` 是它的视图（不拥有字节）。
- 顶点流这一半住在会话侧常驻的那块缓冲上（`ViewportAssembly::vertex_buffers`），尺寸不变就原地覆写，不每拍重新分配。
- **资产身份**（`AssetIdentity`：源路径 + 源字节数 + 顶点 / 索引 / 材质段数）是"这是哪一份资产"的答案，它不进批次身份文本（那八格一个字没改）。

一份资产重新读进来（换动作会把模型重读一遍）仍然是同一个身份，于是仍然是同一份资产几何；换一份资产就是另一份。

### 改了什么（逐个文件）

- `src/session/viewport_scene.h`：新的类型 —— `VertexStream`（顶点流，住在共享缓冲上）、`IndexStream` / `MaterialSegments`（资产几何里那两样的视图）、`AssetGeometry` + `AssetGeometryRef`、`AssetIdentity`、`AssetGeometryCache`（常驻缓存：同一份资产身份之下共用同一份几何）、`ViewportAssembly`（会话侧常驻的装配输出）；`ViewportInstanceData` 改成指向那份几何；`ViewportScene` 多两格（`asset_geometry_id` 与 `asset_geometry_reused`）。
- `src/session/viewport_scene.cpp`：`fill_materials` 拆成 `build_material_segments`（进资产几何，每个资产版本一次）与逐实例的贴图；新增 `write_vertex_stream`（原地覆写常驻缓冲）、`asset_identity_of`、`AssetGeometryCache::geometry_for`；`fill_instance_data` 改成接那份几何与那条顶点流；会话那一侧的装配搬进 `assemble_viewport_scene`（带常驻输出），`build_viewport_scene_from_session` 变成它的一次性外壳（那一处实现只有一份）。
- `src/session/app_session.h`：`AppSession` 多一份常驻的装配输出（`resident_assembly_`）与两格读数（`asset_geometry_id()` / `asset_geometry_reused()`）。
- `src/session/app_session_view.cpp`：`assemble_viewport()` 装配进那份常驻输出；外观读数那句话多报两格（`asset_geometry_id=` 与 `asset_geometry_reused=`）；上传账那条读数把装配那一半的理由填进 02 留的那一格 `skipped`（"凭什么跳过"：同一个对象 = 索引与材质命中；新的一个 = 它们重建过）。
- `src/gui/shell.cpp`：交画面改成**只移动**（`hand_over_session_scene(ViewportScene &&)`，`set_scene(std::move(next))`）；答案那一批交出去的是它的一份**句柄**拷贝（答案要留着它：读它的那几格在交画面之后才被读）。
- `src/gui/shell.h`：**不在本票的文件清单里**，但交画面的声明住在它里面（见下面的"边界"一节）：两行声明从 `const ViewportScene &` 改成 `ViewportScene &&`。
- `tests/test_175_the_batch_shares_the_asset_geometry.py`（新）：这一票的判据。收尾时改了号：同批的 06 号票已用 172、11 号票已用 173、08 号票已用 174。下面引用的原始输出里那个模块名是改号之前印出来的，那是当时的记录，不改。
- `tests/window_ledger.py`：新模块起一次窗口，在窗口冷启动预算表与宿主分布表里各登记一行（理由写在表里）。
- `benchmarks/in_process_command_cost.py`：那句"装配整批字节 + 两遍哈希"已经不真了，改成"装配这一批（顶点流是这一批自有的那一半，索引流与材质段是它指向的那份共享的资产几何）+ 给这同一批字节算一次内容摘要"。这一条待测项量的是运行时的时间，不是写死的数，所以数字一个字没动。

### 判据（tests/test_175_the_batch_shares_the_asset_geometry.py）

射程：产品自报的那两格（外观读数那句话里的 `asset_geometry_id` 与 `asset_geometry_reused`）、批次身份文本、视口 dump 的记账格、窗口那一层的交画面计数。**不读源码，不读墙钟**（这一条判据里没有一处取钟、没有一处等待、一个时长都没当判据）。

- `test_the_asset_geometry_is_one_object_within_one_asset_version`：同一个资产版本里读两次外观读数，资产几何是**同一个对象**（同一个 id），第二次说"命中"。
- `test_an_undo_hits_the_index_and_the_materials_and_invalidates_the_vertex_stream`：编辑（正控：编辑确实把批次身份挪了）→ 撤销 → 资产几何**还是那一份**（索引与材质命中）而批次身份**变了**（顶点流失效，必须重传）。
- `test_another_motion_hits_the_index_and_the_materials`：换动作（模型被重读一遍）→ 资产几何还是那一份。
- `test_another_model_is_another_asset_geometry`：换模型 → 另一份对象（不是命中）。
- `test_one_named_request_hands_the_scene_over_exactly_once`：一次点名请求 → 交画面计数正好 +1（计数在去重之前，去重不许把它吃掉）。
- `test_the_accounting_still_reads_the_whole_stream`：外观读数的顶点 / 索引计数与视口 dump 的是整条流；dump 的顶点 / 索引字节是每个实例的整条流之和；材质段仍是一资产一段首尾相接（每段的 index_offset 等于上一段的 offset + count，最后一段盖到索引总数）；身份文本仍是那八格。

### 反证一（票面点名的那一条）：让装配每拍仍复制索引流

做法：把缓存里"同一个资产身份就复用那一份"那一行短掉，于是每次装配都新建一份资产几何 = 每拍复制一遍索引流；重编，跑同一条判据。

红：

```
[RESULT] passed 3, failed 3, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_172_the_batch_shares_the_asset_geometry.TheBatchSharesTheAssetGeometryTest.test_an_undo_hits_the_index_and_the_materials_and_invalidates_the_vertex_stream: AssertionError: 1 != 10 : after an undo the batch points at another asset geometry (10 instead of 1): the index stream and the material segments were rebuilt although the asset did not change
[FAIL] test_172_the_batch_shares_the_asset_geometry.TheBatchSharesTheAssetGeometryTest.test_another_motion_hits_the_index_and_the_materials: AssertionError: 1 != 12 : after another motion the batch points at another asset geometry (12 instead of 1): the same asset was read in again, so the index stream and the material segments must hit
[FAIL] test_172_the_batch_shares_the_asset_geometry.TheBatchSharesTheAssetGeometryTest.test_the_asset_geometry_is_one_object_within_one_asset_version: AssertionError: 1 != 4 : two readings inside one asset version report two different asset geometries (1 and 4): the shared object is not shared
counts: cases=6 passed=3 failed=3 errored=0 skipped=0 unknown=0 => not green
```

（读数文件：`build/test-results/20261021T171706Z-pattern-j4.txt`。红里点了三样：判的是哪一条、期望什么、实际拿到什么 —— "期望同一个对象，实际拿到 10 / 12 / 4"。）

修好（把那行还原，重编）：

```
[RESULT] passed 6, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
```

（读数文件：`build/test-results/20261021T182104Z-pattern-j4.txt` —— 修好之后最后跑的那一次绿。）

### 反证二：交画面的计数被吃掉了

做法：让一次交画面把计数加两次（计数仍在去重之前），重编，跑同一条判据。

红：

```
[RESULT] passed 5, failed 1, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_172_the_batch_shares_the_asset_geometry.TheBatchSharesTheAssetGeometryTest.test_one_named_request_hands_the_scene_over_exactly_once: AssertionError: 2 != 1 : one named request handed the scene over 2 time(s) (the counter went from 14 to 16): it must be exactly one, and the de-duplication must not swallow it
counts: cases=6 passed=5 failed=1 errored=0 skipped=0 unknown=0 => not green
```

（读数文件：`build/test-results/20261021T175607Z-pattern-j4.txt`。）

修好（把多加的那一次去掉，重编）→ 上面的绿（`20261021T175747Z-pattern-j4.txt`）。

### 两条摘要的字节范围没有变（实测）

- 外观读数与两条摘要仍按"先顶点流、后索引流"的顺序取同样的那些字节：`viewport_scene_digest` 还是先 `digest.floats(顶点流)` 再 `digest.u32(索引流)`，逐实例按同样的次序；索引那一份现在是从这一批指向的资产几何取（同一批字节，同一个次序，同一个值）。
- 实测（视口 dump，同一份夹具）：把这一票的源码改动还原、重编、跑一次 `viewport_dump`，再把改动放回来、重编、跑同一条 —— 三个摘要逐字相同：

```
改动前：batch_sha256=ece33eaa0b58235a9168a825f2f59ba6918ea1f0c9d25f5425129a1f403e058c
        index_bytes_sha256=8a87f7a9a42bcc58f8c8838b81ffb52c275420b0934420946c75a6865a3a6847
        vertex_bytes_sha256=076a8c3c2c7785c310877c1c763fd78b989d17c8707fa472a84034411cf6dd48
改动后：batch_sha256=ece33eaa0b58235a9168a825f2f59ba6918ea1f0c9d25f5425129a1f403e058c
        index_bytes_sha256=8a87f7a9a42bcc58f8c8838b81ffb52c275420b0934420946c75a6865a3a6847
        vertex_bytes_sha256=076a8c3c2c7785c310877c1c763fd78b989d17c8707fa472a84034411cf6dd48
```

  身份文本也逐字相同：`frame:0/start:0/preview:data-path/sequence:0/edit:0/instances:2/vertices:48/indices:144`。
- `docs/glossary/format-distribution.md` 里"要上传的那批字节的 sha256"这一句仍然读得通：它说的是那批字节的 sha256，而这批字节（顶点流 + 资产几何）与顺序都没变，所以那个 sha256 也没变。

### 验收

- `mise run build` → OK。
- `mise run test -j 4 --pattern test_172_the_batch_shares_the_asset_geometry.py` → 6 cases，0 failed；读数文件 `build/test-results/20261021T175747Z-pattern-j4.txt`。
- `mise run test -j 4`（快档）→ 3093 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261021T182810Z-fast-j4.txt`（那一趟跑在最后这一版源码上：反证二修好、格式化钩子跑过之后的那一版）。
- 没有加任何取钟、等待与时长上界；新格里的数全是产品自己数出来的。

### 边界（做不了 / 想改但不在本票文件清单里的）

- `src/gui/shell.h`：**改了**（两行声明）。交画面的定义在本票的 `src/gui/shell.cpp` 里，但它的声明住在 `shell.h`；不改它，"只移动不复制"就只能停在字面上（拷贝的是句柄，不是字节）。这是本票唯一一处清单外的文件，改动只有那两行声明。
- `src/gui/viewport.h`：**没改**。`set_scene` 仍然按值收，但调用点给的是右值（参数由移动构造出来，里面没有字节的拷贝）；把签名改成 `ViewportScene &&` 需要改 `src/gui/viewport.cpp` 的定义（不在本票清单里），而按值收已经不再拷贝那些字节。
- `AppOutcome::upload_scene` **还在**（答案里仍有这一格场景）：它现在只带**句柄**（顶点流与资产几何都是共享所有权），不再带几何字节的拷贝。彻底删掉它需要改 `src/gui/window_probe.cpp`（不在本票清单里：它读答案里的 aspect、相机摘要与那一批的内容摘要）。另外，"读答案的人在交画面时重新装配"这一句在本票里**没有**照字面做：那样每条命令会装配两次（相位账"一拍恰有一次装配"那条判据会红），所以交画面用的是答案里那份句柄拷贝。
- 顶点流是会话侧常驻缓冲与视口**共享**的：视口拿到的是那块缓冲的句柄，下一拍原地覆写。因此答案里那份内容摘要（探针读它）算的是**当下**那几拍的字节，不是答案产生那一刻的快照。这是"不复制字节"换来的代价，写在这里。
- 资产身份是**结构**上的（源路径 + 源字节数 + 顶点 / 索引 / 材质段数），不是内容摘要（ADR-0038：默认路径上一条摘要都不算）。后果：模型文件在盘上被改了、而形状与大小都没变（同一个路径、同样的字节数、同样的段数）时，重新导入**不会**重建那份几何。


## 补票（返工）：会话不许写它已经交出去的那块顶点流缓冲

**缺陷（验收时发现的真缺陷）：** 顶点流住在会话侧常驻的那块缓冲上（`ViewportAssembly::vertex_buffers[i]`，一个 `shared_ptr<vector<float>>`），批次里的 `VertexStream` 指向同一块；视口拿到的是**同一个** shared_ptr（`set_scene` 按值收，拷的是句柄不是字节），于是视口手里那份顶点流与会话那块缓冲是同一块内存。而 `write_vertex_stream` 每拍**原地覆写**那块缓冲：窗口那一拍把这一批交到视口、视口还没来得及 paint 时，下一拍的装配就把那块缓冲改了；视口随后上传的字节于是属于**下一拍**，而上传账里记的身份是**这一拍**。身份与字节对不上，那一批的读数读到的就是假事实。改动之前不存在这个问题（那时 `set_scene` 拿走的是一份深拷贝）。

**修法（形状由我定，要点是不变量）：** 顶点流缓冲不再只有一块，而是一小池（`VertexStreamPool`）。每次装配要写的时候，池子只把**没人拿着**的那一块交出来（`use_count() == 1`）；都有人拿着就新分配一块。视口在 `set_scene` 时放下上一批，于是上一批那块缓冲过两拍回到池子里，可以原地覆写。稳态下：常驻两块缓冲（两倍常驻内存），每拍不新分配（这一票的"不每拍新分配 2.5 MB"保住了），而**交出去的那块在被拿着的时候一个字节都不改**。

**产品自报的三格**（装配那条读数与外观读数那句话里，只有这一处说法）：

- `vertex_buffer_writes=`：这一共写了几次（拍数就是它 —— 拍数是产品自己报的，不取钟）。
- `vertex_buffer_allocations=`：这一共新分配了几块顶点缓冲（防的是"把不变量修好、把每拍分配的代价又请回来"）。
- `vertex_buffer_writes_on_a_held_buffer=`：写进了**别人还拿着**的那一块的次数（不变量：永远是 0）。

**判据**（`tests/test_175_the_batch_shares_the_asset_geometry.py` 里多出来的那一族，走窗口那一条路：探针那串 op 每一条都交一次画面，视口于是真的拿着那一块）：

- `test_the_session_never_writes_a_buffer_somebody_else_holds`：那一格是 0。
- `test_the_pool_stays_warm_while_the_beats_go_on`：写的次数长了（拍数真的走了）而新分配的块数没有跟着长（池子是热的）。

**反证一（红 → 修好 → 绿）：** 让池子永远拿同一块（哪怕别人还拿着它）—— 这就是原来那个缺陷。红：

```
[RESULT] passed 8, failed 1, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_175_the_batch_shares_the_asset_geometry.TheSessionNeverRewritesAHandedOutBufferTest.test_the_session_never_writes_a_buffer_somebody_else_holds: AssertionError: 3 != 0 : the session rewrote a vertex buffer that somebody else was holding 3 time(s): the batch that was handed over changes under the viewport's feet, and the upload ledger then records bytes that belong to another beat
counts: cases=9 passed=8 failed=1 errored=0 skipped=0 unknown=0 => not green
```

（读数文件：`build/test-results/20261021T190646Z-pattern-j4.txt`。红里点了三样：判的是哪一条、期望什么（0）、实际拿到什么（3）。）

修好（池子改回"只拿没人拿着的那一块"，重编）→ 9 cases 全绿（`build/test-results/20261021T193459Z-pattern-j4.txt`）。

**反证二（红 → 修好 → 绿）：** 让池子每拍都新分配一块（把"不每拍重新分配"请回来）。红：

```
[RESULT] passed 8, failed 1, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_175_the_batch_shares_the_asset_geometry.TheSessionNeverRewritesAHandedOutBufferTest.test_the_pool_stays_warm_while_the_beats_go_on: AssertionError: 7 != 4 : the pool asked for 3 new vertex buffer(s) while it went from 4 to 7 write(s): every beat that allocates the whole stream again is the cost this ticket took away, and it must not come back
counts: cases=9 passed=8 failed=1 errored=0 skipped=0 unknown=0 => not green
```

（读数文件：`build/test-results/20261021T190816Z-pattern-j4.txt`。）

修好 → 绿（同上那份：`20261021T190940Z-pattern-j4.txt`）。

**给 04 号票的话（视口那一侧要知道的）：** 视口拿到的是**共享缓冲**的句柄 —— 视口自己那份 `instances[i].vertices` 与会话侧池子里的一块是同一块内存（`shared_ptr<vector<float>>`）。会话现在**不会**改它（池子只把没人拿着的那一块交出来写），所以视口两次 paint 之间读到的字节是稳定的；但视口要自己留着那个句柄过好几拍，它读到的仍是同一块（会话不动它 ✓）。04 号票做"顶点流走可覆写的缓冲"时接的是**同一块**内存：GPU 侧那一块可覆写缓冲的上传内容必须来自视口在**那一拍**交出来的句柄 —— 别让视口在交画面之后还去改它，也别让会话在它还拿着的时候改它（这一条现在有判据看着：`vertex_buffer_writes_on_a_held_buffer=0`）。

**改了什么（逐个文件）**

- `src/session/viewport_scene.h`：新的 `VertexStreamPool`（一小池 + 三格计数）；`ViewportAssembly` 的 `vertex_buffers` 换成 `vertex_pools`（每个实例一个池子），多三个总数读数。
- `src/session/viewport_scene.cpp`：`VertexStreamPool::take()`（只拿没人拿着的那一块，拿不到就新分配一块）；`write_vertex_stream` 改成接池子与那一块，写之前量一次"别人还拿着吗"（那就是不变量那一格）；两条装配路径（会话那一侧与命令行那一侧）改用池子。
- `src/session/app_session.h`：三个读数（写了几次 / 新分配了几块 / 写进了别人还拿着的那一块的几次）。
- `src/session/app_session_view.cpp`：装配读数与外观读数那句话里报这三格（只有一处说法：一个 helper）。
- `tests/test_175_the_batch_shares_the_asset_geometry.py`：多一族三个用例（走窗口那一条路）。
- `tests/window_ledger.py`：那个模块的窗口冷启动预算 1 → 2（多出来的是探针那一次窗口），宿主理由表里也改了。
- 本票：这一节。

**验收**

- `mise run build` → OK。
- `mise run test -j 4 --pattern test_175_the_batch_shares_the_asset_geometry.py` → 9 cases，0 failed；读数文件 `build/test-results/20261021T190940Z-pattern-j4.txt`。
- `mise run test --tier full --pattern test_62_viewport_timeline_binding.py -j 4`（上传账那条读数在全量档名单里）→ 25 cases，0 failed；读数文件 `build/test-results/20261021T191550Z-pattern-j4.txt`。
- `mise run test -j 4`（快档）→ 3112 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261021T192932Z-fast-j4.txt`。
- 没有加任何取钟、等待与时长上界；新格里的数全是产品自己数出来的（拍数是产品自报的那一格，不是钟）。
