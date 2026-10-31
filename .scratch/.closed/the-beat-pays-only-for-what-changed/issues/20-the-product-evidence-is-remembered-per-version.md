# 20: 产物证据按版本记住

**What to build:** 产物证据按版本号记忆化，只在真写、撤销与点名时算，字节一个都不改。

**Blocked by:** 19

**Status:** resolved

- [ ] 同一版本第二次点名证据：编码调用次数不涨（第二次为 0）。
- [ ] 纯读算子不触发编码（既有那一格的口径不变）。
- [ ] 产物字节与 sha 逐位相同（既有字节判据不改）。
- [ ] 反证：注入关掉记忆化，第一条必红，两臂的值逐位相同。

## 判不了什么

编码本身仍要算一次。除了"什么时候算"，这一票不改别的策略。

## Report

分支 bp-front2（开工前 `git merge main` 一次，之后没有再 merge；基底 HEAD = d3488d42），本票一次提交：实现 + 判据 + 本报告。
这棵树在我开工期间被另一个 agent 碰过（主控已停掉它）：提交前我把 `git status` 与整份 `git diff` 逐条过了一遍，
留下的六个改动文件与两支新判据每一行都能对应到本报告，没有发现不属于我的半截改动。

### 一、做了什么（逐条对验收点）

1. 第 1 条，一个版本编码一次。`TimelineSession::product_evidence_now(model)`（`src/session/edit_seam.cpp`，
   与它唯一的编码器 `encode_product` 同一个文件）先取键 `product_evidence_key(model)`，即
   `edit_digest_key() + "/" + model` —— 票 19 那一份键原样复用，不为产物再造第二份"什么算一个版本"。
   键与上一次相同、且记忆没被注入关掉时直接交出上一次那一份；只有未命中才开 `PhaseTimer(Phase::MotionEncode)`
   并整份编码一次。于是 `motion_encode.calls` 的含义窄了：它数的是"编码了几份"，不是"被点名几次"；
   同一版本第二次点名涨 0。记忆一格一份模型（`product_evidence_held_`，与 `ik_graphs_` 同一形状）。
   值的算法一个字节没动：`encode_product` 的喂法与次序原样，产物字节的来源仍是那一份 `draft_from_motion`。
2. 第 2 条，纯读算子不触发编码。判据是第 3 条括号（选另一根骨 + 切到同一帧 + 读一次状态，然后点名证据）：
   `motion_encode` 涨 0。这一条同时钉住"读数不碰编码"：那条纯读命令若自己编码一次，这一格会读到 1 而不是 0。
   这一格的口径没改（仍是编码次数）。它的既有消费者 `test_104`（一次真编辑 0 次）、`test_125`（点名一个读数
   只付它自己那一族的钱）、`test_102` / `test_109` 一格没改、全绿。
3. 第 3 条，字节与 sha 逐位相同。三处证据：
   - 同一版本两次点名（[T349] A 的括号 0/1 与 3/4）交出的 `product_bytes` 与 `product_sha256` 逐位相同。
   - 两臂（正常 / 注入）每一次点名交出的字节数与 sha256 逐位相同（[T350] C）。
   - 两臂各跑一趟 `gizmo_dump`，盘上报告里那一次编辑的产物 1718259 bytes sha256=d7c72dff9826bce8… 逐位相同（[T350] E）。
   值也真的跟着字节走：那一次写骨键之后 1718148 -> 1718259 bytes（+111 = 一条骨键记录），sha 跟着变
   （45254aa350fc3b90… -> a598bb9d02e93b8e…）。既有的字节判据（`test_105` / `test_107` / `test_113` /
   `test_115` / `test_116`）一个字节没改，全绿。
4. 第 4 条，反证。产品级注入 `$MMDM_PRODUCT_EVIDENCE_FORGOTTEN=1`：每点名一次都重编码一次（= 把这一票的改动
   退回去），产品自己在第一次用到它时打一行 `[WARN] ... TEST INJECTION ...`（stderr，一次）。注入之后
   第 1 条必红并点名判什么 / 期望什么 / 实际拿到什么（[T350] B，原话在第三节）；两臂的产物字节逐位相同
   （[T350] C / E）；注入那一行在产品自报里（`gizmo_dump` 的 stderr，[T350] D）。
