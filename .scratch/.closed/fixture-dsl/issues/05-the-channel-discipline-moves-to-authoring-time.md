# 05: 通道纪律回到写作时

**What to build:** 规格显式声明自己是模型动作还是相机动作、要测哪一段；内容与声明不符时生成失败，并给出今天那两条理由（相机动作带了模型通道；模型动作带了相机或光照段；声明的段在字节里不存在）。没有豁免名单——历史负例既不重造，也就不需要被登记。

**Blocked by:** 04

**Status:** done（声明写在哪一行、拒绝发生在哪一侧、三条反证与读数见 Comments）

- [x] 规格声明模型动作却带相机键时，生成失败，读数说出「非空相机段会让它后面的段读不到」
- [x] 规格声明相机动作却带骨键或形态键时，生成失败
- [x] 规格声明要测某一段而字节里没有该段时，生成失败
- [x] 三条反证各自红过一次（读数贴进票面）
- [x] 快档绿

## Comments

落地在分支 `t05/channel-discipline`（从 main `ca21bf43` 起）。下面按「改了哪些文件 / 两条声明写在哪一行 / 拒绝发生在哪一侧 / 判的是什么 / 光照键那一格为什么不是硬禁 / 三条反证的读数 / 读数 / 判不到的事与风险」记。

### 改了哪些文件

- `src/fixtures/dsl/spec_language.h`：新值域 `FieldKind::kWord`（一个词落进 `std::string`，不是 POD 的一格）；`RecordRow` 多一格 `declaration`（哪一行装的是这份规格的声明）；`SpecFile` 多 `motion_kind` / `motion_measures` / `declaration_line` 三格；`channel_discipline_problem(const SpecFile &)` 的声明。
- `src/fixtures/dsl/spec_tables_vmd.cpp`：`kMotionKinds`（就是 manifest 的 `vmd_kind` 那两个词）与 `kMotionSegments`（`bone/morph/camera/light/ik`，表里的次序即文件里的次序）两张词表；`vmd` 那一行多 `kind` 与 `measures` 两格、`complete=true`、`declaration=true`，它的 base 从 `&spec.vmd` 换成 `&spec`（POD 那两格退一层函数指针，两行）；判定本体 `channel_discipline_problem` 也在这里（它问的是 VMD 的段）。
- `src/fixtures/dsl/spec_parse.cpp`：`kWord` 的落点（一个分支，按值域走，没有为 `kind` / `measures` 各开分支）；`declaration` 那一行的行号记进 `SpecFile`；解析末尾调一次判定，失败即 `fail(...)`。
- `fixtures/specs/one-bone-block.spec`、`camera-track.spec`、`all-sections.spec`：`vmd` 那一行各补 `kind=` 与 `measures=`，文件头注释各补一两条说明（仍旧全 ASCII）。
- `fixtures/specs/README.md`：补两段——两条声明是什么，以及哪六种「声明与内容不符」会被拒。
- `tests/test_235_the_channel_discipline_moves_to_authoring_time.py`：新判据模块，9 条（含两组 `subTest`）。
- 这张票。

没有动的：`spec_write.cpp`（含 `default_spec_dir()` 那几行）、`fixtures_operator.cpp`、`fixture_specs*`、`probe.cpp`、`src/fixtures/CMakeLists.txt`、`src/io/**`、`assets/**`、其它判据模块。判定长在解析侧，所以不必进写侧；与同时跑的另一票（删配方、接默认规格目录）没有一处在同一个文件的同一段上。

### 两条声明写在哪一行

`vmd` 那一行，与 `version` / `model_name` 同一行：

```
vmd version=2 model_name="model.camera" kind=camera_motion measures=camera
```

四个取舍：

