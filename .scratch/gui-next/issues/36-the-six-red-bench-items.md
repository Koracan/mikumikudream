# 36: bench 有六条待测项在 main 上就是红的

**What to build:** 把 `mise run bench` 修回绿——六条既有待测项与当前 API 漂了。

**Evidence（票 34 的实现者在整跑里量的，我用主 checkout 复核过同一批）**：

| 待测项 | 症状 |
| --- | --- |
| `in_process_command_cost` | `set_profile` 传的参数名还是 `name=`，现在是 `profile=` |
| `one_beat_occupancy` | `new_project` 的答案没有 `data` 格，脚本里 `['data']` 取不到 |
| `command_phase_magnitude` | 同上 |
| `single_key_write_cost` | 同上 |
| `read_only_appearance` | `appearance` 的 `data` 现在没有 `preview` / `start_frame`（身份两格 None → invalid） |
| `read_only_evidence` | 同上 |
| `long_range_bake_magnitude` | `export_baked_vmd` 写出 **-1 字节** |

结果是 `mise run bench` 整跑 exit 11（有条目没交回读数），新加的待测项再绿也过不了。

**Blocked by:** 34

**Status:** done（读数在下面）

## 每一条都要判一次「是条目旧了，还是产品坏了」

- 参数改名 / 答案少一格 → **条目旧了**，改成现在的 API，并在条目里说清它量的是什么。
- 身份格（`preview` / `start_frame`）拿不到 → 先确认 `appearance` 是否**该**有这两格；该有就是产品的缺陷（另外立票，别在 bench 里绕过），不该有就把条目的身份换成现在真有的东西。
- **`export_baked_vmd` 写出 -1 字节最可疑**：那不是「条目旧了」的形状。查清是导出算子真的坏，还是条目传错了参数。若是产品坏了，**报我**，别在 bench 里把它调成绿的。

## 处置（每一条都判过「条目旧了 / 产品坏了」）

整跑逐条点名时还多出两条不在上表里的红（edit_excess_over_digest_growth、idle_export_preview_load_readings），以及一条「绿着但量的是失败请求」的（read_only_command_slope）；一并按同一把尺判。

| 待测项 | 判定 | 处置 |
| --- | --- | --- |
| in_process_command_cost | 条目旧了 | set_profile 的 name= 改 profile=；select_bone / set_frame 的答案没有 data 格，脚本与声明里那两处 ['data'] 去掉 |
| one_beat_occupancy | 条目旧了 | 装会话的最后一行 set_preview 没有 data 格；改成调完 set_preview 再 result = state['data']，preview / has_motion 两格仍从同一次会话取 |
| command_phase_magnitude | 条目旧了 | 括号里的 set_frame 没有 data 格（声明那一格早就没有，代码漂了）；appearance 的 data 不再带 preview / start_frame，身份三格改读同一次会话的 state；世界那本账改按括号前后 steps 的差值判（括号里的 appearance 会紧跟一读，把最后一格变成命中） |
| single_key_write_cost | 条目旧了 | new_project / add_model / switch_physics / open_motion 都没有 data 格，四处 ['data'] 去掉 |
| read_only_appearance / read_only_evidence | 条目旧了 | 两条算子只答各自那份内容（appearance：frame / edit_identity / view_key / pose_sha256 / physics_advanced；evidence：模型与产物），不再带 preview / start_frame；身份三格改从同一次会话的 state 读数取 |
| long_range_bake_magnitude | 条目旧了（**不是**产品缺陷） | export_baked_vmd 只是**起**这一趟，烘焙在 worker 里跑，旧脚本发完就 os.path.getsize，所以 -1。改成发完轮询 export_progress 到 finished（上界 EXPORT_TIMEOUT_SECONDS = 300），export_ms 含等待，读数加 export_finished / export_ok / export_problem。单独复现（miku + lamb-long、set_frame(300)、7191 帧全片烘焙）：ok=true、bytes=83098461、盘上文件 83098461 字节 —— 导出算子正常 |
| edit_excess_over_digest_growth | 主语已不存在 → **删** | 它减的是相位账的 edit_digest.ms；Phase::EditDigest 在 src/ 里没有一处 note，digest 的 edit_data 档答的是这一版的 identity（不是一份摘要的耗时），分母不存在。整条待测项与只属于它的代码一并删掉；read_only_command_slope 保留 |
| idle_export_preview_load_readings | 条目旧了 | beat_viewport 不再有 beat_clock 块；画面身份从 identity / batch_sha256 / camera_matrix_sha256 变成单个 picture 串。span 的钟改成画面自己那本 draws / world_moves 计数，picture 串当身份；refresh_widgets 与 call 两半照旧 |
| read_only_command_slope | 条目旧了（整跑里绿，但量的是失败请求） | READ_SCRIPT 里 select_bone / set_frame 取 ['data'] 会 KeyError，而 bracket() 不检查答案状态，于是量到的是两条失败请求的往返。去掉 ['data']，bracket() 现在对非 ok 的答案红；声明里那一格同步改 |

## 判据

- [x] `mise run bench` 在干净的 main 上 **exit 0**，每条待测项 `status=measured` 且 `invalid=-`；给整跑的读数文件片段。
- [x] 九条各自的处置写进票面：修 / 删（主语已不存在的就直接删）/ 报缺陷。
- [x] 若判定 `export_baked_vmd` 是产品缺陷：给出最小复现（算子调用 + 输出字节数 + 期望），并单独立票；**不许**把那条待测项改成能过。
- [x] 不新增算子；`benchmarks/` 之外尽量不动。

## 不许碰

runner 与 registry 的判据、`src/`（除非上面那条「产品坏了」——那时是**另立票**，不是顺手改）。

## 读数

一次整跑（干净 main + 本票，20261119T170744Z-bench）：12 item(s), 12 measured, 0 void, 0 invalid, elapsed 175.640s，exit 0。人读与机读两份都逐条是 status=measured / invalid=-。

合并 34 之后（integrate，13 条，20261119T171152Z-bench）：13 item(s), 13 measured, 0 void, 0 invalid, elapsed 183.689s，exit 0。
