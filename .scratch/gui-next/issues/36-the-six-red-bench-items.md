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

**Status:** ready-for-agent

## 每一条都要判一次「是条目旧了，还是产品坏了」

- 参数改名 / 答案少一格 → **条目旧了**，改成现在的 API，并在条目里说清它量的是什么。
- 身份格（`preview` / `start_frame`）拿不到 → 先确认 `appearance` 是否**该**有这两格；该有就是产品的缺陷（另外立票，别在 bench 里绕过），不该有就把条目的身份换成现在真有的东西。
- **`export_baked_vmd` 写出 -1 字节最可疑**：那不是「条目旧了」的形状。查清是导出算子真的坏，还是条目传错了参数。若是产品坏了，**报我**，别在 bench 里把它调成绿的。

## 判据

- [ ] `mise run bench` 在干净的 main 上 **exit 0**，每条待测项 `status=measured` 且 `invalid=-`；给整跑的读数文件片段。
- [ ] 七条各自的处置写进票面：修 / 删（主语已不存在的就直接删）/ 报缺陷。
- [ ] 若判定 `export_baked_vmd` 是产品缺陷：给出最小复现（算子调用 + 输出字节数 + 期望），并单独立票；**不许**把那条待测项改成能过。
- [ ] 不新增算子；`benchmarks/` 之外尽量不动。

## 不许碰

runner 与 registry 的判据、`src/`（除非上面那条「产品坏了」——那时是**另立票**，不是顺手改）。

