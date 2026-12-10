# 07: 工具链走上新表面

Parent: ../spec.md

**What to build:** 生成调用文本的那几处（开场调用串、打包验收、mcp 客户端、benchmark、vendor harness）改成生成 mmdm.ops 的函数调用，不再生成字符串入口。旧形状在这些地方不留消费点。

**Blocked by:** 02

**Status:** resolved

- [x] 开场调用串、打包验收、mcp、benchmark、vendor harness 里不再出现 invoke_operator
- [x] 开场调用串生成的脚本在新表单下跑得通
- [x] 打包验收与 benchmark 都绿
- [x] mcp 的 run 动词仍能把脚本的答复带回来

## Comments

- 分支 pas-07；提交 fe2fc231 `tools: the call text is mmdm.ops`（claim 是 79df6682 `docs: claim ticket 07`）。
- 读数：`mise run build` OK；`mise run test --tier self-test -j 4` 392/392 绿；`mise run test --tier fast -j 4` 720/720 绿（两份读数同一份 exe，exe-sha256 bfe732c3d76e566b1d6576577195a984051e082eb65329b89404a19ab9646472）。
- grep：`grep -rn "invoke_operator" tools mcp benchmarks scripts` 排除 `tools/package_docs/` 后 0 处；同样范围里 `['data']` / `get('data')` 也 0 处。
- 开场调用串实跑：`tools.session.door.door_lines` 拼成 build/door-probe.py，`./build/mmdm.exe python build/door-probe.py` rc=0，读 BONES 5 FRAME 0 MOTION True。
- 打包验收：`mise run portable-build` OK；`python tools/portable/pack_portable.py --stage-only`（$MMDM_PYTHON_ROOT 指向 mise 的 3.14.7）全绿，host 与 control port 两族都在里面；`check_portable_window.check_window_path` 与 `check_window_path_entry_name` 在 build/dist/stage 的包树上各 rc=0（16 次调用全部返回，保存前后与重开后摘要都是 30a8cf53…）；`mise run test --pattern test_11_portable_package.py -j 4` 14/14、`--pattern test_16_packaged_acceptance_extended.py -j 4` 8/8。
- benchmark：`mise run bench one_call_cost --rounds 1 --calls 3` 绿，四条臂都有读数（no_op 0.90us / select_key 9.60us / set_frame 5.80us，上限 20us / motion_set_key 15.60us）。
- mcp：在 build/mcp-probe 的临时包里 `--session start` 起无窗口宿主，`mmdm-mcp run` 成功的一条把脚本的 stdout 与 `{"frame":0,"bones":0}` 带回来（rc=0），失败的一条 `--json` 答 status=error、message 是 `AttributeError: module 'mmdm.ops' has no attribute 'no_such_operator'`（rc=1）。
- 偏差：door.py 的 door_codes / door_script 删掉，改成 door_code(name, params) 给一条调用、door_lines 给整串，benchmark 与打包验收跟改（tests/door_support.py 的 `door_lines as door_script` 不动）。fidelity.py 从 `session.door` 取 door_lines，不再经 tests 的 door_support。check_portable_window 的 steps 不再带 ok / said（失败现在抛异常，没有读者），随之删掉「every call answered ok」那一条与 entry name 下重复的 ok 判定。
- fidelity.py 一改，本机部署副本与仓库配方不再逐字节相同，self-test 的 test_20 红过一次；按它给的修法跑了 `python tools/vendor/verify_saba_harness.py --deploy`（写仓库根的 .local/vendor/saba-harness，不入库），之后 4/4 绿。
- 注意：那份部署副本在仓库根的 .local 里，所有工作树共用；本票合并前别的工作树跑 self-test 会看到「配方（旧）≠ 部署（新）」而红 test_20，合并后一致。
- 待办不在本票范围：`docs/agents/operator-usage.md` 第 5 行仍写着 `invoke_operator(name, **params)` 与「四种拒绝」，需要写 Python API 文档那一票顺手改。
- 注释：没有新写代码注释；door.py 的模块 docstring 跟着改了两个助手名。

