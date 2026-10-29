# 07: 同一个 PMX 第二次加进场景不重新解析

**What to build:** 同一个文件在同一次会话里加第二次，直接复用已经解析好的不可变资产：不再读第二遍、不再解析、不再留第二份源字节与资产半边；实例只留动作、姿态与变换。

缓存键用路径、大小与修改时间。键是身份，不是内容摘要。

**Blocked by:** 01

**Status:** resolved

- [x] 同一文件加两次：解析次数为 1（新一格读数 `asset_parses`，另加 `asset_parse_hits`），两次拿到的资产几何身份相同
      （同一份资产 = 同一个 `asset_id`、同一个几何 id；判据见 `tests/test_301` 与 `test_175`）
- [x] 第二个实例的内存账不按实例数翻倍：源字节与资产半边共享，读数里读得出（`asset_bytes_shared` 不动、
      `asset_bytes_exclusive` 只涨它自己那一份）
- [x] 改一份实例的键，另一份的资产身份与它共享的那份资产字节不变（同一 `shared_ptr`、同一几何 id、
      `source_byte_count` 不变），解析次数不涨 —— 收窄过，理由见 `## 判不了什么`
- [x] 盘上文件被改动（修改时间变了）之后，缓存不把上一次读到的字节当成这一次的：键里带着盘上那一版的大小与
      修改时间，改了就变（`tests/test_302`）
- [x] 反证：把键改成只有路径（`$MMDM_ASSET_KEY_FROM_PATH_ONLY=1`），上一条必红

## 判不了什么

不判跨进程缓存；不判内存的绝对值；不判贴图那一侧的淘汰与异步。

- 判不了"改一份实例的键之后另一份的资产身份不变"那一条的完整形状：一次编辑要发生在会话里，而命令行一趟只跑一条
  算子（`timeline_dump` 的 scrub 自己就拒绝写编辑数据）。这一票能判的是它的两半：两条实例指向同一份资产、读同一个
  资产号与同一把键（`test_301` 第二臂），而每份实例自己的键落在独占那一格里（`test_301` 第三臂：`shared` 不动、
  `exclusive` 涨）。装配与逐模型失效是 03/04 的地盘。
- 判不了"同一个会话里、两次加之间盘上的文件被改写，第二次加重新解析"的那一整条路：那要有会话的进程（控制端口
  那一条），而那条路的模块要进 `tests/window_ledger.py` 的预算表，不在本票的边界里。这一票判的是同一条事实的
  两半（见 Report）。重新立的条件：有一个不进窗口预算表、又能装两次模型的命令行入口。
- 跨进程缓存不判：缓存只活一次会话（`open()` 清空），这是这一批的口径，不是欠账。
- 内存的绝对值不判：只判两趟之间的比。

## Report

### 做了什么（逐条对验收点）

一张会话级的解析缓存、一份共享的不可变资产半边，加两条读数出口。

1. 资产半边与实例半边分开。`core/scene.h` 里多出 `ModelAsset`（`AssetKey`：路径 + 盘上的字节数 + 盘上那一版
   几时写的；骨架、顶点、索引、附加 UV、贴图表、材质、形态、显示帧、刚体、关节、柔体、源字节、警告）与
   `ModelInstance::asset`（`shared_ptr<const ModelAsset>`）。实例只留动作、姿态、变换、身份、标签与它自己的警告；
   读者从 `skeleton()` / `vertices()` / `indices()` / `materials()` / `morphs()` / `rigid_bodies()` /
   `joints()` / `soft_bodies()` / `textures()` / `display_frames()` / `additional_uvs()` / `source_bytes()`
   取那一半 —— 写那一半在编译期就不成立。唯一的例外是 `ModelInstance::an_asset_of_its_own()`：给"扰动一份资产以
   证明读数真读了它"的那种反证探针一份自己的拷贝，拷完它不再共享，别的实例一个字节不动。
   `bind_the_asset()` 是唯一把资产挂到实例上的一处。
2. 解析门：`io/pmx_reader` 的 `load_model_file` 拆成 `load_model_asset(key, ModelAsset&, ...)`（读盘 → nanoem →
   转换，数 `model_parses()`）与 `load_model_file(path, ModelInstance&, ...)`（自己算键、解析、挂到一份实例上）。
   单模型读者（bake / eval 探针 / report / export / inspect）仍走后者，一个字节的行为不变。
   键的唯一算法是 `asset_key_of()`（`std::filesystem::file_size` + `last_write_time`）。
3. 会话级缓存：`session/asset_cache.{h,cpp}` 的 `ParsedAssetCache`（一次会话一份，`TimelineSession::open()` 清空；
   不是单例，也不是进程级的）。命中就交回同一个 `shared_ptr`，不读盘、不解析、不留第二份字节；未命中才解析并
   发一个资产号（`id_cursor_`，从 1 起）。
