# 测试清理清单 03 续：§8 的 207 个"留"抽读 40 个

- 树：`56013848`（分支 `test-cleanup/19-spotcheck`）
- 射程：`audit-03-remaining.md` §8 那 207 个"留 / 候选是契约数 / 资产数 / 值"的模块里抽 40 个，跨 A-E 五族，优先挑结论是"候选是契约数 / 资产数 / 值"的。40 个模块、13489 行、1008 条 `assert*`。
- 状态：研究票。没有跑测试，没有改测试文件，没有改产品；只新增本文件。
- 尺子与 `audit-03-remaining.md` 同一把（spec 的六条裁决 + test-disciplines §0.3）：文本只判产品承诺里点名的标识符；只判"有哪些"，不判"有且仅有一个"；契约数留、清单数删；两侧同一份源即同义反复；期望值必须来自资产 / 规范 / 上游；处置默认删。
- 结论一句话：§8 的"留"大体站得住，但抽读中挑出 30 条 §0.3 候选（删 14、改 16），落在 22 个模块里；另外 18 个模块抽读后留。与 §8 的判断有出入的地方集中在三处：判据自己那份报告的措辞（审计 §9.4 那一族还漏了 6 个模块）、手抄的名单被写成"有且仅有"（§6 那一族的尺子没扫到），以及 B 族两个模块的余量其实是实测带（§7 已裁过同形，但这两条没进 §7 的表）。

## 0. 怎么读

- 一行一条断言；同一处循环里的同一条断言、同一句 needle 的多处出现记一行，位置列列出全部行号。
- "合法改动会红在哪"写的是一个具体的、同样正确的产品写法，不是"想象中可能"。
- `留` 的行也列出来，用来校准边界；18 个一条候选也没有的模块在 §7 里逐模块一行。
- 本文件不跑测试。要一条真实读数才能定的，写"需要一次读数"并进 §9。

## 1. 计数

| 族 | 模块 | 行 | 候选行 | 删 | 改 | 抽读后留的模块 |
|---|---:|---:|---:|---:|---:|---:|
| A 构造 / 环境 / 夹具 / 包与链接 | 8 | 2559 | 4 | 4 | 0 | 4 |
| B 物理 / 姿态 / 数值 | 8 | 1763 | 3 | 1 | 2 | 5 |
| C 几何 / 顶点 / 动作 / 导出 | 8 | 2296 | 8 | 2 | 6 | 2 |
| D 窗口 / 界面 / 读数 | 8 | 3312 | 5 | 4 | 1 | 5 |
| E 会话 / 算子 / 账本 / 控制口 / 宿主 | 8 | 3559 | 10 | 3 | 7 | 2 |
| 合计 | 40 | 13489 | 30 | 14 | 16 | 18 |

## 2. A 族（构造 / 环境 / 夹具 / 包与链接）