5. 第 5 条，键覆盖。键就是票 19 那一份（`edit_digest_key()`：唯一推进点 `note_edit_data_may_have_changed()`
   推的那两个号的字符串形式）。它覆盖时间轴 / 场景对象 / 相机 / 逐模型编辑版本这四样的超集，而产物是一份
   模型的动作：那四样里只有"逐模型编辑版本"能让产物的字节变，"时间轴 / 对象 / 相机"只让键变。判据按这个事实写：
   - 真写（`keypose` 写一个骨键）推进逐模型那一格：下一次点名算一次，字节与 sha 都变（[T349] 括号 3）。
   - 装一条镜头轨（场景的编辑数据动了、产物的字节没动）：值逐位不变（[T349] 括号 5 与 4 是一对同值括号），
     这一次点名算了一次（保守的未命中，见第五节）。"要不要因此再编码一次"这一格不判 —— 那是键的保守边界，
     不是值的事实；判了就是把一种同样正确的写法钉成规格。
6. 产品自述跟着改了三处（都是"这一格的含义窄了，旧话是过期的副本"，与票 19 同一类）：
   - `app_session_readings.cpp` 里 `evidence` 那一句 `[OK]` 原来写 "produced because this request named it"，
     命中时那句是假的；改成 "named by this request ... and one version of that motion is encoded once: a version this
     session has already handed over answers this request without encoding it again"。
   - `session_decls.cpp` 里 `evidence` 这一行的文档说的是同一件事，同一处理。
   - `control_port_declaration.cpp` 里 `motion_encode` 那一格的声明补一句"一个版本只算一次"（口径不变，只是不漏说）。
7. 判据两支，号段 349–350：
   - `tests/test_349_the_product_evidence_is_encoded_once_per_version.py`（2 条）：六条括号（首次 1、
     同版本再点名 0、纯读之后 0、真写之后 1、那一版本再点名 0、镜头轨之后不判次数只判值），三对同版本括号
     逐位相同、真写前后不同；另一条把同一份判据喂三份被改过的读数（第二次点名 calls=1、两次点名 sha 不同、
     真写的值没动）各必红。
   - `tests/test_350_the_product_evidence_memory_holds_the_bytes.py`（5 条）：控制臂绿、注入臂红（点名那一格与
     期望）、两臂的值逐位相同、注入那一行在产品自报里、两臂在盘上的产物逐位相同。

写下的注释（两处，理由）：

- `src/session/timeline.h`（`product_evidence_now` 上头，英文）：说清"同一版本只编码一次"成立在什么之上
  （值是那一份模型编辑数据的函数，键是编辑摘要的键 + 哪一份模型）。读代码只看见比了一个字符串，看不出为什么够。
- `src/session/timeline.h`（`ProductEvidenceHeld` 那两行）：说清那一对（键、值）放在一起，以及是逐模型各一格。

### 二、改判据的清单与理由

- 一条既有判据都没有改形，也没有删。`test_105` / `test_107` / `test_113` / `test_115` / `test_116`（产物字节面）、
  `test_102` / `test_104` / `test_109` / `test_125`（`motion_encode` 那一格的读数面）、`test_121` 与
  `test_341` / `test_342` / `test_343`（票 19 那一族）一律原样跑，全绿（第四节那条 120 的计数）。
  这一族原本没有"点名一次等于编码一次"的判据：票面点名的 `test_105` 里那条括号在票 12 就删了（今天它只判
  答案带哪几格，且它的 `encode_count_problems` 已经没有任何读者）。所以"算几次"的新判据落在 349，而不是改 105。

### 三、反证那一枪的原始红输出