4. 三条装载入口过同一处：`TimelineSession::bind_the_model_file()`（`AppSession::do_add_model` 的 add、
   `TimelineSession::load_the_model` 的装载、`TimelineSession::open` 里开工程逐段那一路）。
5. 撤销记录跟着共享：`ModelAppendDelta::model` / `ModelRemoveDelta::model` 仍是 `ModelInstance`，但实例里那一半
   是一个 `shared_ptr`，所以记录与场景指向同一份资产，不再各存一整份字节。同理 `load_motion_into` 的 staging 与
   `build_controllers` 的 probe 只是 `ModelInstance` 的一份拷贝（资产共享），不再手抄骨架与形态。
6. `AssetIdentity` 多一格 `source_written`（就是 `AssetKey::modified`），资产几何的键与解析的键对齐：同一个路径、
   同样字节数、内容换了（mtime 动了）就是另一份资产；命中仍由 `asset_geometry_reused` 那一格报。
   `next_asset_geometry_id()` 的函数内 static 收成 `AssetGeometryCache::id_cursor_`：号跟着那一份缓存走，不再跟着
   进程走（会话宿主重开一份装配时那一套号从 1 起）。
7. 读数（`timeline dump`，这就是无窗口会话的答案）：报告多 `asset_parse_hits`、`asset_bytes_shared`、
   `asset_bytes_exclusive`、`asset_slots`（每份资产一行：`asset_id`、`path`、`key`、`source_byte_count`、
   `bytes`、`instances`）、`model_assets`（每份实例一行：`index`、`identity`、`asset_id`、`source_byte_count`）；
   摘要行在既有的 `asset_parses=` 之后追加 `asset_parse_hits=`、`asset_bytes_shared=`、`asset_bytes_exclusive=`。
   `asset_parses` 仍是解析门自己的计数（现在它只在未命中时才动）。
8. `--inspect` 的 `source_byte_count` 仍是盘上的字节数（`model.source_bytes().size()`，即 `ModelAsset` 里那份原字节），
   `test_03_inspect` 一族仍绿。

### 读数长什么样（这一跑）

一份两模型的工程（两段 reference 同一个 PMX，产品自己存盘造出来的）：

```
[T301] A: instances=2 asset_parses=1 asset_parse_hits=1
[T301] B: slots=[{'asset_id': 1, 'path': '.../single-joint-pendulum.pmx',
                  'key': '.../single-joint-pendulum.pmx/bytes:2104/written:134377626846761199',
                  'source_byte_count': 2104, 'bytes': 7432, 'instances': 2}]
          rows=[{'index': 0, 'identity': 1, 'asset_id': 1, 'source_byte_count': 2104},
                {'index': 1, 'identity': 2, 'asset_id': 1, 'source_byte_count': 2104}]
[T301] C: one=7432+895 two=7432+1790
[T301] D: ... asset_parses=1 asset_parse_hits=1 asset_bytes_shared=7432 asset_bytes_exclusive=1790 identities=10 ...
```

一条实例那一趟与两条实例那一趟的 `asset_bytes_shared` 都是 7432（每一份资产算一次），第二条实例只多出它自己那一份
（`asset_bytes_exclusive` 895 → 1790：动作、姿态、标签、警告），合计从 8327 涨到 9222，而不是翻倍成 16654。
几何那一半不是本票新开的格：同一个资产版本之内两条实例读同一个 `asset_geometry_id`、第二条 `asset_geometry_reused`
（`test_175` / `test_288` 第三臂仍绿）。

### 反证原始红

RED-A（票面第 3 条那张"改前"的读数形状：没有这几格）：

```
RED-A (the reading before the ticket: no asset cells):
  - the reading before the ticket: the report carries no whole number in 'asset_parse_hits' (it reads None):
    the parse count, the hit count and the two byte accounts have to be cells of their own
```

RED-B（产品级注入 `$MMDM_ASSET_KEY_FROM_PATH_ONLY=1`：缓存比过的那把键就是路径本身）：

```
RED-B (product injection MMDM_ASSET_KEY_FROM_PATH_ONLY=1):
  - the injected key, a rewritten file: the key reads '.../report-injected.pmx' both before and after the file on
    disk changed: the cache would hand back the bytes it read the first time
  the injected run says: [WARN] timeline: $MMDM_ASSET_KEY_FROM_PATH_ONLY=1 is injected: an asset is recognised by
    its path alone, so a file rewritten on disk under the same path comes back as the bytes this session already parsed
```

同一份判据在不注入时是绿的（`[T302] B: '.../touched.pmx/bytes:2104/written:134377652208507351' ->
'.../touched.pmx/bytes:2104/written:134377653408507351'`），所以红的不是判据本身。

RED-C / RED-D（改答案里的值，同一份判据必红）：

```
[T301] E: a doctored reading: asset_parse_hits=0, expected 1: the second instance is answered from the asset this
          session already parsed
[T301] F: a doctored reading: one instance reports 14864 shared asset byte(s) and two instances of the same file
          report 7432: the asset half is held once, so the account does not grow with the instance count
```