抽读：`test_02_python_embed`、`test_05_portable_data`、`test_06_portable_package`、`test_08_manifest`、`test_15_packaged_acceptance_extended`、`test_70_atomic_bake_products`、`test_85_link_determinism_flag`、`test_146_the_window_paths_are_whitelisted`。

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | `test_06_portable_package` L84-94 | 散文片段 | `assertIn("build", git check-ignore -v <zip> 的输出)` | 打包产物没被 .gitignore 覆盖、可能被提交 | `.gitignore` 换一条同样正确的规则（`**/dist/`、或 dist 挪到 `out/dist` 并就地加规则），产物仍被忽略：红 | 删 | 同一段用例 L87-89 的 `check-ignore` 退出码已经判"被忽略"、L91-94 的 `git status --porcelain` 已经判"没露出来"；needle 判的是那条规则写在哪一行、长什么样 |
| 2 | `test_08_manifest` L254-256 | 值 + 措辞 | `assertIn("warnings (0)", summary.stdout)` | 清单自检说"没有 warning" | 同一件事换一种同样正确的汇总额（`warnings: 0`、`0 warning(s)`）：红 | 删 | 同一模块 L120 已经判 `summary["warning_count"] == 0`（机读那一格）；这句话是它的散文复述 |
| 3 | `test_70_atomic_bake_products` L609-615 | 判据自身措辞 | `assertTrue(any(DIGEST_NOT_THIS_RUN in line for line in problems))`，`DIGEST_NOT_THIS_RUN = "this digest is not this run's"`（L423） | 盘上的字节与出口自报的摘要不是同一批 | 换一种同样正确的判词（"the bytes on disk do not carry that digest"）：红；判的是器械 | 删 | 与审计 §9.4 同形；L613 已经判"这件事必须红"，注入记进票面注入表 |
| 4 | `test_85_link_determinism_flag` L286-292 | 判据自身措辞 + 计数 | `missing = [line for line in problems if "the link line of" in line]`；`assertEqual(len(table), len(missing))`；`assertIn(entry["exe"], joined)` | 少一条链接边的 `/Brepro` 开关没被点名 | 换一种同样正确的判词（`missing /Brepro: <exe>`）：红 | 删 | 与审计 §9.4 同形；`problems` 非空（L285）与逐 exe 的 `entry["switch"]`（L272）已经判同一件事。本模块同时是 §10 已列的自检档候选 |
| 5 | `test_02_python_embed` L52-53 | 上游域名 | `assertIn("python.org", python_embed.RELEASE_PAGE)` | 那把 sha256 的独立来源没被记下来，下一个人无从复核 | 记下的是同一处起源的另一种同样正确写法（`https://www.python.org/ftp/python/3.14.6/`、发行页、或由版本号拼出来的模板）：仍是 `python.org` | 留 | needle 是上游本身（值），不是措辞；来源若换成镜像 / 结构化格子，那时按"URL 点名 `SHIPPED_VERSION`"重立 |
| 6 | `test_02_python_embed` L110-114 | 值 + 标记 | `rc == 1`；红里点名 `WRONG_SERIES` / `PIN_SERIES` / `SHIPPED_VERSION`；`"[FAIL]"` | 系列校验不说它拿到了什么、期望什么 | 换一种同样正确的实现：这些值仍是这些值；`[FAIL]` 是 `docs/build/python-pin.md` 的格式契约 | 留 | 三处都是消息里的具体值 + 文档化的标记 |
| 7 | `test_06_portable_package` L63-70 | 包布局 | zip 恰好一个顶层目录，且名字来自 `pack_portable.package_name` | 解压出来撒了一地（`docs/build/portable.md:1,14,33`：解压即用一个目录） | 换一种同样正确的打包实现：仍是一个顶层目录、名字仍来自那一份映射 | 留 | 包布局是对外承诺，名字只有一份来源 |
| 8 | `test_06_portable_package` L192-198 + L250-255 | 环境 / 像素 | 净化后的环境里没有 `MMDM_*`、PATH 里没有 qt/Python/.dsh；截图尺寸与 `nonblank=true` | 验收偷用本机环境；图片是纯色 | 换一种同样正确的净化或渲染：这些格子仍是这些值；`nonblank=true` 写在 `docs/build/portable.md:171` | 留 | 前提 + 文档化的格子 |

`test_05_portable_data`、`test_15_packaged_acceptance_extended`、`test_146_the_window_paths_are_whitelisted` 抽读后留，理由见 §7。

## 3. B 族（物理 / 姿态 / 数值）

