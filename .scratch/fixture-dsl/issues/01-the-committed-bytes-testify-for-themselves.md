# 01: 已提交的字节先有自己的判据

**What to build:** 已提交的样机字节从「靠生成器背书」变成「自己给自己作证」：读它们的那几条用例不再先跑一次生成器；那份登记册由一个判据对着字节逐条对账；被真值 provenance 记账的那 8 份样机，其 sha256 与仓里的字节一致。这一步不改任何产品行为，只让「生成器退场」成为可观察的事——退场之前，判已经提交字节的那几条先站起来。

**Blocked by:** None (can start immediately)

**Status:** done（切分、射程与读数见 Comments）

- [x] 导出那一条（`export_abc`）的样机取自仓里已提交的字节，用例不再先跑生成器
- [x] 面向 blender 的那份检查脚本同理，样机不由生成器供给
- [x] 判「提交的字节 == 生成器此刻输出」的那条用例拆成两半：一半只判已提交字节（存在、非空、独立解析器读到文件尾、登记册逐条对账），另一半只判生成器这次写出的东西
- [x] 新增一条判据：被真值 provenance 记账的 8 份样机，`motion.sha256` / `model.sha256` 与仓里字节逐一相等；反证是翻转其中一份的一个字节，必红
- [x] 每条新判据自己说出射程（它判的是哪一批字节、什么条件下该重新立）
- [x] 快档绿，且没有任何一条判据是靠「生成器还在」才绿的

## Comments

分支 `t01/committed-bytes-testify`（从 main `0b2b4b8a` 起，一个提交）。产品代码一行没动：`src/`、`assets/**`、`mise.toml` 都没进这一个提交。

### 改了哪些文件

- `tests/test_02_fixtures.py`
  - 删 `test_committed_assets_match_the_current_code`：「提交的字节 == 生成器此刻输出」的主语（有人会重造那 41 份）随 DSL 改造消失，它守的两件事各自站起来。
  - 新增 `CommittedFixtureBytesTest`（只读 `assets/fixtures`，不碰 exe）：登记册与样本文件两向（76 条）、逐条 sha256；9 条登记了 pollution 的历史负例对 `pollution.frozen_sha256`（它们对登记册的 `sha256` 按构造就不等于提交的字节——那一格写的是「今天的写侧会产出什么」）。
  - 新增 `GeneratorOutputTest`（只读它这一次的产物）：它写下的文件集合与它自己那份 manifest 两向、非空、magic、manifest 逐条 sha256 与自己的产物一致、生成器自带的独立复核器逐条 `[OK]`、`disciplines.md` 与 `README.template.md` 仍由人手写。
  - `TestStrictPmxSelfConsistency` 的 pmx 清单改从登记册取（30 份，原先 14 份）；`test_generator_malformed_width_samples_are_rejected` 改成 `test_the_committed_malformed_width_samples_are_rejected`，删掉「先跑 generate_fixtures」那句 skip（样本就在仓里，缺一份是检出坏了），并补一条反证：隔壁那份没被扭曲的 `pmx21-soft-body.pmx` 必须照常解析。
  - 删 `FIXTURES` / `NEW_PMX_VMD` / `NEW_VMD_ONLY` / `MALFORMED` 四张名单：文件集合只由登记册说。
- `tests/test_07_export_abc.py`：`setUpClass` 不再跑 `generate_fixtures`，四个样机取自已提交的 `single-body-drop.pmx/.vmd`、`chain-hang.pmx/.vmd`；`ROOT` 改从 `__file__` 来（原先从 exe 路径反推，`MMDM_EXE` 指向别处时 `assets/` 与 `profiles/` 会跟着错）；删掉没用过的 `MOTION`。
- `mise-tasks/blender_abc_check.py`：case 2 在 `fix` 目录里要的就是 `chain-hang` 与 `single-body-drop` 各自的 pmx+vmd 四份，改从 `assets/fixtures` 取，删掉 `generate_fixtures --output-dir <fix>` 这一步；缺文件的点名检查覆盖这五份，判词里明说「这一步不再跑样机生成器」。
- `tests/test_02_fixture_provenance_pins.py`（新增）：8 份真值样机的 provenance 对账。

