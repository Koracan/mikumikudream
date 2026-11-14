# 10b3: 宿主面搬进新宿主层，界面层指过去

**What to build:** 界面层手上那台宿主搬进它该在的层：`src/control/host.{h,cpp}` 的 `SessionHost`（会话那一格、手里那张画面（10b1 搬来的那一份）、问人的答案、离屏设备、视口像素对那一钩 `HostView`、检查点那条监听者 `CheckpointOnScopeClose`、脚本作用域 `open_a_script_scope`）与 `host_session_lender.{h,cpp}` 一起进 `src/host_next/`；`src/gui` 只认识新宿主，`git grep -n 'control/host.h' -- src/gui` **零命中**（今天三处：`shell.h`、`session_executor.cpp`、`control_port.h`；一处例外都不许留）。控制端口那一支（`src/control/control_port*`）仍住原处，跟着这台宿主走（它分派的每一支都进这台宿主的 `call`）。

这一票**不改 39 条的签名**：宿主里面那一格会话仍是 `AppSession`（三份值在它里面），借条与落地点仍由它发；换的只有"谁持有它、它在哪一层"。所以产品行为一个字不变，判据是三份读数逐字相同。

**Blocked by:** 10b1, 10b2

**Status:** ready-for-agent

- [ ] `src/host_next/` 里有整个宿主面：会话、手里那张画面、问人答案、离屏设备、视口像素对那一钩、检查点监听者、脚本作用域（贴成员表与行数）
- [ ] `src/control/host.{h,cpp}` 与 `host_session_lender.*` 只剩控制端口自己用的那一半
- [ ] **界面层零 `control/host.h`，是零命中不是"只剩一处例外"**（用户裁决 2026-11-13）：`git grep -n 'control/host.h' -- src/gui` 输出为空（今天那三处 `src/gui/shell.h`、`src/gui/session_executor.cpp`、`src/gui/control_port.h` 全部改指新宿主，不留转发头、不留别名）
- [ ] **GUI 的三条读数与今天逐字相同**：`mmdm_gui.exe --self-test`、`mmdm_gui.exe --smoke-test`、`mmdm_gui.exe python --script <同一条脚本> --model assets/fixtures/chain-hang.pmx --start 0 --end 30`（离屏平台）三条输出逐行比对为空（贴两边的行；报告里给出结论行的原文）
- [ ] `mmdm_gui.exe --api-json` 仍是 **111 = 72 + 39**，那 39 条逐条与改前相同（这一票不动表）
- [ ] 控制端口仍跑得起来：同一支 GUI 的 `--port` 与 `python` 两条路都不变；贴一条真的端口请求与它的答案
- [ ] 一跑一台宿主：旧的 `SessionHost::the_one` 不再被界面层用（读数：`grep -rn 'SessionHost::the_one' src/gui` 为空），也没有第二台并存的宿主
- [ ] 临时边逐条记在这里，10b4 / 10c 各删哪一条写清：`mmdm_host_next → mmdm_session`（宿主的会话仍是旧会话聚合）随 10b4 消失；`mmdm_host_next → src/control`（端口库）随 10c 消失
- [ ] 器械 `instrument done steps=442 failures=0` 逐字不变；fast 134 绿；full 196 绿（先 `mise run portable-build`）
- [ ] 没有为迁移留兼容口（别名、转发、兼容 accessor、第二套宿主、临时打包结构、旧签名并存）

## Comments

为什么先只换"谁持有"：把宿主挪到它该在的层、让界面层认识它，是纯管道。而"会话那一格换成 `session::Session`"必然同时改 39 条的签名——借条与落地点是它们今天拿到会话的唯一路径，换了会话就没有借条可发。两件事一起做，就没有"产品一个字没变"的那份读数可用；分开做，这一票的判据是三条逐字相同的输出，10b4 的判据是 39/39 与真跑。

为什么允许两条临时边：`host_next → session`（旧）与 10a 记下的 `session → session_next` 同形，都是"旧的那一份仍在产品里、新的已经搬到独立库"的过桥；`host_next → control`（端口库）是"端口跟着宿主走"的过桥。两条都在 10b 这一族里死掉（前一条 10b4、后一条 10c），不留到 11。

为什么不是"第二套宿主"：一跑一台，界面层只认识新那一台；旧那一台的类随 11 删，命令行在 10c 之前仍用它的自己那一份实例（不同进程）。
