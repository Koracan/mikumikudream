# 02: 一条"两个模型只动一个"的待测项

**What to build:** bench 里有一条待测项，两臂的差别只有一个：这一拍是动了一个模型还是两个。臂内键密度、顶点数、骨数相同，读数里带上逐模型计数（来自上一张票）与视口装配那两格相位。

场景用产品自己的存盘造出来，复用仓库里已经存在的那对两模型工程；不新增样机字节，不动样机清单。

**Blocked by:** 无（可以立刻开工；逐模型计数那几格在 01 落地前缺席）

**Status:** claimed

- [ ] `mise run bench` 里出现这一条，读数带着它自己的前提（被量的是哪一份二进制、机器当时什么状态）
- [ ] 读数里能读出"两臂只差动了几个模型"：逐模型计数与装配相位都在
- [ ] 这一条只记不判，没有阈值、没有红绿
- [ ] 仓库里没有新增样机字节，样机清单逐字不变
- [ ] 反证：把两臂改成"两个模型都动"，逐模型计数那一格必须变化（否则说明它没量到）

## Blocker：逐模型的重建计数在无窗口那一侧没有出口

下面每一句都是这一趟自己跑出来的，不是读码猜的（跑的是 `mise run build` 出的 `build/mmdm.exe`；
侦察脚本落在 `build/pi02-probe/probe.py`，一次性产物，不入库）。**这一票按票面那句"确实需要产品侧的读数
出口时先停下报告"停下**，等主控挑一条出路；下面第三节是那三条。

### 一、票面的地基核对：成立的部分

- 收集：一条待测项 = `benchmarks/*.py` 里 `# BENCH-ITEM:` 标记 + 模块层 `BENCH_ITEMS`，runner 读源码
  收集，没有名单（`benchmarks/registry.py`、`benchmarks/run_bench.py` 的 `item_main`）。前提（exe /
  exe-sha256 与 window-exe / window-exe-sha256、核数、频率、电源、醒着、标定）由 `benchmarks/premises.py`
  自动记，不用另造。
- 两模型工程：盘上没有现成工程文件，产品自己存盘 + 拼第二段是唯一的路。这一趟用
  `assets/fixtures/single-joint-pendulum.pmx/.vmd` 存一份一模型工程，把 `scene.models` 那一段复制成第二份、
  沿 x 挪开、身份换成 #2 —— 与 `tests/test_272` 的 `two_instances_of` 同一条拼法（同一份资产两条实例，
  臂内顶点数 / 骨数 / 键密度天然相同）。两条实例在会话里读得出来：`model_order=['#1', '#2'] instances=2`。
- 无窗口宿主那一条路成立：`--session start` 的宿主 + `open_project` + `set_controller_value(..., model=)` +
  `appearance` + `phases` 都答得出来。给"没有轨的骨"写一个键确实新建了一条轨（`棒` 在这条动作里没有轨，
  动作只有 `支点` 一条轨）：
  `frame 5 had_key=false has_key=true changed=true (name '棒' is bone in model 1 (identity #2, ...))`。

### 二、缺的那一格：逐模型的 `runtime_builds` / `sampler_builds` 只有 dump 一个出口

票 01 的逐模型计数住在一处（`src/session/model_usage_cells.h`），但**读者只有 dump**：
`src/session/timeline_run.cpp:174` 把它们写进报告的 `model_usage` / `model_usage_totals` 与摘要行的
`*_per_model=` 列，`src/session/timeline_dump_operator.cpp:421` 印摘要行。全仓除了这两个文件，没有任何地方
读那三格（`grep model_usage_rows|model_usage_json|model_usage_columns src` 只有 `model_usage_cells.{h,cpp}`
与这两处）。

而 dump 是"自己开一个会话跑一遍"：它不接受任何逐模型的编辑，唯一的编辑缝
`$MMDM_TIMELINE_WRITE_EDIT` 写死在 `scene_.models[0]`（票面自己点了名）。于是票面那两条约束一起把出口全排除了：

- "别把这条待测项挂在 dump 上" —— 它只能改模型 0；
- "这一条不要起真窗口" —— 上传账 `viewport_ledger` 里的 `skin_count_by_model` 要真窗口
  （`has_a_real_window()` 在无窗口宿主上按名拒绝，`src/gui/interface_reading_operators.cpp:143`）。

无窗口宿主那一侧**有**的逐模型计数只有 `skins`：`appearance` 那句话里的
`skin_count=2 skin_count_by_model=1,1`。但装配今天只有**整批一个**姿态身份，两条臂都蒙两份，
所以这一格分不开两臂。同一份工程、同一枚 exe、各起一个无窗口宿主，量出来是这样：

    A（这一拍只动模型 1，新建一个键）:
      edit on position 1 (identity '#2'): ok=True ... frame 5 had_key=false has_key=true changed=true
      appearance: skin_count=2 skin_count_by_model=1,1
      phase delta: evaluation_replay calls=2 ms=0.085 | viewport_assembly calls=2 ms=0.444 | state_and_log calls=19
    B（这一拍两个模型各动一次）:
      edit on position 0 (identity '#1'): ok=True ... frame 5 had_key=false has_key=true changed=true
      edit on position 1 (identity '#2'): ok=True ... frame 5 had_key=false has_key=true changed=true
      appearance: skin_count=2 skin_count_by_model=1,1
      phase delta: evaluation_replay calls=4 ms=0.144 | viewport_assembly calls=2 ms=0.126 | state_and_log calls=25