1. 词形同源，不另造词汇：`kind` 的两个词就是 manifest `vmd_kind` 的那两个（`model_motion` / `camera_motion`），`measures` 的词就是文件里那五个段名。
2. 这两格不是 POD 字段，所以 `vmd` 那条记录的 base 从 `&spec.vmd` 换成 `&spec`，`version` / `model_name` 的落点退一层函数指针（两行）。替代方案是给 `RecordRow` 加第二条 base（用一架新机制伺候两个字段），或者另立一条 `declaration` 记录（把声明与它描述的那份动作拆成两行，还得再加一条「一份规格只能有一条」的规则）。这条路的代价只有两行 accessor。
3. `complete=true`：`vmd` 那一行必须把四格写全。默认值会让「忘了声明」看起来像「声明了模型动作」，而这条纪律的全部价值在于「声明是写出来的事实」。
4. 值域多了一个 `kWord`：它写的不是 POD 的一格而是 `std::string`，词表就是它的值域（未知词当场拒绝并列出词表）。这是「加一种值域」而不是「给两个字段开分支」。

### 拒绝发生在哪一侧

解析之后、写第一个字节之前（`parse_spec_text` 末尾）。两个理由：

1. 一份规格与自己的声明不符时，它的产物不该存在——写到一半再回头删，是给盘上留脏东西的机会。读数里 `products on disk: []` 那一格判的就是这件事。
2. 行号在解析这一侧是现成的：`declaration_line` 记下 `vmd` 那一行的行号，读数直接是「文件:声明所在的行: 理由」。若把判定放写侧，得把行号再从解析结果里传一遍。

写侧（`spec_write.cpp`）因此一个字都没改。一次失败让这一份规格的 pmx 与 vmd 都不写（同一份规格的产物是一对）。

### 判的是什么

三条是本票点名的，两条是今天那两条判定里留下来的（它们同样是「声明与内容不符」），外加词表与必填：

1. 声明模型动作（`kind=model_motion`）却带相机段：拒绝，理由说出那条实测事实——a non-empty camera segment makes MMD stop reading every segment behind it, so a segment that was not read would pass for a segment with different semantics。
2. 声明相机动作（`kind=camera_motion`）却带骨键 / 形态键 / IK 键：拒绝，读数点名带的是哪几个模型通道（`bone` / `morph, ik` …）。
3. 声明 `measures=X` 而内容里没有 X：拒绝，读数点名它实际带着哪几段（形如 `but this motion carries only the bone segment`）。
4. （今天留的）声明相机动作却一个相机键都没有；声明模型动作而骨键与形态键都空。
5. （今天留的、收窄了的）`measures=X` 而 X 前面有一条非空的相机或光照段：拒绝，理由与第 1 条同一条实测事实（形如 `a non-empty light segment is in front of it`）。今天这条是「可选段挡住声明的段」，本票把「模型动作带相机段」提到第 1 条硬禁之后，这里只剩下「挡住」这一半。
6. 词表封闭：`kind` 只认 manifest 那两个词，`measures` 只认那五个段名，写别的词当场拒绝并列出词表；`vmd` 那一行缺 `kind` 或缺 `measures` 也拒绝（`missing: kind`）。

没有豁免名单：`fixture_specs.cpp` 那张 `KNOWN_VIOLATIONS` 与 manifest 的 `pollution` 登记仍守着已提交的 9 份历史负例（那是登记册那一侧的事），本票没有在写作时这一侧开任何一张可以放行的名单，新模块里也没有名单可加。

### 光照键那一格为什么不是硬禁

今天的 `vmd_class_problem()` 把模型动作里的 camera 与 light 都算硬禁。本票把 light 收回到第 5 条（挡住声明的段才拒），理由两条：

1. 光照是模型动作自己的一段（`VmdFile.light_keys` 就排在模型动作那几段里）：模型动作带一条光照键不是「这份文件其实是另一种文件」，而相机段是。
2. 仓里的正控 `all-sections.spec` 带着一条光照键，它的字节由 `test_234` 判着（那条用例判光照键的帧号、颜色、位置）。硬禁会让这份正控红，而它不该红。

