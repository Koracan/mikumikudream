# 16: 先量满帧动作，再谈改哪一行

**What to build:** 造一份每轨每帧一键的动作，跑一次 `one_beat_occupancy`，把四个相位与上传账的读数留下。本票不改产品代码。

**Blocked by:** 无

**Status:** resolved

- [x] 用 `tools/mmd_harness/scale_motion.py` 造出每轨每帧一键的动作，键总数与生成参数由读数点名
- [x] 同一份动作跑 `one_beat_occupancy`，四个相位的读出与上传账一起落进 `build/bench-results/`
- [x] 再跑一次同一份动作：键总数与相位调用次数逐格相同（样本可复现，不是一次性的）
- [x] 报告里点名"每拍的哪几笔与键总数成正比"——不是猜，由两档键数的同一次跑内两臂之差给出
- [x] 产品一个字节没改：本票只加读数与样本

## 今天的样子

`scale_motion.py` 的默认档是 206 轨 × 73 键 = 15038 键（与真动作 lamb-long 同量级），把 `keys_per_track` 提到 `span+1` 就是每轨每帧一键。仓里随包的单关节摆夹具（`assets/fixtures/single-joint-pendulum.vmd`）只有 2 根轨、2 个键，不是这一条要量的量级，所以两臂都由生成器在真资产上造。目标"一拍 ≤ 25 ms"只写在 `benchmarks/one_beat_occupancy.py` 的 docstring 里，只记不判。

## 判不了什么

- 本票不判"卡不卡"：时长只进 bench，"不卡"由 19 那三条计数判据回答。
- 哪一相位最贵是本票的产出，不是它的前提——所以本票不预设答案。

## Comments

### 做了什么

- `benchmarks/one_beat_occupancy.py` 现在在同一次跑内跑两臂：同一台真显示窗口、同一份模型（`.dsh/tda/miku.pmx`，206 根骨、25164 顶点）、同一条帧域（0..7191），只有"每轨键数"这
  一个旋钮不同：
  - light：`scale_motion.DEFAULT_KEYS_PER_TRACK` = 73 键/轨 ⇒ 206 × 73 = 15038 键（1669280 字节）；
  - dense：`scale_motion.DEFAULT_SPAN + 1` = 7192 键/轨 ⇒ 206 × 7192 = 1481552 键（164452334 字节，每轨每帧一键）。
- 样本每次跑由 `tools/mmd_harness/scale_motion.py` 的 `build_sample()` 生成，落点是
  `build/test-tmp/bench-one-beat/samples/{light,dense}.vmd`（gitignored）。生成参数就是上面那三格：
  `span=7191`、`keys_per_track=73 / 7192`、轨道 = `mmdm inspect` 自报的 206 个骨名，模型名一并写进文件头。
  没有第二份字节布局；样本不入库（生成物，其中一份 164 MB）。重生成一次的命令：
  `python benchmarks/run_bench.py --_item one_beat_occupancy:one_beat_occupancy`（整趟是
  `mise run bench --no-build -- --label <label>`）。
- 每臂装两遍（同一份字节），每遍：装（模型 + 动作 + 实时预览）→ 热身 10 拍 → 读相位账 → 等 30 拍 →
  再读相位账 → 读上传账（`viewport_ledger`）与时间视图（`time_view`）。热身那 10 拍排除管线建立与第一份
  顶点流上传；窗口必须正好走 30 拍（轮询多走一两拍的那一段不收货、重开），所以两遍的原始 calls 也逐格相同。
- 臂的身份写在读数里：动作路径、键总数、轨数、每轨键数、span、字节数、sha256、逐字装载命令行、预览、
  世界帧、起始帧；条目自己的身份仍是 `{"op": "phases"}` + `real-time` + `world 0` + `start 0`。
- 上传账那条路从"第二台窗口跑脚本探针"改成"同一台窗口的 `viewport_ledger` 算子"：少一台窗口，两臂的账
  与相位来自同一次会话（读数里的 `upload_ledger.source` 说这件事）。

### 读数在哪

`build/bench-results/20261027T103144Z-bench-ticket16.txt` 与同名 `.jsonl`（gitignored）。这一跑 13 条
待测项全部 measured、0 void、0 invalid（`[RUN] items=13 measured=13 void=0 invalid=0 elapsed=214.451s`）；
本条的 `[ITEM]` 行是 `readings=282 status=measured invalid=-`，`[IDENTITY] ... preview=real-time
world_frame=0 start_frame=0`。读数键按 `arm.light.*` / `arm.dense.*` / `diff.*` 起头。

样本可复现：两次独立生成（探针一次、bench 一次）逐字节相同 ——
light `0df61f29a599395ae5f358ed89f239ef1ef21ad2cbba32302f04b245fa68edf3`、
dense `5b4564cd98b06889ed15b23f9a0b1333dd941e9acd3163594bc92aa36e13fca6`；两臂各自的 pass 1 / pass 2
键总数与每相 calls 逐格相同（calls 见下面那条，毫秒见下表）。

