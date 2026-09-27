# 08: manifest、报告与确定性

**What to build:** 让每一次烘焙都可追溯、可断言——「稳定」与「可复现」变成数字，而不是感觉。

**Blocked by:** 06, 07

**Status:** in-progress（t08a 已交付；H1 统计等票 06 的烘焙产物）

- [ ] 每份产物附带 manifest：输入资产的路径与哈希、物理 profile 名与版本、子步数 N、Bullet 版本、工具版本、坐标与单位约定
- [ ] 一条命令产出报告：H1 不变量统计（位移上界、碰撞组内持续重叠、相邻帧速度上界）与判定结果
- [ ] 同一输入 + 同一二进制连跑两次，产物与 manifest 逐位相同
- [ ] 报告与 manifest 是机器可读的，供 09 消费
- [ ] 报告在失败时给出非零退出码
## Comments

### t08a（本段交付：manifest 写出/校验 + report 算子骨架 + 确定性比较器）

- 分支 `t08-report`（worktree `.dsh/wt/t08`，基于 `impl/cli-bake-pipeline` HEAD `edf4c65`）。
- 提交：`ab446f2`（t08a1 manifest 库）、`8ff093c`（t08a2 report 算子）、`370da0c`（t08a3 比较器 + 27 个用例）、`c1239b8`（t08a4 读侧类型校验）。
  **本票仍未完成**：票面第 2 条 H1 不变量统计需要票 06 的烘焙产物，留给下一段（t08b），本段没有开始做。
- 验收命令与实测数字：
  - 作者树：`cmd /c tools\test.bat` → `[OK] 100 个用例全部通过`（既有 73 + 本段新增 27；票 01/02/03/07 全绿）。
  - 从版本库 checkout 出来的树（plan §7）：`git worktree add --detach .dsh/wt/checkout-t08a4 c1239b8`
    然后在那个目录里跑 `cmd /c tools\test.bat` → `Ran 100 tests in 16.082s` / `OK` / `[OK] 100 个用例全部通过`、`[OK] tests`。
    同一棵树上再手工验一遍哈希通路：`report --write-manifest` 写出的 `outputs[0].sha256` = `cbafbf3714cbfe07346dc687baf31361fd4ade2464a1efbc28e7f6d2490b5892`，
    与 Python `hashlib.sha256(mesh.abc)` **逐位一致**；`report --verify` rc 0 + `[OK] report --verify: all sha256 digests and byte counts match`；
    把 ABC 的第 64 字节翻一位后 `report --verify` 给出 `outputs[0] role=mesh_abc … sha256 mismatch: expected cbafbf37…, actual 1d88d57a…`，rc 1。

#### `report` 算子的参数模式（本段的实现选择，票面要求写在这里）

plan §5 把 `report` 的参数冻结为 `--artifacts/--output`（H1 与 H2 报告的入口，属 t08b）。本段先立骨架，实现三个**参数模式**：

| 模式 | 行为 | 退出码 |
|---|---|---|
| `report --manifest <m.json>` | 人类可读摘要：工具/Bullet 版本、conventions（含 unit/fps）、timeline（fps/start/end/frames）、physics（profile 名+版本+sha256+substeps+gravity）、逐条 input/output 的 role/路径/sha256/字节数、warning 数；`[OK]` 收尾 | 0（读不了 manifest 才非 0） |
| `report --verify <m.json>` | 逐条**重算** inputs 与 outputs 的 sha256 与字节数并比对；全部一致 → rc 0 + `[OK]`；任一不一致 → rc 1 并逐条列出 `哪一条/role/路径/期望值/实际值` | 0 / 1（票面「报告在失败时给出非零退出码」的落地） |
| `report --write-manifest <out.json>` | 写侧的 CLI 缝：`--inputs/--outputs role=path[,role=path...]`、`--profile`（必需）、`--profile-name/--profile-version`、`--substeps`、`--gravity`、`--fps/--start/--end`、`--operators`、`--stamp 1` | 0 / 1 |