抽读：`test_14_sdef_real_spherical_deform`、`test_30_deform_after_physics_frame_order`、`test_72_joint_limit_guard`、`test_73_mode2_angular_guard`、`test_76_physics_hang`、`test_77_implicit_ground`、`test_77_world_advance`、`test_79_physics_long_range`。

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | `test_72_joint_limit_guard` L32-38 + L227-283 | 实测带 | `ALLOWANCE_UNITS = 1.0`（注释：静置臂最坏 0.308/0.215、样机盒残差 0.529991 的 1.9 倍）、`POSED_FIXTURE_ALLOWANCE = 6.0`（1.42 倍）；L244 判第一帧、L279 判控制臂 `< 0.6 * allowance` | 关节相对位移越出资产声明的盒子 | 换一种同样正确的积分 / 子步 / 预滚（今天残差 0.53，另一种实现 1.1）：红，而物理仍是对的 | 改 | 余量改成同一跑内的相对关系（"已知更坏那一臂在倍数之外"）或从 Bullet 规范 / 资产盒子取界；§7 已对 `test_05_physics` 的同形给过同样的裁决 |
| 2 | `test_73_mode2_angular_guard` L38-45 + L328-332 | 实测带 | `ANGLE_ALLOWANCE_DEG = 15.0`、`REST_BUDGET_SAMPLES = 130`、`REST_BUDGET_WORST_DEG = 25.0`（注释：实测控制臂 121/4235、最坏 22.838 度） | 起始瞬态里那些 carry mode 2 的关节越出角度盒 | 合法的解算顺序 / 预滚长度变化把控制臂从 121 推到 135：红 | 改 | 与 §7 第 6 条同形：同一跑内两臂相对（有预滚 vs 关预滚）或从规范取 180 度那种硬界，不用实测带 |
| 3 | `test_79_physics_long_range` L120-121 | 器械自检 | `with assertRaises(AssertionError): assertLessEqual(worst_deg, ANGLE_ALLOWANCE_DEG)` | —— | 不会红于产品改动：它判的是 `unittest` 的 `assertLessEqual` 会拒绝假命题 | 删 | L113-117 已经判"那一臂确实越界"；这一句是把同一个比较再算一遍 |
| 4 | `test_73_mode2_angular_guard` L288-294 | 资产事实 | `[preroll_blend_steps, preroll_hold_steps] == [20, 200]`、`preroll_source == "profile"` | 那一跑不是"默认行为"而是命令行覆盖 | 换一种同样正确的实现：这些值仍来自 `profiles/stable.json` | 留 | 期望值来自 profile 资产 |
| 5 | `test_72_joint_limit_guard` L356-364 | 承诺 | 被判的关节集合 == 资产里含 mode 2 的那些；`0 < len < len(joints)` | 判据审错了对象 / 空转 | 换一种同样正确的读法：仍是资产里那批 | 留 | 产品自报 vs 资产声明，两向对账 |
| 6 | `test_77_world_advance` L124 / L139 | 契约数 | 六个 op ⇒ 恰好六行 `[PHYSICS]`；不开 stepper 那一跑 4 行 | 某条 op 的读数丢了 | 行数多了不是合法改动会做的事（模块 docstring 已记这一条试过地板又退回） | 留 | 契约数（每个 op 一条结果） |
| 7 | `test_76_physics_hang` L223-238 | 资产字节 | 两份 PMX 只差 5 字节且 `pairs == [(physics-and-bone, physics)]` | 夹具不是"只翻一个模式位" | 换一份夹具：那是另一条测试 | 留 | 期望来自注入的字节 |

`test_14_sdef_real_spherical_deform`、`test_30_deform_after_physics_frame_order`、`test_77_implicit_ground`、`test_77_world_advance`、`test_76_physics_hang` 抽读后留，理由见 §7。

## 4. C 族（几何 / 顶点 / 动作 / 导出）