### 每条新判据的射程（票面第 5 条）

- `CommittedFixtureBytesTest`：`assets/fixtures` 下已提交的 71 份样机 + 5 份畸变样本 + 2 份手写文件。不跑生成器、不碰 exe、不读 `src/`。重新立的条件：已提交的字节不再是主语（例如样机改由便携包里的拷贝供给）。
- `TestStrictPmxSelfConsistency`：登记册里 30 份 pmx 的已提交字节（独立严格解析器读到文件尾、六个宽度槽位真的被用着、形态与 表情 显示枠），外加两份畸变宽度样本必须被拒、隔壁未扭曲那份必须通过。重新立的条件：同上。
- `GeneratorOutputTest`：`generate_fixtures` 这一次写出的东西，与已提交的字节是否相等不在射程内。重新立的条件：生成器重新成为已提交字节的来源。
- `GroundTruthFixtureCoverageTest`：`assets/oracle/*/provenance.json` 的 model/motion 段指向哪些样机（那 8 份还在不在记录里、每条记录的种类与后缀对不对得上）。重新立的条件：真值采集不再把 model/motion 的 sha256 记进 provenance。
- `GroundTruthFixtureBytesTest`：那 8 份的已提交字节逐一对着记账里的 sha256（8 份、15 条记录）。重新立的条件：真值不再从这些字节上采。
- `GroundTruthFixtureCounterEvidenceTest`：同一条对账函数在一份临时拷贝上的读数（原样拷贝必须干净；翻一个字节必须红并点名）。重新立的条件：那条对账不再由这 8 份驱动。

### 反证（真跑一次红）

把 `assets/fixtures` 原样拷到 `build/test-tmp/provenance-red/fixtures`，翻转 `sdef-skin.vmd` 的第 20 个字节，用 `MMDM_ORACLE_FIXTURES_DIR` 把对账的右边指到那份拷贝（`oracle_common.fixtures_dir()` 认它；仓里的字节一个都没碰）：

```
MMDM_ORACLE_FIXTURES_DIR=<拷贝> python -m unittest test_02_fixture_provenance_pins.GroundTruthFixtureBytesTest
Ran 1 test in 0.007s
FAILED (failures=1)
sdef-skin.vmd: the motion.sha256 recorded by assets/oracle/sdef-skin/provenance.json is
d8dcf289db147ac409010bdb942b1fee119efc1898e6b92c48499df28a4fb35e, the committed bytes are
e8ef9f89b1c863df0f9bc0c0e1cce021fc2f04f1d4992d7720bf6651c8dac59f -- these bytes are a historical
fact (the ground truth was collected from them): never regenerated, never hand-edited; collecting
again means a new provenance, not new bytes under the old name
```

用例里也真做一遍：`GroundTruthFixtureCounterEvidenceTest` 在拷贝上分别翻 `sdef-skin.vmd` 与 `single-leg-ik.pmx` 一个字节，读数 `1 red record(s)` 与 `8 red record(s)`（后者 8 = 记账里 pin 着 `single-leg-ik.pmx` 的那 8 条记录），并断言没被翻的那 7 份不被点名。

### 读数

窄跑（全部 `--no-build`，exe 是本次 `mise run build` 的产物）：

```
mise run test --no-build --pattern test_02_fixtures.py
  counts: cases=14 passed=14 failed=0 errored=0 skipped=0 unknown=0 => green   (0.7s；本票之前是 10 条)
mise run test --no-build --pattern test_07_export_abc.py
  counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green    (2.6s)
mise run test --no-build --pattern test_02_fixture_provenance_pins.py
  counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green    (0.4s)
mise run test --no-build --pattern test_28_clean_ik_truth_ingest.py
  counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green    (0.4s)
mise run test --no-build --pattern test_c3_append_translate.py
  counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green    (0.9s)
mise run test --no-build --pattern test_fixture_channel_discipline.py
  counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green    （它 import 了 test_02_fixtures.read_vmd_tracks，名字与返回形状没动）
mise run test --no-build --pattern test_13_oracle_samples.py
  counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
```