票面「（或光照键）」那一半因此落在「挡在前面」这个形状上：`measures=ik` 而前面有一条非空光照段，拒绝（读数见下面反证之外的第四个场景）。相机键仍是硬禁，理由就是那条实测事实。

### 三条反证（真跑一次红）

三条都真跑：把一份规格改成与自己的声明不符，放进一个只装着它的临时规格目录，`build/mmdm.exe generate_fixtures --spec-dir <那份> --output-dir <空目录>`。

A) 一份模型动作塞进一个相机键（`one-bone-block.spec` 末尾追加一条写全了的 `camera_key`）：

```
$ exit 1
[FAIL] <dir>/model-with-camera.spec:17: vmd: declares itself a model motion (kind=model_motion) yet carries the
       camera segment -- a camera motion and a model motion are two different files in MMD, and a non-empty
       camera segment makes MMD stop reading every segment behind it, so a segment that was not read would pass
       for a segment with different semantics
   products on disk: []
```

B) 一份相机动作带一个骨键（`camera-track.spec` 的三条相机键换成一个 `bone_key`）：

```
$ exit 1
[FAIL] <dir>/camera-with-bone.spec:12: vmd: declares itself a camera motion (kind=camera_motion) yet carries the
       model channel bone -- a camera motion and a model motion are two different files in MMD: bone, morph and
       ik keys are the content of a model motion
   products on disk: []
```

C) 声明 `measures=ik` 而内容里没有 IK 段（`one-bone-block.spec` 的 `measures=bone` 改成 `measures=ik`）：

```
$ exit 1
[FAIL] <dir>/measures-ik.spec:17: vmd: declares it measures the ik segment, but this motion carries only the bone
       segment (the declaration does not match the content)
   products on disk: []
```

行号 17 与 12 分别就是三份规格里 `vmd` 那一行（`camera-with-bone` 少了三条相机键，所以是 12）。

另外两件事各跑一次：

- 正控被自己的声明咬红：把 `fixtures/specs/one-bone-block.spec` 的 `kind=model_motion` 临时改成 `kind=camera_motion`（未提交），整目录跑一次——
  `[FAIL] <worktree>/fixtures/specs/one-bone-block.spec:17: vmd: declares itself a camera motion (kind=camera_motion) yet carries the model channel bone -- ...`，盘上只有另外两份规格的产物；改回来再跑，退出 0。说明这三份正控是被声明真的把着的，不是「恰好绿」。
- 光照段挡在前面：`all-sections.spec` 的 `measures=bone` 改成 `measures=ik`——
  `[FAIL] <dir>/measures-behind-light.spec:86: vmd: declares it measures the ik segment, but a non-empty light segment is in front of it -- a non-empty camera segment makes real MMD stop reading every segment behind it, so "the ik segment was not read" would pass for "different semantics"`，盘上没有产物。

A / B / C 与第二个加跑场景都是新模块里那几条用例的同一批构造（`test_235` 的 `AModelMotionMayNotCarryTheCameraSectionTest`、`ACameraMotionMayNotCarryTheModelChannelsTest`、`ADeclaredSegmentMustBeInTheContentTest`），所以它们既贴在这里，也一直被那 9 条判着——谁把判定删掉，那几条当场红。

### 读数

`mise run build`：通过（`[OK] ...\build\mmdm.exe`）。

窄跑（全部 `--no-build`，exe 是本次 `mise run build` 的产物）：

```
mise run test --no-build --pattern test_235_the_channel_discipline_moves_to_authoring_time.py
  counts: cases=9 passed=9 failed=0 errored=0 skipped=0 unknown=0 => green   (1.8s)
mise run test --no-build --pattern test_232_a_spec_writes_the_first_sample.py
  counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern test_233_the_camera_section_enters_the_spec.py
  counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern test_234_the_rest_of_the_surface.py
  counts: cases=18 passed=18 failed=0 errored=0 skipped=0 unknown=0 => green
mise run test --no-build --pattern test_24_camera_interp_byte_order.py
  counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green
```