抽读：`test_07_export_abc`、`test_09_oracle_vertices`、`test_10_whole_motion_fold`、`test_13_oracle_samples`、`test_23_vmd_key_order`、`test_24_camera_interp_byte_order`、`test_25_interleaved_tracks`、`test_33_write_back`。

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | `test_07_export_abc` L119-120 + L126 | 有且仅有 + 顺序 | `[entry["role"] for entry in manifest["inputs"]] == ["model", "motion"]`；`[... outputs] == ["mesh_abc", "expected_vertices"]` | 清单里没记上读过 / 写出过的那一件 | 产品合法地在 `outputs` 里多记一件（比如把 `--manifest` 自己那件也登记，或把 manifest 与 expected 的次序调换）：红 | 改 | `assertIn(<role>, roles)`：只判"有哪些"。清单 schema 是产品格式，但"恰好这两件、按这个次序"不是承诺 |
| 2 | `test_09_oracle_vertices` L162 | 有且仅有 | `assertEqual(sorted(os.listdir(output_dir)), ["oracle.jsonl", "provenance.json"])` | 默认配置的采集把顶点也写了出来 | 采集器合法地多写一件记账（`status.json`、`collect.log`——真实那一路就有 `status.json`）：红，而"没写顶点"这件事没变 | 改 | 判那两件在（`assertIn`）+ L164 已有的"provenance 里没有 `vertices` 这一格"；"顶点没落盘"由后者判 |
| 3 | `test_13_oracle_samples` L76-84 | 判据自身措辞 | `assertIn(hint, problems[0])`，三种 hint 是 `"does not match"` / `"has no"` / `"record incomplete"`（`oracle_common.check_all_provenances` 自己的话） | 篡改过的 provenance 没被拦 | 换一种同样正确的判词（"the pin and the file disagree"）：红；判的是器械 | 删 | 与审计 §9.4 同形；L83 已经判"必须红"，注入记进票面注入表 |
| 4 | `test_13_oracle_samples` L93 | 散文片段 | `assertIn("3/7/11", provenance["matrix_layout"])` | provenance 没记下平移落在矩阵的哪几格 | 同一件事实换一种同样正确的记法（`{"translation_indices": [3, 7, 11]}`、或 `"column-major 3x4, translation at rows 3/7/11"`）：红 | 改 | 判那个结构化格子（`collected` / `frames` 那一族已经是格子），或与 `oracle_common` 里声明的那一个常量比；不钉一句话 |
| 5 | `test_23_vmd_key_order` L176 | 清单数 | `assertEqual(len(SAMPLES), 12, "the census table of the ticket holds exactly 12")` | 清单少了样本，判据在空转 | 票面 / 夹具合法地多一份或退一份样本：红；而"每一份都有两个文件"没变 | 删 | L172-175 已判"表里每一份的两个文件都在"、L177-178 已判"票 08 拒过的那三份在表里"；"恰好十二"是今天这张手抄表的形状 |
| 6 | `test_25_interleaved_tracks` L167 + L169 | 整行形状 | `assertIn("棒@10 支点@0 棒@0 支点@10", proc.stdout)`（morph 那条同形） | 内部动作模型回不到文件里的交替次序 | 自检换一种同样正确的打印（每键一行 `bone=棒 frame=10`，或 `棒@10, 支点@0, ...`）：红 | 改 | 按 `<name>@<frame>` 逐记号解析（分隔符与排版不判）；L172 的"读→写逐字节相同"也判同一件事，两处留一处即可 |
| 7 | `test_10_whole_motion_fold` L364-368 | 实测 golden | `worst_pos[2] == LEGACY_DRIFT_BONE`、`worst_pos[1] == LEGACY_DRIFT_FRAME`、`assertAlmostEqual(worst_pos[0], LEGACY_DRIFT_UNITS, places=6)`、`assertAlmostEqual(worst_rot[0], LEGACY_DRIFT_DEGREES, places=4)` | 反证臂真的把姿势带偏了 | 合法的解算顺序 / 子步变化让最坏那一格落到另一根骨、另一个帧，或量级变动 1e-6：红，而"没折叠就跑偏"这件事没变 | 改 | L362-363 已经判 `worst_pos[0] > 0.5`、`worst_rot[0] > 90`（同一跑内的相对量级）；骨名 `左つま先` 是资产里的名字（值，留），两个实测常数（`0.564432408` / `94.6731237`，places=6/4）与"最坏落在第 0 帧"那句删掉 |
| 8 | `test_10_whole_motion_fold` L355 | 器械拼法 | `assertIn("pmx_ik_fold=off", proc.stdout)` | 这一臂其实没关掉折叠（前提不成立） | 自检换一种同样正确的设置打印（`[INFO] pmx_ik_fold: off`）：红 | 改 | 按 `k=v` 解析那一行的键与值；同一文件的 `selfcheck(...)` 已经在解析同一批行 |
| 9 | `test_07_export_abc` L109-132 | 格式 / 值 | schema `mmdm.manifest/1`、`tool.name`、Bullet 2.76、fps 30、时间轴端点、逐条 `sha256`/`bytes` 与盘上对 | 清单的格与盘上的字节漂移 | 换一种同样正确的实现：这些格仍是这些值 | 留 | 清单 schema 是产品格式契约，数值来自 spec 与实际字节 |
| 10 | `test_23_vmd_key_order` L196-215 | 资产 | 真 MMD 产物的 sha256、416 字节、"文件里的次序是 0,15,7,26,30 且写回后不变" | 写侧把相机键按帧号排了序 | 换一份外部产物：那是另一条测试 | 留 | 期望来自资产 |

`test_24_camera_interp_byte_order`、`test_33_write_back` 抽读后留，理由见 §7。

## 5. D 族（窗口 / 界面 / 读数）