快档与读数机器的结论行：

```
mise run test
  [RUN] tier=fast jobs=8 elapsed=199.5s cases=1686 pass=1686 fail=0 error=0 skip=0 unknown=0
  counts: cases=1686 passed=1686 failed=0 errored=0 skipped=0 unknown=0 => green
mise run readings -- verdict build/test-results/20261026T102511Z-fast-j8.txt
  #20261026T102511Z-fast-j8 fast ...@0b2b4b8a ... (dirty=yes, branch=t01/committed-bytes-testify, stale=no)
  counts: cases=1686 passed=1686 failed=0 errored=0 skipped=0 unknown=0 => green [header verdict=green: the run judged and nothing is red]
```

### 不靠生成器的证据（票面第 6 条）

`MMDM_EXE` 指向一个不存在的路径，只跑那三个只判已提交字节的类：

```
cd tests && MMDM_EXE=D:/no/such/mmdm.exe python -m unittest \
  test_02_fixtures.CommittedFixtureBytesTest test_02_fixtures.TestStrictPmxSelfConsistency \
  test_02_fixture_provenance_pins
Ran 12 tests in 0.548s -> OK
[INFO] committed bytes: 76 registered entries on disk (71 fixtures, 5 malformed), 2 hand-maintained
[INFO] registry reconciled with the committed bytes: 71 entries with a sha256, 9 of them judged on
       pollution.frozen_sha256 (registration-only), 62 on the entry's own sha256
[INFO] strict parse: 30 committed pmx read to the last byte
[INFO] ground-truth bytes: 8 samples, 15 records, every recorded sha256 equals the committed bytes
[INFO] ground-truth coverage: 8 named samples in 15 provenance records, from append-translate,
       ikoff-nocam, ikon-nocam, sdef-skin, single-leg-ik, single-leg-ik-vertex-0, single-leg-ik-vertex-1,
       single-leg-ik-vertex-full-0, single-leg-ik-vertex-full-1, t11-two-key-attribution
```

还跑生成器的只剩 `GeneratorOutputTest` 那一半，它自己说得出它判的是这一次的产物。

走真 Blender 的那条离线验收（不在整跑里）：`mise run blender_abc_check cases` -> 退出码 0，`[OK] ticket 07 acceptance: all cases passed`；case 2 现在读的是 `assets/fixtures` 里那两对已提交样机。

### 风险与没做的事

- 少了四张名单之后 `GeneratorOutputTest` 判不出「生成器少写了一份」：文件集合的主语是它自己的 manifest。这是有意的（那 41 份的名单属于重造机制），代价是：生成器若静默丢一份样机，只有消费那份样机的模块（`test_07`、`test_24`、blender 那几条）会红，不消费的那一份没人看着。
- `assets/oracle` 还记着别的样机（`chain-hang`、`single-body-drop`、`single-joint-pendulum` 各两份，`single-leg-ik.vmd`）：它们的字节仍由 `test_13_oracle_samples` 的「每一条记账都要落到仓里那份字节」判，本票没有重判一遍（票面点的是那 8 份）。
- 8 份的覆盖面锚在名单上的一个 `assertEqual(8, …)`：它拦的是「名单被悄悄删一行」，不是「真值又多采了一份」——后者不会红在这里（新采集会多出一条记录，本判据只要求那 8 份仍在记录里）。
- 两处文档还是旧判据的副本，写的是「`tests/test_02_fixtures.py` 断言整树与 `mmdm generate_fixtures` 的输出恰好相等」：`docs/agents/dsh-layout.md:36` 与 `assets/mmd-authored/README.md:31`。本票的范围不含这两个文件（`assets/**` 与 `docs/` 都在边界外），没有改；它们按 PHILOSOPHY 该删的是那句副本，不是给它加一条判据。