四份一起跑（232/233/234/24）：`counts: cases=32 passed=32 failed=0 errored=0 skipped=0 unknown=0 => green`。

`mise run lint`（整树，含 `fixtures/specs/` 的三份 `.spec`）：退出 0。`fixtures/specs/` 里没有 CJK。

快档整跑（旁边有别的 agent 在跑，用 `-j 5`）：

```
mise run test -j 5          # 提交之后在干净的树上又跑了一趟
  [INFO] tier=fast jobs=5 pattern=test_*.py elapsed=300.9s perf=0
  counts: cases=1723 passed=1723 failed=0 errored=0 skipped=0 unknown=0 => green
mise run readings -- verdict build/test-results/20261026T120810Z-fast-j5.txt
  #20261026T120810Z-fast-j5 fast ...@f7bb8994 ...\build\mmdm.exe (dirty=no, branch=t05/channel-discipline,
    exe-sha256=f0b922029a79772e241ecb1bd6d436b41a20de790c1a1e5abac08e2b5d30cbf7, cpus=14, stale=no)
  counts: cases=1723 passed=1723 failed=0 errored=0 skipped=0 unknown=0 => green
  [header verdict=green: the run judged and nothing is red]
```

提交前也在脏树上跑过一趟（`20261026T120016Z-fast-j5`，`elapsed=305.4s`，头部 `@ca21bf43 dirty=yes`，同一个 `exe-sha256`）：同样是 `cases=1723 passed=1723 ... => green`。两趟之间只差一处中文注释与这张票的正文，重编之后 `mmdm.exe` 的 sha256 没变。

干净那一趟的头部是 `@f7bb8994`，也就是这个分支上本票提交的前一次 amend：amend 只往这张票里补了这几行读数，产品源码、规格与判据一个字节没动，`exe-sha256` 仍是 `f0b92202…`。

### 判不到的事与风险

- 新模块判不到字节里的字段值（`test_232/233/234` 判），也不判规格文本的措辞——唯一例外是读数点名的那一行行号：它判的是「指对了地方」，不是句子。
- 这条纪律今天唯一能咬到的东西是「一份还没写出来的规格」。已提交的 71 份字节不再有写侧，那 9 份带相机段的负例留在 `assets/fixtures`，由 `test_fixture_channel_discipline` 的冻结 sha256 与 `disciplines.md` 守着。所以本票没有、也不该有豁免名单。
- 一份规格里 `measures` 只有一个词：`all-sections.spec` 同时判着骨、形态、光照与 IK 四段的键，但只说得出一段（它声明的是 `bone`）；若声明 `ik`，它自己那条光照键就在前面，会被它自己拒。这是纪律的正确行为（不是漏洞），代价是「一份多段样机」只能用一段代表。真要为它开一条多段声明，是另一票的事。
- `kind` / `measures` 的必填由 `complete` 兜，于是 `vmd` 那一行的 `version` 与 `model_name` 也变成必填（三份规格本来就都写全了）。若将来要写一份不带模型名的规格，那要改的是这条记录，不是给 `kind` 开一条特例。
- 相机键硬禁、光照键只在挡路时拒，这两件事的理由写在上面；它们的边界是「MMD 里相机段让后面的段读不到」这条实测事实，而不是「两种键都长得不像模型动作」这种口味。哪天实测事实变了（比如某个版本开始照读相机段后面的段），第 1 条与第 5 条要一起改。
- 06 之后这条纪律落在写作时这一侧，而且只有这一侧：删配方、把 `default_spec_dir()` 接成 `--spec-dir` 的默认值之后，新样机的字节仍然只在这里被判；登记册那一侧只剩「已提交的字节只登记不重造」，不再记录任何「已知违规」的写法。