抽读：`test_113_the_viewport_entries_take_the_preview`、`test_153_the_session_frame_and_its_device`、`test_162_the_material_segments_of_an_instance`、`test_172_the_bone_report_is_built_when_asked`、`test_195_the_keymap_and_the_window_key`、`test_197_the_properties_follow_the_number`、`test_199_the_capability_table_lands`、`test_202_the_selection_is_a_set`。

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | `test_113` L262-263 | 有且仅有 | `assertEqual(sorted(starts), sorted(WORLD_START.values()))` | 两个预览模式报的世界起点其实一样（两臂是一臂） | 合法的第三个预览模式出现：红，而"两个模式各报自己的起点"没变 | 改 | 判每个合法模式在自己那份起点上（`WORLD_START[mode]`）且两两不同；由 `LEGAL` 驱动，不数个数 |
| 2 | `test_113` L271-273 + L278-280 | 判据自身措辞 | `assertIn(REAL_TIME, "\n".join(drifted))`、`assertIn(EXPORT, ...)`（`crossed` 同形） | 喂另一臂的读数时判定函数没红 | 换一种同样正确的判词：红；判的是器械 | 删 | 与审计 §9.4 同形；L271/L278 已经判"必须红" |
| 3 | `test_113` L320-322 + L324-325 | 判据自身措辞 | `assertIn(victim, "\n".join(problems))`、`assertIn("exit_code", "\n".join(fell_back))` | 拒绝没点名、被当成收下时没红 | 换一种同样正确的判词：红 | 删 | 与审计 §9.4 同形 |
| 4 | `test_153` L422-425 + L570-571 | 散文片段 | `assertIn("gpu", answer_text)` + `assertIn("renderer", answer_text)`（命令行那条同形） | 拒绝不说它选不了的那个渲染器叫什么、也不说缺的是什么 | 换一句同样正确的拒绝（"this build carries only cpu; choose --device cpu"）：`renderer` 那半红，而"点名了 gpu"仍在 | 删 | 只留 `"gpu"`（那是请求里那个值）；`"renderer"` 是措辞，同一文件 docstring 也写着"不判措辞（只判那句拒绝点名了谁）" |
| 5 | `test_195` L267-270 | 同义反复 | `assertEqual(empty.get("with_a_menu_shortcut"), empty.get("count"))`；`assertEqual(empty.get("the_two_readers_agree"), empty.get("count"))` | 键位表某一行没有菜单项带着的组合 | 换一种同样正确的实现：两侧都是同一次读数的同一份表（`count` 就是表长） | 删 | L246-266 已经逐行判 `menu_shortcut` / `same_combination`；这两句把产品自己的两个计数器互相对账 |
| 6 | `test_202` L322-326 + L338-340 | 值 | 每一下点击后集合与主选中就是资产里那两根骨的名字 | 选择不是一组 / 主选中不是最后点的那根 | 换一种同样正确的实现：仍是这些名字 | 留 | 期望来自资产名字，差值来自同一次跑 |
| 7 | `test_199` L228-300 | 产品的声明 | 每一格点名的算子 / 触发 / 菜单行都在产品自报的表里，点一次落的就是它 | 能力表与注册表漂移 | 产品加一格或换一种落地：仍按同一张表对账 | 留 | 两侧都是产品自报（模块 docstring：判据里没有第二份手抄名单） |
| 8 | `test_172` L96-131 | 读数 | `bone_report.builds == 0`（另一臂 > 0）、两臂逐骨字节相同、世界帧 0..4、步数 = 5×2 | 报告在没人要的时候也在建 | 换一种同样正确的实现：这几格仍是这些值 | 留 | 产品自报 + 同一次跑两臂之差 |

`test_162`、`test_197`、`test_199`、`test_202`、`test_172` 抽读后留，理由见 §7。

## 6. E 族（会话 / 算子 / 账本 / 控制口 / 宿主）

