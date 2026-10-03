# T13 证据：探针与烘焙的同一个世界 + 探针产物的格式身份 + 第三个世界被点名

本文件是 T13 的**逐条**证据与重锚理由。说法（ADR-0022 的种子段）由收尾的 T08 统一写，这里只放实测。

## 0. 三个 commit

| # | sha | 做了什么 | 墙 |
| --- | --- | --- | --- |
| 1 | `0f18d4c` | 探针走与 bake 同一条世界循环（`physics_driver.h` 的 `drive_frame` + 探针的 `--motion`/`--ground-truth`）+ 判据 A + 反证开关 `$MMDM_PHYSICS_NO_POSE_SEED` | `[CHECK] 比较 18 条产物，0 条不同`（exe 5a6f96e2c4ff 之前的 ac26db50a4b7） |
| 2 | `05f980c` | 探针 `--output` 加格式身份（`schema` + `version`）+ 判据 B | `[CHECK] 比较 18 条产物，6 条不同`（exe 0eb5b288611d） |
| 3 | `37ba778` | `physics_selftest` 的独立世界被点名；`--profile` 要么一致、要么点名拒绝 + 判据 C | `[CHECK] 比较 18 条产物，7 条不同`（exe 5a6f96e2c4ff） |

起点 `f4cc47d`（master），每个 commit 之前 `git merge master`（三次都 "Already up to date"）。

## 1. 判据 A：probe 与 bake 是同一个世界

命令（两边都是 CLI，真资产 `.dsh/tda/miku.pmx` + `.dsh/tmp/bow.vmd`，profile stable、N=2、帧 0..120）：

    mmdm physics_probe --model <miku> --motion <bow> --profile stable --substeps 2 \
         --start 0 --frames 121 --output probe.json --ground-truth probe-gt.jsonl
    mmdm bake          --model <miku> --motion <bow> --profile stable --substeps 2 \
         --start 0 --end 120 --ground-truth bake-gt.jsonl --output-dir out

读数（原始输出）：

    [T77] 判据 A：探针与烘焙在 miku + bow.vmd 上写出同一份逐帧骨世界矩阵（24926 行，逐行逐位相同）
    probe-gt.jsonl  4048184 65178eca523ef16005536f74fe8b6f0c2df838212e91ffba02190ca93d76135e
    bake-gt.jsonl   4048184 65178eca523ef16005536f74fe8b6f0c2df838212e91ffba02190ca93d76135e
    BYTE IDENTICAL: True

红臂（`$MMDM_PHYSICS_NO_POSE_SEED=1`：步进器假装没有姿态通道 = 第二条循环；求值器照常发布通道、
两份产物照常写满，所以红的是**世界**不是**仪器**）：

    [T77] 判据 A 红臂（MMDM_PHYSICS_NO_POSE_SEED=1）：4598/24926 行不同，第一条在第 15 行
        probe:{"frame":0,"bone":"右胸１","idx":14,"m":[0.999936104,-0.00580491126,-0.00969909877,-0.408503622,0.00581872556,0.999982119,0.0013966877,15.2332001,...]}
        bake :{"frame":0,"bone":"右胸１","idx":14,"m":[0.999936104,-0.00592739927,0.00962450542,-0.40206188,-0.00291988114,0.687122703,0.726535559,14.4923687,...]}
    [T77] 判据 A 红臂：帧 0/60 的刚体 #3 位姿都真的换了世界（不只是落盘的那一份变了）
    （帧 60 刚体 #3：正控 [-2.18265009, 14.6085949, -1.83325112, ...] vs 红臂 [-2.18265009, 15.0062799, -0.118764997, ...]）

反证三问：① 会变（4598 行）；② 只动了被测的那一样（红臂只让**步进器**不读姿态通道，探针的
`--output`/`--ground-truth` 照常写，bake 那一侧一个字节没动）；③ 不写 `drive_frame` 那条路，
探针就落在第二条循环上（第一次红臂实测：gt 文件 0 字节，因为求值器根本没跑 —— 那次红的是仪器，所以改成
现在的开关形状）。