RED-A（改前那一枚 exe，`exe_sha256=1c9e3eaad2b72fc8c75ac1162ad518ff9593fe4e74292d783231e5a330928b97`：
把 `src/` 那六个文件 `git stash` 掉重建得到的那一枚，与开工时那一枚逐位相同；本票两支新判据在它上面）：

    counts: cases=7 passed=2 failed=5 errored=0 skipped=0 unknown=0 => not green
    [FAIL] test_349...test_a_version_is_encoded_by_its_first_naming_and_remembered_after_it: the version the key
           write made, named again: the product of this model was encoded 1 time(s) inside this bracket; one version
           is encoded once, so the first naming of a version encodes it and any later naming of that same version
           hands the bytes over without encoding them (expected 0, got 1)
    [FAIL] test_349...test_a_doctored_reading_of_those_brackets_is_red: the control arm is not green: the
           counter-proof would spin on nothing
    [FAIL] test_350...test_the_control_arm_holds_one_encode_per_version: （与第一条同一句）
    [FAIL] test_350...test_the_injection_takes_the_memory_away_and_that_criterion_goes_red: the control arm is not
           green: the counter-proof would spin on nothing
    [FAIL] test_350...test_the_injection_line_is_the_product_s_own: AssertionError: [] is not true : the injected
           run names no [WARN] ... TEST INJECTION line at all (stderr '', log [])
    [PASS] test_350...test_the_two_arms_hand_over_the_same_bytes
    [PASS] test_350...test_the_dump_writes_the_same_product_in_both_arms
    （build/test-results/20261030T121430Z-pattern-j2.txt）

绿的两条正是"值逐位相同"那两条 —— 值这一半在改前改后都成立，所以它们不是这一票的反证，它们是值契约那一半。

RED-B（产品级注入 `$MMDM_PRODUCT_EVIDENCE_FORGOTTEN=1`，同一份判据在新 exe 上）。产品自己那一行（stderr，
第一次用到时一次）：

    [WARN] edit seam: $MMDM_PRODUCT_EVIDENCE_FORGOTTEN=1 is injected: every naming of a model's product evidence
    encodes that motion again, so the second naming of one version costs what the first one did. This is a TEST
    INJECTION (the counter-proof of 'one version is encoded once'), not a normal path.

同一份判据在注入臂上的红（判什么 / 期望什么 / 实际拿到什么），以及两臂的 calls：

    [T350] A: the control arm's calls [1, 0, 0, 1, 0, 1]
    [T350] B: injected calls [1, 1, 1, 1, 1, 1] -> the same version named again: the product of this model was
            encoded 1 time(s) inside this bracket; ... (expected 0, got 1)
    [T350] C: plain ['45254aa350fc3b90', '45254aa350fc3b90', '45254aa350fc3b90', 'a598bb9d02e93b8e',
             'a598bb9d02e93b8e', 'a598bb9d02e93b8e'] / injected [与前者逐位相同]

### 四、关键读数与验收读数（这一趟真跑的）

判据自己的读数（原样行，`exe_sha256=d8b3b4349f98ff3e7b267e99db495bc3b3fd9a92964d60d42f7564b122c4bbfd`）：

    [T349] the first naming of this version: motion_encode +1 (expected 1) bytes=1718148 sha256=45254aa350fc3b90
    [T349] the same version named again: motion_encode +0 (expected 0) bytes=1718148 sha256=45254aa350fc3b90
    [T349] a command that read and moved nothing: motion_encode +0 (expected 0) bytes=1718148 sha256=45254aa350fc3b90
    [T349] a key write and the first naming of the version it made: motion_encode +1 (expected 1) bytes=1718259
           sha256=a598bb9d02e93b8e
    [T349] the version the key write made, named again: motion_encode +0 (expected 0) bytes=1718259
           sha256=a598bb9d02e93b8e
    [T349] a camera track and the naming after it: motion_encode +1 (expected None) bytes=1718259
           sha256=a598bb9d02e93b8e
    [T349] A: calls [1, 0, 0, 1, 0, 1]; bytes [1718148, 1718148, 1718148, 1718259, 1718259, 1718259]
    [T349] B: the same version named again: ... (expected 0, got 1)   （doctored 臂）
    [T349] C: the same version named again: this bracket handed over {... 'sha256': '000...0'} ...   （doctored 臂）
    [T349] D: the key write and the naming before it: the write changed the motion and the product of it did not
           move ...   （doctored 臂）
    [T350] D: [WARN] edit seam: $MMDM_PRODUCT_EVIDENCE_FORGOTTEN=1 is injected: ... TEST INJECTION ...（原行见第三节）
    [T350] E: the dump's product 1718259 bytes sha256=d7c72dff9826bce8 (both arms)

验收命令与读数：

- `git merge main`（开工前一次）-> d3488d42，之后没有再 merge。
- `CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build` -> `[OK] build/mmdm.exe`
  （`mmdm.exe d8b3b4349f98ff3e7b267e99db495bc3b3fd9a92964d60d42f7564b122c4bbfd`、
  `mmdm_gui.exe c5fce37d6114fc03e00011090401fa5177613e4e3642c443d1f62ae282fb32d1`）；
  `git stash pop` 之后重建一次仍是这两个号（逐位可复现）。