抽读：`test_92_limits_and_preferences`、`test_98_mcp_can_act`、`test_101_the_queued_request_gets_its_answer`、`test_102_command_phases`、`test_124_session_actions_are_operators`、`test_127_the_answer_says_it_refused`、`test_132_typed_operator_parameters`、`test_134_the_port_declares_what_this_host_serves`。

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | `test_102` L229-236 | 有且仅有 | `assertEqual(extra, [PHASES_OP])`：相位答案比普通答案"只许"多这一格 | 普通答案也带相位块（于是每条答案都成了一条读数） | 产品合法地让相位答案多一格（`phases` + `phases_declared`），或把某一格改名：红，而"普通答案不带相位块"没变 | 改 | 判 `PHASES_OP in extra` + L237-242 已有的"status / widgets 的答案里没有它"；不数"只许多这一格" |
| 2 | `test_102` L244-252 | 手抄名单 + 两向 | `declared_phase_names_problems(...)`（缺 / 多都红）与 `assertEqual(sorted(phase_block), sorted(PHASE_NAMES))`，`PHASE_NAMES` 是手抄的九个名字 | 声明的相位与答案里报的对不上 | 产品合法地加第十个相位（声明与答案同时加）：红两处 | 改 | 单向包含：声明的每一个名字都出现在答案里、答案里每一格都在声明里（`declared` 那侧已经是产品自报）；`PHASE_NAMES` 不再当"恰好九个"的尺 |
| 3 | `test_124` L172-173 | 器械拼法 | `assertTrue(answer.get("refusal", "").startswith(name + ":"))` | 拒绝不说它拒的是哪个动作 | 换一种同样正确的拒绝形状（`"set_frame has no place here"`、或把动作名放进 `refusal_operator` 一格）：红 | 改 | 判答案里有没有那一格 / 值等于 `name`；不钉 `"<name>:"` 这个前缀 |
| 4 | `test_124` L174-175 | 散文片段 | `assertIn("window", answer.get("refusal", ""))` | 拒绝不说缺的是窗口 | 换一句同样正确的拒绝（"this front end has no interactive context"）：红，而 `refused`/`exit_code`/状态未动都在 | 删 | 措辞不判；"需要一个真窗口"由算子表的 `context_requirements`（`test_146` / `test_134` 那一族）判 |
| 5 | `test_127` L411-415 + L430-434 | 判据自身措辞 | `assertIn(REFUSED, joined)`、`assertIn(EXIT_CODE, joined)`，两侧都是 `"refused"` / `"exit_code"` 这两个常量 | 折叠掉那一格之后判定函数没红 | 换一种同样正确的判词：红；判的是器械 | 删 | 与审计 §9.4 同形；L408 / L427 已经判"必须红" |
| 6 | `test_134` L203-205 | 手抄名单（有序） | `assertEqual([row["op"] for row in op_rows(cli, OPERATOR_TABLE)], list(SHARED_OPS))`，`SHARED_OPS` 是手抄的六条 | 命令行那一版不是"算子层那一半" | 产品合法地加一条请求（`execute` 那种）：红；这一条与模块 docstring 写的"产品加一条请求不会让它红"直接矛盾 | 改 | 每条 `SHARED_OPS` 都在那张表里（`assertIn`），反向的"多出来的是什么"由 L212-215 与界面层那张表的两向对账判 |
| 7 | `test_134` L217-222 | 手抄名单 | `assertEqual(tuple((op, block) for ...), INTERFACE_BLOCKS)`，恰好两条、按这次序 | 界面层那半不说每条请求答的是哪一块 | 界面层合法地加一条请求：红 | 改 | 每条 `INTERFACE_BLOCKS` 都以它那一块出现在表里；L224-230 的"两半不相交、并集 = 宿主那张表"接着判 |
| 8 | `test_92_limits_and_preferences` L177-190 | 器械拼法 | `assertIn(field + "=", raw)`，`raw` 是产品 `[PORT]` 那一行 | 三格限额没在客户端读得到的地方报出来 | 同一行换一种同样正确的渲染（`limits.max_request_bytes: 1048576`、或键序变了）：红 | 改 | 把 `[PORT]` 那一行解析成格子再判键在（同一模块 L178 已经在读 `self.port.stdout_line`） |
| 9 | `test_92_limits_and_preferences` L467 + L543 | 判据自身措辞 | `[p for p in self.status_problems(...) if "state=" in p or "complete=" in p or "deferred=" in p]`；`all(PREMISE_NOT_MET in line for line in same_round)` | 快请求与长任务的 status 位不一致；两轮读数落在同一 tick | 换一种同样正确的判词：红；判的是器械 | 删 | 与审计 §9.4 同形；L466 / L541 已经判"必须红" |
| 10 | `test_98_mcp_can_act` L380-390 | 散文片段 | `assertIn("[FAIL] mmdm-mcp: refusing:", stderr)` | 拒绝时 shim 静默（调用者只看到一个空 stdout 与 rc=2） | 换一句同样正确的拒绝（`[FAIL] mmdm-mcp: op needs a script`）：`refusing:` 红 | 改 | 留 `[FAIL]`（`docs/build/*.md` 的标记）与那个动词名；`refusing:` 是措辞 |
| 11 | `test_98_mcp_can_act` L578-585 + L649-660 | 独立两面 | 拒绝那句话 == 命令行同一句（`_ORACLE` 是运行时从命令行抓的） | 两条入口对同一件拒绝给出不一样的句子 | 换一种同样正确的实现：两面仍相同 | 留 | 两处独立测量（shim 的答案 vs 命令行那条入口的输出） |
| 12 | `test_92_limits_and_preferences` L456-462 | 前提地板 | `reported >= RUNNING_FLOOR_MS`（这一跑真的长） | 判"长任务"时其实判的是快请求 | 与 `test_101` 同族：地板方向安全（慢下来才会变长） | 留 | 前提，不是结论；`test-disciplines` §3 的边界见 §8 |

