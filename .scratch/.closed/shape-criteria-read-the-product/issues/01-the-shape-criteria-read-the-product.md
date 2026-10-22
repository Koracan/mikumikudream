# 01: 判形状的判据改成读产品，而不是读源码与手抄副本

**What to build:** 把仓库里判「源码/仓库形状」的判据按 `docs/agents/test-disciplines.md` §7 收敛：能判外部行为的改成判行为；只能读源码的，改成读产品自己的机读出口，或收窄成「形状本身就是承诺」的那三种。

**起因（实测，不是推测）** 九个子代理在渲染系统那一批里的当场回报：形状类判据咬到人的次数远多于它拦住的真实缺陷；而且逼改的十几处里只有三处动到产品代码，其余全是改判据自己的期望值、手抄名字表、计数与注释措辞。它没拦住的真事（`FrameImageRequest` 的成员被合并成两份、`test_154` 的 `ways` 期望与并集表对不上）分别由编译器和产品读数抓到。

**要改的（逐条给出「原来拦什么 / 现在由谁拦」）：**

- [ ] `tests/test_141_the_sources_say_it.py` 的源码锚点：`AppSession` 构造器初值表的格数、`shell.cpp` 里 `hit_test` / `const QString& name` 这类字面锚点。实测被 `clang-format` 打红过（`&` 与 ` &`），行为没变。改成编译期能保证的东西（类型、`static_assert`）或删掉。
- [ ] `tests/test_142_operators_install.py` 的 `DECLARATION_COUNT` / `OPERATOR_COUNT`、`tests/test_27_invalid_params_exit_code.py` 的 `OPERATOR_NAMES`、`tests/test_147_the_capability_list_names_operators.py` 的能力清单、`tests/test_122_operator_answer_carries_data.py` 的 `OPERATOR_DECLARERS`、`tests/test_132_typed_operator_parameters.py` 的 `SWITCH_PROBE_FILLERS`：改成读 `--api-json` 的算子表 / 参数表（两份出口的并集怎么取，`tests/api_json_support.py` 已有），与源码侧解析出的声明对账；不要再手抄第三份。
- [ ] `tests/test_151_the_render_core_is_the_only_way_to_draw.py` 里对 `R"HLSL(` / `newGraphicsPipeline` / uniform 绑定出现几处的计数：唯一那份画法由链接期决定，「窗口与 gpu 两条路落在同一块地方」由像素两臂判；计数部分收窄成 §7 第 1 条那种（只留真正看不出来的那一格），其余删。
- [ ] `tests/test_116*` / `tests/test_118*` 里「恰好有一个叫 `name` 的闭集参数，所以它是预览开关」这种按形状认身份：改成认声明里的身份（算子名 + 参数名都在出口里）。
- [ ] 保留下来的每条形状判据，在文件里写清它拦的是哪一件真实会出错的事（一句话即可）；答不出的删掉。

**保留不动（§7 第 1、2、3 条）：** `tools/check_sha256_implementations.py` 的唯一实现 + 两向 count 登记；`tests/test_80_asset_policy.py` 的两向表；`tests/test_148` 那类公共面撞名；`tests/window_ledger.py` 与 `SOURCE_DIR_OWNERS` 这类「漏登记就拒跑」的登记表；`tests/test_71` 的注释禁票号（它是「注释不许长成第二份会漂的索引」这条承诺）。

**Blocked by:** None

**Status:** ready-for-agent

## 验收

- [ ] 每条被改的判据**仍然会红**：把那一件事真的弄坏（或喂一份坏读数），它必须红并点名；报告贴三次原始输出（先红 → 改好 → 转绿）。不许把判据改宽成永远绿。
- [ ] 被删掉的每一个锚点 / 计数，报告里逐条写「它原来拦什么，现在由谁拦」。
- [ ] `mise run test -j 6`（快档整跑）与 `mise run test --tier self-test -j 6` 都绿。
- [ ] 判据侧的新帮手不许复制第二份解码器 / 第二份机读出口解析：复用 `tests/api_json_support.py` 与已有的像素读数口径。