- `--format json` 时 **stdout 只有一份 JSON**（与票 03 的 `inspect` 同约定）；失败时人读 `[FAIL]` 行只走 stderr，rc 仍非零。
- CLI 的参数解析器（票 01）不支持裸开关，所以写时间戳要写 `--stamp 1`（`--stamp` 单独出现会被判成「缺值」）。
- 票 06/07 将来**直接调** `report/manifest.h` 的 `make_entry/write_manifest`（`report --write-manifest` 只是给 CLI 缝测试用的前端，不是给烘焙流程用的）。

#### `tools/check_determinism.py`：正反三次实测（一个不会失败的检查不是证据）

两个 run 目录各跑一次给定命令 → 逐文件 sha256；默认豁免 JSON 顶层字段 `generated_at_utc`（plan §6.1 硬要求 1），`--no-ignore-json-fields` 可关掉豁免。

| # | 命令 | 实测 |
|---|---|---|
| 1（正例） | 真管线：`mmdm abc_selftest` + `mmdm report --write-manifest … --stamp 1`（驱动脚本把两次的 stamp 改写成不同值） | `[OK] deterministic: 5 file(s) identical (1 exempted field note(s))`，rc 0 |
| 2（反例 A） | 同 1，但加 `--no-ignore-json-fields` | `[FAIL] 1 file(s) differ … manifest.json: sha256 32d3faf0… != 04064009…`，rc 1 |
| 3（反例 B） | 故意不确定的命令：`python -c "…write(str(time.time_ns()))" {out}/stamp.txt` | `[FAIL] … stamp.txt: sha256 1cfbfcbd… != 8451e5e2…`，rc 1 |

这三条同时是 `tests/test_08_manifest.py::DeterminismCheckerTest` 的用例（另加一条「文件只出现在一个 run 里」→ `run1 only` 报错）。
细节：`generated_at_utc` 只到秒，两次运行若落在同一秒，manifest 连 stamp 都逐位相同 —— 所以正例的驱动脚本显式把两次 stamp 改写成不同值，才能稳定压到「豁免」这条路径。

#### 票 06/07 作为写入方必须知道的约定

- 字段顺序固定：`schema, tool, bullet, conventions, timeline, physics, inputs, outputs, operators[, generated_at_utc]`；紧凑 JSON（单行 + 结尾换行）；算子参数按 key 排序。
- entry 路径一律正斜杠；**校验/摘要**时相对路径的解析顺序是「manifest 所在目录 → 当前工作目录」（manifest 是跟着产物一起走的文档，cwd 只作兜底；见下面的 t08a 补记 t08a6）。
- 写侧自洽校验（不满足直接拒绝写，绝不落半截文件）：`timeline.frames == end - start + 1`、`profile_name` 非空、`profile_version >= 1`、`profile_sha256` 为 64 位小写十六进制、`substeps >= 1`。
- `sha256_file` 是自研流式实现（1 MiB 一块，不整读内存；VMD 13.7 MB / ABC 更大都行）。正确性由 `test_sha256_matches_python_across_padding_and_chunk_boundaries` 对 11 种尺寸（0/1/55/56/63/64/65/1000/1048576/1048577/1200000）与 Python `hashlib` 独立对账。

#### 偏离 / 需要 tech lead 拍板的事

1. ~~`tool.name` 照抄 plan §6.1 示例的 `"mikimikudream"`~~ —— **已按 tech lead 要求改为 `"MikuMikuDream"`**（见下面的 t08a 补记 t08a5）。
2. `src/report/CMakeLists.txt` 除了 `mmdm_core` 还链了 `mmdm_io`（复用 `io/json_writer.h` 的转义，避免第二份 UTF-8 清洗实现）和 `bullet276`（`bt_bullet_version` 取自真正链接进来的 Bullet，带 `static_assert(BT_BULLET_VERSION == 276)`）。
3. `--verify` 不只查 outputs，也查 inputs（manifest 记 inputs 的哈希本来就是为了可复现性）。
4. 摘要里的「警告数」= 磁盘上能**便宜**看出的问题（文件缺失 / 字节数不符），不做全量哈希（那是 `--verify` 的活）。