`test_101`、`test_132` 抽读后留，理由见 §7。

## 7. 抽读后留的 18 个模块

- `test_02_python_embed`：pin 的一致性、`[FAIL]` 与三处具体值；`python.org` 是上游本身（§2 第 5 行）。
- `test_05_portable_data`：全是产品自报的 `data mode` / `data root` 两格与盘上目录、`[WARN]` 标记（`docs/build/portable.md` 的格式）。
- `test_15_packaged_acceptance_extended`：端口号三处同值、缺件点名（值）、`before == after` 的"没在包里落一个文件"；反证臂的 needle 是被篡改掉的那个路径本身。
- `test_146_the_window_paths_are_whitelisted`：算子表里每格都是产品自报，`WINDOW_PATHS` 是手写的契约值集合（模块注释已写"多一个值 / 少一个值都红"是刻意的），地板 20。
- `test_14_sdef_real_spherical_deform`：期望值来自 `assets/oracle/sdef-skin/oracle.vertices.jsonl`（MMD 真值），并用它自己的 sha256 钉住；手抄的那 41 格只是把资产搬进判据，改资产会同时红在 L232。
- `test_30_deform_after_physics_frame_order`：一条镜像关系，同一次跑内两臂之差。
- `test_76_physics_hang`：期望来自注入的那 5 个字节与两份夹具的段比对。
- `test_77_implicit_ground`：地面法线 / 偏移是规范（y=0 平面），"掩码排除了地面的恰好是全部刚体"用的是 Bullet 的 `needsBroadphaseCollision` 规则（独立于产品的算法）。
- `test_77_world_advance`：`恰好 N 行` 是契约数（模块 docstring 已记这一条试过地板又退回，因为它判的正是"读数少了一条"）。
- `test_24_camera_interp_byte_order`：期望是手抄的 mmd_tools 打包次序（语义次序 x1,y1,x2,y2），刻意不从 spec 读——读出来就判不出写侧挪了格子；反证打在 spec 上。模块 docstring 已把这条理由写明。
- `test_33_write_back`：盘上字节、`product_sha256` 与盘上对、no-op 不写、`gizmo_probe` 拒绝时点名 `scrub` / `gizmo_dump`（算子名）。
- `test_162_the_material_segments_of_an_instance`：期望来自 PMX 资产，红里点名的是材质名（值）。
- `test_172_the_bone_report_is_built_when_asked`：产品自报 `bone_report.builds` 与两臂逐骨字节相同。
- `test_197_the_properties_follow_the_number`：`skin_count == 1` 是契约（一拍蒙一次皮），其余都是同一次跑内前后差。
- `test_199_the_capability_table_lands`：能力表只有一份，判据读的是那条读数自己的答案。
- `test_202_the_selection_is_a_set`：集合与主选中都是产品自报的格子，名字来自资产。
- `test_101_the_queued_request_gets_its_answer`：地板是产品自己的 120 s 拆卸常数，等待由夹具的 220 s 忙等产生（方向安全，见 §8）。
- `test_132_typed_operator_parameters`：四个前端各报一次结论、`switch` 是声明里的类型名；反证都打在"喂另一臂的读数"上。

## 8. 跨模块的观察（不进上面两张表的事）

