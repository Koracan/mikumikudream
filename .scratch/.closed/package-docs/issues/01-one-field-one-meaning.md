# 01: 一个字段一个意思（协议升到第三版）

**What to build:** 同一条请求无论落在哪一封信封上，那个表示判定的一格都表示同一件事：这一条判定是「是」才是真。于是「判定是」为真与「判定否」的退出码不再同时出现；那根线报出的协议号随这次语义重锚升到第三版（响应里那一格、数据目录里那份端口文件、机器可读出口里那一格、判据侧那份字面量，四处一起动）；这次重锚记成一条新 ADR，旧的那条 ADR 一字不改。

**Blocked by:** None (can start immediately)

**Status:** done（2026-10-08 实施并合入 master；分支 pkgdocs/control-port，提交 2ede363，验收证据见文末 ## Comments）

## 验收清单

- [x] 普通那条路（问状态 / 问控件读数 / 跑算子 / 跑脚本）的那一格改成「判定是才是真」：退出码为「判定否」而没被拒的时候它是假
- [x] 控制类那条路行为不变（它本来就是「判定是才是真」）
- [x] 两封信封对同一个结局给出同一个答案 —— 有一条判据直接判这件事
- [x] 响应与端口文件里报出的协议号是第三版
- [x] 判据侧那份字面量同步，且没有第三处手写这个号
- [x] 既有那两条只钉旧语义的断言重锚到新语义
- [x] 那个随包客户端不受影响（它只读退出码），净化环境里那条端口门槛仍绿
- [x] 新 ADR 记下这条重锚（一个字段一个意思、为什么升号），旧 ADR 不改写
- [x] 产物字节零变化（模型 / 动作 / 动画导出 / 清单 全绿）
- [x] 历史目录里过时的协议号不改写

## Comments

**2026-10-08 收账（tech lead）。** 实施分支 `pkgdocs/control-port`，提交 `2ede363`，合入 master `bad29d2`（工作树 `.dsh/wt/pkgdocs-control-port`）。

整个计划在收账那一天的整跑读数：全量档 `mise run test --tier full` = **passed 2486 / failed 0 / errored 0 / skipped 0**（elapsed 429.2s；含包判据、净化环境那几族与 `test_86` 的重复链接）；自检档 `mise run test --tier self-test` = **passed 217 / failed 0**。

**落地**：响应里 `ok` 那一格统一成声明那一句 —— 「这条请求自己判定的答案是『是』」（`exit_code == 0 && !refused`）。唯一实现：`src/gui/control_port.cpp` 的 `outcome_judged_yes()` 与它的 JSON 形态 `ok_json()`，两封信封（`response_json` / `control_response_json`）都只调它 ⇒ 「同一个结局 ⇒ 同一个答案」是**结构上**成立的。协议号 `mmdm.control/2` → `mmdm.control/3`；新 ADR `docs/adr/0032-one-field-one-meaning.md`。

**我复验的读数**：`python tests/run_all.py --pattern "test_92_control_port.py"` → **136 passed / 0 failed**；两条旧语义断言已重锚（`test_92:815-818`「脚本自己抛 ⇒ ok=false」与 `:2121-2122`「被打断的 run ⇒ ok=false」）；新判据 `test_both_envelopes_read_that_one_field_the_same_way` 拿两封信封上 `(exit_code, refused)` 相同的三档比 `ok`；端口文件那一格协议号也钉上了（此前只有响应那一格有判据）。
**协议号只有三处**（`grep -rn "mmdm.control/"`）：`src/control/control_port_declaration.cpp` 的 `control_port_protocol()`（唯一来源，响应 / stdout 那一行 / 端口文件 / `--api-json` 都读它）、`tools/portable_common.py` 的 `PORT_PROTOCOL`、`tests/test_92_control_port.py` 的 `PROTOCOL` —— 没有第四处。`tests/test_97/98/99` 那几处是 `mmdm.control/999` 的 decoy（包装程序不认版本），`.scratch/mcp-front-end/` 那几处是历史，都没动。

**反证（实施者跑的）**：把普通那一格改回旧读法 `!refused` 重建 ⇒ `test_92` 133 passed / **3 failed**，红的正是新判据的 (1, 否) 那一档与那两条重锚断言；还原重建后 136 / 0。
**随包客户端不受影响**：`mcp/**` 未改、全文不出现 `protocol` / `mmdm.control`（只读退出码）；`test_99` 20 passed；净化环境那条端口门槛在 `mise run pack` 里绿（读数 `protocol=mmdm.control/3 ok=True exit_code=0`）。
**产物字节零变化**：只改一个响应字段的取值与一个版本串；`test_08_manifest` 29 passed；包内那份 Python API 说明不印这个号（实测出口里 `mmdm.control` 命中 1 次，由它渲染出来的那份文档命中 0 次）。`docs/adr/0031-*.md` 与 `.scratch/**`、`mcp/**` 在 diff 里 0 命中。