## 2. 判据 B：探针 `--output` 的格式身份

字段（放在 `"operator"` 之后、其余不动）：`"schema":"mmdm.physics.probe/1"` + `"version":1`。
源码里那一对是 `kProbeOutputSchema` / `kProbeOutputVersion`（`src/physics/physics_probe_operator.cpp`:32-33）。

* 运行那一半：3 份产物（合成场景 / 真资产 + 动作 / `--inject_substep bad-range` 那条缝）都带两半，
  且与源码里的常量**逐字相同**。
* 形状那一半：写报告的那一处必须同时写 `kProbeOutputSchema` 与 `kProbeOutputVersion`；
  只给一半 / 两半都摘都红，并点名 `src/physics/physics_probe_operator.cpp:1352` 与少的那一半。
* 红臂原始输出：

      [T77] 判据 B 红臂：摘掉 version -> .../physics_probe_operator.cpp:1352 附近没有把 version 写进报告（没有 kProbeOutputVersion）：探针 --output 的格式身份少了一半
      [T77] 判据 B 红臂：两半都摘 -> ...（schema 与 version 各一条）
      [T77] 判据 B：缺身份的产物被读成旧格式（点名 ['schema', 'version']），只给一半也被点名

* 判据的射程（**明说**）：身份判据判的是探针自己的报告格式（`--output`）。`--ground-truth` 是
  bake 的交换格式，它必须与 `bake --ground-truth` **逐字节相同**（判据 A 就是这条），所以它自己不带头 ——
  它的身份就是 bake 那一份。`--help` 的参数说明里写清了这一点。

## 3. 判据 C：第三个世界（`physics_selftest`）

选择：**显式化 + 点名拒绝**（不并进同一个驱动器）。理由：spec「登记不做」第 8 条记着这个算子的价值恰在
"另一个独立世界"（朴素 Bullet 冒烟：地面盒 + 两个单位盒 + 阻尼夹取），并进去要把它整套换成 MMDM 世界、
改的是它的数；而票面给的另一个选项正是"把它是独立世界显式化"。

* 每个 `physics_selftest` 跑都先发一条 INFO 点名它自己的世界（配方常量逐项列出）。
* `--profile`：
  * 读不到（名字查不到 / 路径打错 / 文件坏了）⇒ 既有的**点名 WARN**、rc=0（既有调用方：`tests/test_01_cli.py`:116/126/175、
    `tests/test_29_silent_flags.py`:186-204 都断言 rc=0）；
  * 读得到但**配方常量**（frame_rate / gravity / 默认 N）与编译进来的那一份不一致 ⇒ **点名拒绝**（rc=1），
    理由里逐项列出不一致的字段，并点名该用 bake / dump_bones / export_abc / physics_probe；
  * 一致 ⇒ 既有的点名 WARN（"NO effect" 仍然成立）。
* rc 是 **1** 不是 2：`physics_selftest` **不**声明 `op.flag_scope_error`（`tests/test_flag_scope_sinks_into_operators.py:324`
  明写"声明成拒绝会打破既有用例"），所以拒绝走算子自己的 `ok=false` 那条路。仓库自己的矩阵判据
  （`tests/test_29_silent_flags.py:430`）用的口径就是"拒绝 = rc≠0 + 点名"，所以这条成立；但"拒绝"在
  本仓的 rc 语义里本该是 2（`src/cli/main.cpp:115-137`）—— 这是一处**已知的张力**，见第 6 节。

## 4. 字节墙：逐条产物 diff

预测（票面）：6 条 `probe/synthetic:*` 必动（schema/version）。实测一致，外加**第 7 条**
（`selftest stdout`，第 3 步才动）。`bake` / `dump` 一条都没动。

    === baseline-post-fix（改动前，18 条） -> step2 ===
    probe/synthetic:chain-clean     1d1a4a6591c2 -> ad5d70e1f676
    probe/synthetic:clamp           9f9f99b81a67 -> 85a68420e598
    probe/synthetic:collision-demo  d5ea11fe8523 -> 2b3b9536c5ac
    probe/synthetic:extremes        83b0f7ce1d4b -> c425da02936e
    probe/synthetic:pendulum-static 4f2c7d9bddc8 -> 7bfe4ff6cc90
    probe/synthetic:three-modes     e39f940cce27 -> 78b7eb826b42
    === step2 -> step3 ===
    selftest  stdout  91012155596f -> 84e012f4cce9