1. 判据自己那份报告的措辞这一族（审计 §9.4）抽读后又多出 6 个模块：`test_70_atomic_bake_products` L614、`test_85_link_determinism_flag` L286-292、`test_13_oracle_samples` L80-84、`test_113` L271-280 与 L320-325、`test_127` L411-415 与 L430-434、`test_92_limits_and_preferences` L467 与 L543。§9.4 的表按同一句话收一行即可，注入进各模块票面的注入表。
2. 手抄名单被写成"有且仅有"这一族（§0.3 + spec 裁决 2 的清单数）抽读后又多出 4 处：`test_07_export_abc` L119-126、`test_09_oracle_vertices` L162、`test_102` L229-252、`test_134` L203-222。其中 `test_134` 那两处与它自己的 docstring（"产品加一条请求不会让它红"）矛盾——docstring 描述的是设计意图，代码还停在"恰好这几条"。
3. B 族的实测带还有两条没进 §7 的表：`test_72_joint_limit_guard` 的 `ALLOWANCE_UNITS` / `POSED_FIXTURE_ALLOWANCE` 与 `test_73_mode2_angular_guard` 的 `REST_BUDGET_*`（注释里直接写着"实测 ×1.42 / ×1.9 / 121 与 22.838"）。§7 第 1、2、6 条已对同形给过裁决，这两条按同一裁决补行即可，不需要新裁决。
4. `test_79_physics_long_range` 的 `VIOLATION_BUDGET = 400` / `WORST_BUDGET_DEG = 125.0`（L32-33）已经没有任何断言在用，docstring 第一句还在说"预算：越界样本 <= 400"。这不是 §0.3 候选（没有活着的判据），是死常量 + 过期 docstring，归票 20 那一族的射程。
5. `test_101` 的 `SPIN_SECONDS = 220.0` 与 `WAITING_FLOOR_MS = 120000` 靠墙钟造前提（`test-disciplines` §3 的边界）。方向是安全的：忙等到点只会更长，负载不会把它推到地板下；但它给快档加了一条 220 秒的用例，值不值得留在快档是移档那张票的事（§10 已把这一族列为"产品内部快 / 全分工不动"，所以这里只记一笔）。
6. 抽读没有推翻 §8 的族理由：A 族的期望来自产物 / pin，B 族来自资产 / 规范，C 族来自 PMX / VMD / ABC，D 族是同一次跑两臂之差，E 族是契约数或退出码。§8 的"留"里被推翻的是三类形状（判据自身措辞、手抄名单、实测带），不是整族。

## 9. 判不了 / 需要一次读数

- `test_72` L32-38 与 `test_73` L38-45 的余量改成什么值，需要一次行级判读 + 资产 / 规范（Bullet 的关节限位语义、`profiles/stable.json` 的预滚含义）；本文件只给"改成同一跑内的相对关系或从规范取界"，没给"改成哪个数"。
- `test_10` L364-368 删掉两个实测常数之后"最坏"那一格还要不要点名到骨 —— 要的话得从夹具的腿链（`LEG_MODEL` 的 IK 链）取，不跑测试判不了是链上哪一根。
- `test_13` L93 的 `matrix_layout` 要改成哪一个格子，取决于 `oracle_common` 里那份声明今天报的是什么形状；需要一次 `--api-json` 之外的读数（本票不跑）。
- 抽读只覆盖 40 / 207；其余 167 个模块的"留"仍是形状 + 族理由，没有逐条读过。下一批按本文件的尺子继续抽。

## 10. 要你签的边界

1. 只在 22 个模块里发现候选，其中 18 个模块抽读后留；§8 的"留"不需要整体重判，按本文件的 30 行开票即可。
2. `删` 的 14 行：7 行是判据自己那份报告的措辞（§9.4 同族，全在反证臂上）、3 行是产品 / 工具输出的散文片段、1 行是 `git check-ignore` 输出的片段、1 行是"恰好十二份样本"这种清单数、1 行是器械自检、1 行是同义反复（产品自己的两个计数器互相对账）。"有且仅有"那 4 行都在 `改` 里（改完仍判那些格在）。删掉不丢覆盖的证明写在各行的"改写目标 / 理由"里。
3. `改` 的 16 行都仍能被产品级反证打红（每行都写了改完判什么）；改完当前树应当绿，但本票不跑测试，验收留给出票。
4. 实测带那两条（`test_72`、`test_73`）按 §7 已有的裁决处理，不开新裁决；死常量与过期 docstring（`test_79`）交给票 20。