#### 没有硬证据的部分

- H1 统计（票面第 2 条）**没做**：需要票 06 的烘焙产物（bake 的 VMD + 逐帧骨骼/刚体状态）。
- 「烘焙产物 + manifest」的端到端没跑：票 06 未落地。本段用的是票 07 的 `abc_selftest` 产物（真产物）与手写 manifest 两条路。
- 无头 Blender 往返（票 07 的 `tools/blender_abc_check.bat`）本段未复跑。
### t08a 补记（合并进集成分支后的两处改动）

tech lead 把 t08a 合并进 `impl/cli-bake-pipeline`（`87818a4`）后要求两处改动。分支已 rebase 到 `87818a4`（代码提交原样并入集成分支，reb 后只剩票面与本补记的提交）。

- `9a5dd46` **t08a5**：`tool.name` 由 plan §6.1 示例里的 `mikimikudream` 改为 **`MikuMikuDream`**；并且不再是第二处字面量——`src/report/CMakeLists.txt` 把顶层的 `${PROJECT_NAME}` / `${PROJECT_VERSION}` / `${CMAKE_BUILD_TYPE}` 注入成 `MMDM_TOOL_NAME` / `MMDM_VERSION` / `MMDM_BUILD_KIND`，§6.1 的 tool 段三者都与顶层 `project(MikuMikuDream VERSION 0.1.0)` **同源**（顶层改版本，manifest 跟着变）。实测：`tool = {"name": "MikuMikuDream", "version": "0.1.0", "build_kind": "Release"}`。
- `a415a49` **t08a6**：entry 相对路径解析顺序改为 **manifest 所在目录优先、cwd 兜底**（原先反了）。理由：manifest 是跟着产物一起走的文档，它写的 path 就是「我旁边这个文件」；cwd 优先会让「换个目录跑 --verify」核到另一个同名文件（甚至别处的旧产物还报 OK），与可复现/可追溯相反。

**判别用例 + 反证（实测）**：新增 `tests/test_08_manifest.py::RelativePathResolutionTest`——真产物与 manifest 放在 `sub/`，父目录（= `--verify` 的 cwd）放一个同名但内容不同的诱饵，在父目录里跑 `--verify` → 必须 rc 0 且摘要 `warnings (0)`。
把实现改回 cwd 优先后重建，这条用例**真的失败**：`outputs[0] role=mesh_abc mesh.abc: sha256 mismatch: expected 0d75f464…, actual 352eadd5… (bytes mismatch: expected 3513, actual 320)`（核到了 cwd 里的 320 字节诱饵）；改回 manifest 优先后全绿。另一条 `test_cwd_is_still_used_as_a_fallback` 钉住兜底路径仍然有效。

改动后的验收：

- 作者树 `cmd /c tools\test.bat` → `Ran 104 tests` / `OK` / `[OK] 104 个用例全部通过`（集成分支带来的既有用例 75 + 本票 test_08 的 29）。
- 从版本库 checkout 的树：`git worktree add --detach .dsh/wt/checkout-t08a6 a415a49` → 在该树里 `cmd /c tools\test.bat` → `Ran 104 tests in 17.162s` / `OK` / `[OK] 104 个用例全部通过`；该树里 `test_08_manifest` 的用例 29 个全绿。
- 同一棵 checkout 树上手工复核两条改动：
  - `grep -o '"tool":{[^}]*}' sub/manifest.json` → `"tool":{"name":"MikuMikuDream","version":"0.1.0","build_kind":"Release"}`；
  - 父目录放 320 字节同名诱饵、在父目录里跑 `report --verify sub/manifest.json` → `[OK] report --verify: all sha256 digests and byte counts match`，rc 0（核的是 manifest 旁边的 3513 字节真产物）；把真产物改坏一位后同一条命令 rc 1，报的正是子目录那一份：`expected 6373087c…, actual a6d1298a…`。

本票仍为 `in-progress`：H1 不变量统计（票面第 2 条）等票 06 落地后由 t08b 做。