逐条理由：

| 产物 | 为什么该变 |
| --- | --- |
| `probe/synthetic:three-modes` / `clamp` / `extremes` / `chain-clean` / `pendulum-static` / `collision-demo` | 只因为 `--output` 多了 `"schema":"mmdm.physics.probe/1","version":1` 两个字段。**种子没变**：拿改动前的 exe（同树、master 起点构建，sha256 9cb8ec62f985）与改动后的 exe 在同一批参数上各跑一次，把这两个字段摘掉之后 JSON **完全相等**（6/6 场景 `identical_without_schema=True`）。也就是说"探针现在总是走求值器"在**没有动作**的合成场景上给出的是逐位相同的世界（FK 静置姿态 = 建模静置姿态）。 |
| `selftest` `stdout` | 多了一条 INFO：`world: physics_selftest is its own independent world -- a compiled-in recipe (frame_rate=30, gravity=(0, -98, 0), default N=2, ...)`。diff 全文只有这一行（`diff` 输出 `0a1 >`）。 |
| `bake/*`、`dump/*`（12 条产物） | **一条都没动**。bake 那一趟走的是 `evaluate_range`，它现在也经由 `drive_physics` 的同一条循环，但语义逐位不变（墙是证据）。 |

### 4.1 墙没覆盖的一格：PMX + **没有** `--motion` 的探针骨行

墙里的探针用例只有 6 个合成场景（而且都带 `--bones 0`），所以"探针在 PMX 上没有动作"这一格墙看不见。
拿改动前的 exe（同树、master 起点构建，sha256 9cb8ec62f985）与改动后的 exe 在同一批参数上各跑一次、逐格比：

| 用例 | 刚体行 | 骨行 | 最坏 abs(d) |
| --- | --- | --- | --- |
| `chain-hang.pmx`（240 帧） | 0 条不同 | 0 条不同 | 0 |
| `single-joint-pendulum.pmx`（60 帧） | 0 条不同 | 0 条不同 | 0 |
| 真资产 miku（10 帧） | **0 条不同** | 230 / 2060 行不同 | 0.00285 单位 |

miku 那 230 行全部是**模式 2**（physics-and-bone）骨的**位置**：通道存在之后，它的位置就是求值器发布的
**FK 位置**（模式 2 的语义：位置来自"物理旋转后的父链"，saba 的 `btGlobal[3] = global[3]`），而改动前
它沿用上一帧的物理写回位置。刚体行一条都没变 ⇒ **物理世界没变**；变的是模式 2 那根骨"位置该由谁给"的答案，
而新的那个答案正是 bake 那一侧的答案（ADR-0023 的语义）。没有既有判据读这一格：
`grep bone_pose tests/test_05_physics.py` 命中的三条都在合成场景上，实测那三个场景 0 条不同。


## 4.2 判据 C 的"先红"原文（改动前那一跑）

改动前的 exe（master `f4cc47d`、同树构建，sha256 9cb8ec62f985）面对同一份"另一个世界"的 profile
（stable 的副本，只改 frame_rate=60 / gravity=(0,-50,0) / 默认 N=4）：

    === BEFORE ===
    rc=0
    [WARN] --profile '.dsh/tmp/t13-selftest/other-world.json' has NO effect on physics_selftest: ...; unknown profile
           '...': falling back to the builtin default (named profiles arrive with ticket 05)