- `mise run test --tier fast --no-build -j 3 --pattern 'test_349*|test_350*|test_102*|test_104*|test_105*|test_107*|test_108*|test_109*|test_113*|test_115*|test_116*|test_121*|test_125*|test_341*|test_342*|test_343*|test_276*|test_264*|test_283*|test_282*'`
  （两支新判据 + `motion_encode` 那一格与产物字节面的全部既有消费者 + 票 19 那一族）->
  `counts: cases=120 passed=120 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T121241Z-pattern-j3.txt`）。
- `mise run test --tier fast --no-build -j 2 --pattern 'test_349*|test_350*'` -> `cases=7 passed=7 ... => green`
  （`build/test-results/20261030T121045Z-pattern-j2.txt`）。
- `mise run lint` -> `[lint] $ python scripts/lint/source_hygiene.py --all`，一条命中也没有。
- `mise exec -- clang-format --dry-run --Werror`（改过的六个 .cpp/.h）-> 一句也不说。
- 先红后绿：改前那一枚（RED-A）上两支新判据 5 红 2 绿，改动放回来重建之后转绿（上面那条 120 的计数）。
- 整档留给主控（这一票没有跑 `--tier full`、没有跑 `--tier self-test`：`tests/window_ledger.py` 与 tier 登记表
  一个字节没动，两支新判据都在无窗口宿主上跑 —— `window_cold_starts=0`）。

### 五、留了什么旧账与判不了什么

- 编码本身仍要算一次（票面就这么写着）：这一票只改"什么时候算"。
- 键是票 19 那一份的超集：场景的编辑数据（时间轴 / 对象 / 相机）动了，这一份模型的产物记忆也跟着失效
  （多编码一次，值不变）。这是"一处事实一处来源"的代价，不是缺陷；判据按值写，不按那一次编码写（第一节第 5 条）。
  同理，另一份模型的编辑也会让这一份的记忆失效一次。
- 风险（与票 19 同形，同一个键）：任何一条写编辑数据却不走 `note_edit_data_may_have_changed()` 的门，此后点名
  证据会交出一份陈旧的字节。给后来的人：写场景/模型的编辑数据之前先走那个唯一的推进点。
- 一个模型只记一格（最后一次被点名的那个版本）：交替点名同一个模型的很多个版本会各编码一次。这一条不判
  （判了就是钉实现），只记在这里。
- `EditProductEvidence::encoded` 这一格在票面之外删掉了（见第六节）：记忆里存的是答案的那几格（字节数、sha256、
  三样键的条数、ok、问题），产物字节本身是编码那一次的局部变量。今天没有任何读者读那一格（它是编码器的写出口）。
- 不判"关掉记忆化省了多少钱"（注入臂只证明"拿掉记忆化这一条会红、值不变"）；代价要 bench 去记，这一票一格钟都不取。
- 判不了"产物字节与它写进盘上的那一份逐位相同"：GUI 会话那一侧没有一条把同一份产物写盘的门口（`export_baked_vmd`
  走的是 `bake` 算子，产物是烘过物理的那一份，与这份证据不是同一份字节）。这一半仍由既有的字节判据（`test_105` 的正控、
  `test_107` 的 manifest 与盘上字节）守着，它们一字未改、全绿。
- 不判窗口那一路（这一族都在无窗口宿主上跑；窗口那一路的消费者是 `test_102` / `test_107` / `test_115` / `test_116`，全绿）。
- 没有改 `docs/`、没有写 ADR、没有勾 `checklist.md`、没有动别的票、没有碰 `.scratch/performance/` 那两份依据。

### 六、票面之外的改动（请主控确认）

1. `EditProductEvidence` 少了一格 `encoded`（`src/session/edit_seam.h`）：那一格是编码器的写出口，没有读者；
   要把它留在记忆里就是给每一份模型再存一份产物字节，而命中时那一格只能空着（一条假话）。现在它是编码那一次的局部变量。
2. 三处产品自述（第一节第 6 条）：`evidence` 的消息与文档那句 "produced because this request named it" 在命中时是假的，
   `motion_encode` 那一格的声明没写"一个版本只算一次"。
3. 没有别的。