（两臂的 `viewport_assembly` 都是 2 次：这一臂读了两次 `appearance`，一台一次；那一格量与臂无关，
只与"这一臂要了几次批次"有关。）

同一份工程走一趟 dump（它一个编辑也不做）读到的是：

    model_usage = [{"index": 0, "runtime_builds": 1, "sampler_builds": 1, "skins": 0},
                   {"index": 1, "runtime_builds": 1, "sampler_builds": 1, "skins": 0}]
    model_usage_totals = {"runtime_builds": 2, "sampler_builds": 2, "skins": 0}
    摘要行: ... models=2 runtime_builds=2 sampler_builds=2 skins=0 runtime_builds_per_model=1,1
            sampler_builds_per_model=1,1 skins_per_model=0,0 asset_parses=2 identities=10

于是验收第 5 条（"把两臂改成两个模型都动，逐模型计数那一格必须变化"）今天**读不出来**：它要的是逐模型的
`sampler_builds`，而那一格在无窗口那一侧没有出口。

### 三、差了多少（按码推的，不是读数；正因为没有出口才只能推）

`SkeletonEvaluator::sampler_for` 只在某一份模型的 `MotionIdentity` 变了时重绑那一份
（`sampler_builds` 那一份 +1），随后 `resident_->clear()` 把整批运行态丢掉，`keep_the_state` 再把每一份
各建一次（`runtime_builds` 每份 +1）。所以 A 臂该读 `sampler_builds_per_model=1,2`、B 臂该读 `2,2`；
而 `runtime_builds_per_model` 两臂都是 `2,2` —— 逐模型的**采样器**那一格是今天唯一分得开两臂的格子，
逐模型的**运行态**那一格要等 03/04 把失效逐模型化之后才分得开。这一推没有读数背书，正是这一票做不下去的原因。

给 03/04 的契约（等出口有了才读得到，现在只是它的形状）：A 臂 `sampler_builds_per_model=1,2`、
B 臂 `2,2`；03/04 落地之后 A 臂的 `runtime_builds_per_model` 会从 `2,2` 变成 `1,2`（模型 0 那一格不涨），
B 臂仍是 `2,2` —— 同一条待测项的读数因此从"只分得开采样器"变成"两格都分得开"，读数行不需要改形状。

### 四、需要主控定的一件事

补那一侧的读数出口，最小的形状是**一条会话 NamedReading 行**（只加读数，不改任何行为）：

- `src/session/session_decls.cpp` 的 `session_decls()` 表里加一行（`SessionDeclKind::NamedReading`、
  `SessionDeclContext::Session`）；
- `src/session/session_rows.{h,cpp}` 加那条 row 的实现，答案取 `session/model_usage_cells.h` 那唯一一份
  （`model_usage_columns` 的那句 + `model_usage_rows` 的 JSON），不另存第二份；
- 代价：`docs/api/**` 是 `--api-json` 渲染出来的副本，要重钉；判"打包文档 == --api-json"那一族
  （`test_108` / `test_128` / `test_84b` / `test_182`）要重跑并跟着重钉。`test_32` 那张
  `want_context_rule` 是动态的，会自己跟上。

这是改产品，越出这一票的边界，所以停下报告。三条出路：

1. 把这一票加宽成"顺手加这一行读数出口"，待测项与它一起交 —— 那时两臂读数与反证都成立（我建议这条：
   出口是 03/04 迟早要的那一格，而这一票正是它的第一个读者）。
2. 那一行出口放进 03/04，这一票先落"只记装配相位 + 逐模型蒙皮 + 两臂各自的 duration_ms"，逐模型重建那几格
   记成缺席并带一格 `restand_on_reading`（`benchmarks/cost_vs_project_size.py` 的
   `read_only_command_slope` 就是这条先例：只记不判 + 一格"什么时候该重新立"）。这时验收第 5 条改成
   "两臂的 duration_ms 与装配相位各自成格，反证靠手工换臂"，票面要重写。
3. 这一条待测项先不做。

### 五、这一趟没有做什么

- 没有写 `benchmarks/` 下的任何模块，也没有抽 `two_instances_of` 的共享 helper：两件事都等上面那一条决定
  （待测项怎么读，决定它要不要那份 helper）。抽 helper 这件事本身没有争议，实施时照票面做。
- 没有写测试模块（296 号留着；这一条没有判据，也就没有要判的）。
- `src/**`、`assets/**`、`assets/fixtures/manifest.json`、`mise.toml`、`mise-tasks/**`、`tests/**`
  一个字节没动。
- `mise run build` 跑过（`[OK] build/mmdm.exe`）；没有跑测试档：这一趟没有任何新代码要判。

## 判不了什么

不判绝对性能；不判超过两个模型的规模；不判这条读数与机器状态之间的因果关系。