同尺寸改内容（第三臂，产品读到了新字节：名字那一格变了）：

```
[T302] C: '.../rewritten.pmx/bytes:2104/written:134377652210498220' -> '.../rewritten.pmx/bytes:2104/written:134377653411502158'
          ('単関節振り子' -> 'あ関節振り子')
```

### 验收读数（这一趟真跑的）

- `mise run build` -> `[OK] build/mmdm.exe`（下面两条跑用的都是这一枚，exe-sha256=f8e6097c9450d1c792503e4893d39fc408174e1e00b0579d2adc543230a37f24）。
- `mise run test --tier fast --pattern 'test_03*|test_261*|test_273*|test_175*|test_30*' --no-build -j 5`
  -> cases=73 passed=68 failed=0 errored=0 skipped=5 unknown=0 => green（那 5 个 skip 是便携包不在盘上，快档从来不建它）。
- `mise run test --tier fast --no-build -j 5`（整档快档）-> cases=2219 passed=2219 failed=0 errored=0 skipped=0
  unknown=0 => green（`build/test-results/20261029T171258Z-fast-j5.txt`）。

### 改形的既有判据的清单与理由

- `tests/test_288_the_asset_parse_count_and_hits.py` 第二条（唯一改形的既有判据）：原来判"一份两模型的工程开一趟，
  `asset_parses` 等于工程里点名的模型条数"。那时每装一份就解析一次，所以"读过几个文件"与"场景里有几份模型"恰好同数；
  缓存落地之后，同一个文件装第二次不再走解析门，那条期望说的就不再是"读过几个文件"了。现在判：两段 reference
  指的是同一个文件（前提）、`asset_parses` 读 1、`asset_parse_hits` 读 1、实例读 2。改的是期望值的来源，不是射程：
  两个实例的证据仍分别在报告自己的 `project.model_references` 与盘上那几段里。为什么不是弱化：这一臂真正要看的东西
  （解析次数不是实例数）比原来更紧——原来"实例数 2 就解析 2 次"在新产品上是错的。
- 别的既有判据一个格子都没改（`test_03_inspect` 的 `source_byte_count`、`test_261`、`test_273` 的"同 PMX 三次实例
  三个身份、一段 reference"、`test_175` 的 `asset_geometry_id` / `asset_geometry_reused`、`test_272` 的
  `skin_count`），它们在这一跑里全绿。
- `tests/test_12_motion_sampler_key_order.cpp` 与 `tests/test_265_the_beat_keeps_its_state.cpp` 只跟着改了读法
  （`skeleton()` / `vertices()`，前者自己造模型时用 `an_asset_of_its_own()` 造一份自己的资产）：它们不是判据改形，
  是类型改了之后必然要改的编译点。

### 判不了什么（见本文件上面那一节；这里只补装配那一条）

`note_edit_data_may_have_changed` 仍是会话单号、装配姿态身份仍是整批，所以"改一份实例的键之后另一份的水印与装配
不受影响"里的"装配"那一半是 03/04 的地盘：本票只判资产身份与共享字节。

### 给后面票（03/04）的契约：资产共享之后"换资产"那条路怎么走

- 一份资产是**不可变**的：`ModelInstance::asset` 是 `shared_ptr<const ModelAsset>`。要换资产，就换那个指针
  （`bind_the_asset(instance, asset)`），不许原地改一份已经在共享的资产。唯一的写路是
  `ModelInstance::an_asset_of_its_own()`（拷一份、实例从此不共享），它只给反证探针用。
- 换资产的入口仍然是 `TimelineSession::bind_the_model_file(path, &instance, ...)`：它走会话缓存，键是
  `AssetKey(path, size, mtime)`；同一份文件第二次拿回来的是同一个 `shared_ptr` 与同一个 `asset_id`。
- "这一份实例的资产变了没有"读 `asset_id`（`model_assets` 那一族行）：`asset_id` 变 = 资产换了，没变 = 还是那一份
  字节，于是逐模型的失效（03）可以只看这一格，而不必比资产内容、也不必读源字节。
- 资产几何的键与解析的键同源（`AssetIdentity::source_written` 就是 `AssetKey::modified`）：换一份资产就是另一个
  几何 id；同一份资产永远是同一个几何 id，`asset_geometry_reused` 仍由 `AssetGeometryCache::geometry_for` 报。
  几何的号从 `AssetGeometryCache::id_cursor_` 来（一份缓存一套号），不是进程级 static。
- 反证缝的名字：`$MMDM_ASSET_KEY_FROM_PATH_ONLY=1`（把缓存比过的那把键改成路径本身）。它在
  `session/asset_cache.cpp` 一处读环境变量，开的时候会话自己打一行 `[WARN] ... TEST INJECTION`。