改动后：

    === AFTER ===
    rc=1
    [INFO] world: physics_selftest is its own independent world -- a compiled-in recipe (frame_rate=30,
           gravity=(0, -98, 0), default N=2, its own 50x1x50 ground box and two unit boxes at y=10) that reads
           NO profile file. ...
    [FAIL] physics_selftest: --profile '...' resolves to a profile this self check cannot honor: ...
           Conflicting field(s): frame_rate=60.000000 (the compiled-in recipe is 30); gravity=(0, -50, 0)
           (the compiled-in recipe is (0, -98, 0)); default N=4 (the compiled-in recipe is 2). Use bake /
           dump_bones / export_abc / physics_probe when a named profile has to be resolved -- or drop --profile ...

正控（必须仍然绿）：`--profile stable` / `--profile builtin` / `--profile does-not-exist-yet` /
路径打错 四种都 rc=0 + 点名 WARN（既有调用方的那四条断言一字不动）。

## 4.3 合并 master 之后

分支上第 4 个 commit 之前 master 已经前进（T15 落地：`src/physics/math.h` + `bullet_physics_stepper.cpp`
的建世界数学收成一处）。`git merge master` 自动合并（我这一侧的两处 `no_pose_seed_red_arm()` 判据点都在），
重跑墙：**同样 7 条产物、同样的新哈希**（exe 4a85762288fa）—— T15 的数学合并一个字节都没动这些产物。

## 5. 仓库内 recorded bytes 的重锚

**一条都不用重锚（实测）**：仓库里没有任何拿**探针产物**或 `selftest stdout` 当基线的 recorded bytes ——
`grep physics_probe assets/` 0 命中；`tests/` 里也没有探针产物的 sha256。
票面点名的 `tests/test_09_oracle.py`（chain-hang 的 `dump_bones` 基线）、
`tests/test_13_oracle_samples.py`、`tests/test_19_vertex_oracle_samples.py`、`tests/test_05_physics.py`
读的是 `assets/oracle/**`（真 MMD 采集）与 `assets/fixtures/**` —— 那些是 `dump_bones`/`bake` 的产物或
MMD 现场，而这两条路一条字节都没动。`mise run test --tier full` 的 0 fail / 0 skip 是这条结论的证据。

## 6. 没做 / 不确定 / 与别的票冲突

1. **rc 语义的张力（未解决）**：`physics_selftest` 的新拒绝落在 rc=1（算子自己的 `ok=false`），
   而本仓"拒绝"的 rc 是 2。要做到 2 就得声明 `op.flag_scope_error`，那会打破
   `tests/test_flag_scope_sinks_into_operators.py:324`（另一张票的既有判据）。我选择不动那条判据，
   并把张力写在这里交判官裁。
2. **`physics_driver.h` 里没有姿态通道的那一支今天没有生产调用方**（只有反证开关那一跑）。它是判据 A 的
   红臂所走的形状，注释里点名了这一点。没有删掉它：删掉之后"把探针换回第二条循环"这件事就没有可复现的形状。
3. **`src/operators/CMakeLists.txt` 加了一条 `mmdm_physics` 依赖**（解析 `--profile` 要用
   `resolve_physics_profile`）。这一条不在票面的文件清单里，但不加就只能手搓第二份 profile 清单
   （那正是仓库禁止的）。无环：`mmdm_physics -> {core, io, bullet276}`。
4. **探针没有 `--motion` 时的世界**：它现在也走求值器（发布静置姿态通道），实测在 6 个合成场景上
   与改动前**逐位相同**（第 4 节）。所以"同一个种子"在带动作与不带动作两条路上都成立。
5. **`--motion` 与 `--synthetic` 可以同时给**：动作按骨名采样到实例 0 上（合成场景的骨名多半对不上，
   那一次就是"没有通道效果"）。我没有为它加 flag_scope 拒绝 —— 它不是"静默忽略"（动作真的被读进来并按名采样），
   但如果判官认为它该被点名拒绝，这是一处可以收紧的地方。
6. **`--motion` 只作用在实例 0**（与 bake 一致；`--help` 里写明）。
7. **`docs/**`、`CONTEXT.md`、`bytewall/baseline-post-fix.txt`、`record.py` 一个字没动**；
   新基线记在 `.dsh/tmp/bytewall-t13-step{2,3}.txt`（正式那份由判官收尾时重记）。