### 关键数字（一拍 = 30 拍的平均；这台机器当时不空，同跑的标定是 19.1 / 20.0 / 23.8 / 28.4 / 30.0 ms）

| 相位（ms/拍） | light 15038 键 pass 1 / 2 | dense 1481552 键 pass 1 / 2 | 两臂之差（pass 1） | 每多一个键每拍 |
| --- | --- | --- | --- | --- |
| real_time_world_advance | 0.645 / 0.778 | 0.705 / 0.779 | +0.059 ms | +4.0e-05 µs |
| viewport_assembly | 2.180 / 2.166 | 2.230 / 2.429 | +0.050 ms | +3.4e-05 µs |
| viewport_beat_hand_over | 0.138 / 0.036 | 0.054 / 0.060 | -0.083 ms | -5.7e-05 µs |
| viewport_beat_upload_and_draw | 0.512 / 0.569 | 0.521 / 0.660 | +0.008 ms | +5.7e-06 µs |
| 一拍（四格之和） | 3.475 / 3.550 | 3.509 / 3.929 | +0.034 ms | +2.3e-05 µs |

- calls/拍：两臂两遍、四个相位都是 30 / 30 = 1.0（原始 calls 都是 30；`window_tries` 说等拍那一段重开了
  几次：light pass 1 重开 2 次，其余 1 次）。`state_and_log` 那几格是端口请求自己付的账（10..13 次），
  不在这四格里。
- 上传账（两臂两遍逐格相同）：`uploaded_vertex_bytes=805248`（25164 顶点 × 32 字节，每拍整条流）、
  `uploaded_index_bytes=0`、`skin_count=1`、`created_vertex_buffers=0`、`created_index_buffers=0`、
  `created_material_buffers=0`、`created_world_line_buffers=0`、`last_scene_frame=0`，批身份
  `frame:0/start:0/preview:current-state/sequence:<N>/edit:1/instances:1/vertices:25164/indices:100233`。
- 时间视图：`rows=1`、`filter=selected`、`row_model_rows=305`，可见那一行的格子数
  light = 73、dense = 7192（98.5 倍，正好是键数之比）。

### 两臂之差点名了哪几笔与键总数成正比

四格**一笔都没有**。键总数涨 98.5 倍（+1466514 键），一拍总共只挪了 +0.034 ms，而同一条臂两遍之间
差 0.075 ms（light）与 0.42 ms（dense）—— 两臂之差比同臂两遍的抖动还小，且 dense 的第二遍比第一遍慢
0.42 ms，比两臂之差大一个量级。逐相位看：|差| ≤ 0.084 ms，`viewport_beat_hand_over` 那一格还是负的
（-0.083 ms）。上传账那三笔（整条顶点流 805248 字节、索引 0 字节、蒙皮 1 次、新建缓冲 0）两臂逐格相同，
它们与**顶点数**成正比，不与键数。

读数里唯一与键数严格成正比的是时间视图的格子数（73 → 7192，98.5 倍）。它不在常驻那一拍里：那一拍没有
一格相位收它的钱，所以"每拍哪一笔与键总数成正比"的答案是"这四格里没有"。这条事实正好是 17 / 19 的
起点，见"越界与跨票"。

### 判不了什么

- 不判"卡不卡"，绝对毫秒只记不判；这台机器不空（标定与同臂两遍的抖动都在上面），正式读数要在空机器上
  再跑一次。时序上的结论只有同一次跑内两臂之差能用。
- 时间视图的格子重建**有多贵**，这一条答不了：它在显示帧同步（换帧、播放）时才重建，不在这四格里。
  这一条只交出它的规模（格子数），耗时那半没有读者。
- 只量了"模型站在第 0 帧、物理照跑、实时预览"这一种拍；播放与拖拽/擦洗那两条路的每拍形状不在这里。
- 样本的键值是人造的线性曲线、求值帧是 0：键的条数是变量，键上的插值/曲线代价没有被练到。
- 这一条现在要真资产 `miku.pmx`（之前用的是仓里那对 4 骨 2 键的单关节摆夹具）；没有那份资产的机器上这条
  待测项作废（与 `cost_vs_project_size` 同一条前提）。换模型会让这里的绝对毫秒整段搬家，两臂之差不搬家。
- 两臂是"同一台窗口里的同一次会话"，不是跨窗口对照：窗口自己的预热被热身那 10 拍收走，但换窗口不在这份
  读数里。

### 越界与跨票

- 产品源码一个字节没动（`git diff cdb0bc30 -- src/` 为空）。本票只动 `benchmarks/one_beat_occupancy.py`。
- 样本不入库：每次跑到 `build/test-tmp/bench-one-beat/samples/` 重新生成，参数与 sha256 都在读数里。
- 跨票：17（时间视图不再每拍重建格子）拿到的是"格子数与键数严格成正比、而它不在那一拍里"；19（计数取代
  秒表）拿到的是"那四格每拍各调用 1 次、上传那三笔与键数无关"这两个事实。它们各自的判据不在本票。
