# 19: `mise run test` 自己的编排 —— 别替我建那份便携版，我可以用任何方式自己建

**类：** C（只动入口的编排与它自己的判据；产品语义、产物字节、连构建逻辑都不变）
**档位：** 必须做（它让"提交前的默认动作"少付一份白付的构建）
**来源：** 用户 2026-10-04 提出（四条），技术负责人逐条复过并改掉一处。**用户同日先说过"现在不要开工"，同日稍后撤回：现在派工做它。**

**What to build:** 把 `mise run test` 变成一个"**我知道你要什么构建，别的我不多建**"的入口：

1. 去掉 `#MISE depends=["portable-build"]`。
2. 取消构建参数的支持，只支持 runner 参数（**任务自己多一个** `--no-build`）。
3. 按档决定建什么：**无参数 / `--tier fast` → `mise run build`；`--tier full` → `mise run build` 之后**
   `mise run portable-build`。
4. 加 `--no-build`：用户可以用任何方式自己建，`test` 忠实地在用户的那份上测试。
   **`--mmdm <exe>` 隐含 `--no-build`**（用户 2026-10-04 裁定）：指定了自己那份 exe，就不替你建默认那份 ——
   "我建好了/我自己那份"与"替你构建"是矛盾的，不许同时成立。

## 现场（技术负责人实测；每条都能查）

- `mise-tasks/test.py` 第 2 行 `#MISE description` 写着"先建便携版…"，第 3 行是 `#MISE depends=["portable-build"]`。
  ⇒ 今天 `mise run test` **dev + 便携两份构建都做**，而快档里**一条消费包的判据都没有**
  （包那一族全在全量档：`test_03` / `test_04` / `test_06` / `test_69` / `test_84b` / `test_93`），
  那份便携构建是纯白付。第 2 行那句话现在本身就是假的。
- `mise run portable-build` 不是文件任务，是 `mise.toml` 第 47-50 行的**内联**任务：
  `env = { MMDM_BUILD_DIR = "{{ env.MMDM_PACK_EXE_DIR }}", MMDM_PORTABLE_BUILD = "ON" }` + `run = "mise run build"`。
  ⇒ 想"自己建便携版"的人要建的是 `build/portable-build/` 那一份。
- **★ 第 3 条要改一处，否则是个真坑：`--tier full` 也需要 `mise run build`，两份都要。**
  全量档里 **110+ 个模块跑的是 `build/mmdm.exe`**（runner 拿到的 `--mmdm` 就是它），便携那份只喂打包前置阶段。
  照"full 时只建便携版"实现的话，`mise run test --tier full` 要么被陈旧二进制守卫拒、要么在别人刚建的 exe 上跑
  —— 守卫会兜住（响亮的红，不是静默），但"一条命令跑全量档"就没了。
- 第 2 条要拆掉的那套分流：`split_arguments` 现在有五个落点 `runner / build / help / mixed / missing_value`，
  `build` 与 `mixed` 两路都落到 rc=6。它存在的原因是旧 `.bat` 在 `=` 处分词、`-DNAME=VALUE` 到不了 cmake；
  `.bat` 已经不在了，`mise run build -- -DNAME=VALUE` 就是那条路。
- 陈旧二进制守卫那条消息（`tests/run_all.py` 第 1129-1130 行）：
  `"[FAIL] 请跑 mise run test（它先 mise run build 再跑本脚本；构建失败时一行 Ran N tests 都不会有）。"`
  技术负责人一开始说过"有 `--no-build` 之后这句不再总真"——**复过之后修正**：它给的是**默认调用**的建议，
  默认仍然成立；`tests/test_run_all_stale_guard.py` 第 148 行只断言消息里有 `mise run test`，不会因此变红。
  所以这条**不必须改**；本票只要求：如果改了措辞，要写清它指的是默认调用。

**Blocked by:** None

**Status:** accepted（2026-10-04 合入 master）

## 判据

- [ ] **快档不建便携版（正控 + 反证）**：改一个 `src/` 文件 → `mise run test`（无参数）→
      `build/portable-build/mmdm.exe` 的 mtime **不变**；反证：把 `depends` 加回去 ⇒ 这条判据**红**。
      光"我们删了 depends"是自述，不是读数。
- [ ] **全量档一条命令跑通**：`mise run test --tier full` 先 dev 再便携，两份都新。
      形状用假仓库（`make_fake_repo`）钉：两条构建命令的**先后**，以及各自的 configure 参数
      （`-DMMDM_PORTABLE_BUILD="OFF"` 那份进 `build/`、`="ON"` 那份进 `build/portable-build/`）。
- [ ] **`--no-build`**：正控——一次 configure 都没跑（`configure-args.txt` 不在 / marker 不在），
      但 runner 照样跑并给出结论；反证——把 `--no-build` 丢掉不生效（仍然建）⇒ 判据红。
- [ ] **`--no-build` 不吃掉守卫**：`--no-build` + 陈旧二进制 ⇒ **仍然 rc=2** 并点名 `src` 里最新的那个文件。
      这条要**真的跑一次 runner**，不是读代码（`--no-build` 不许长成"悄悄测了个旧二进制"的后门）。
- [ ] **`--mmdm` 隐含 `--no-build`（用户 2026-10-04 裁定）**：`mise run test --mmdm <别处的 exe>` ⇒
      一次 configure 都没跑（正控），并且**自己报了一行**说"这次不构建"（隐含规则不许是静默的魔法）；
      反证：把这条隐式规则去掉 ⇒ 判据红（它开始建了）。
      边界：`--mmdm` 指到别的构建目录（例如 `build/portable-build/mmdm.exe`）时，runner 的陈旧守卫与
      "异配置"判定照旧按它自己的规则走 —— 本票只决定"不替你建"这件事。
- [ ] **构建参数点名拒绝**：`mise run test -DNAME=VALUE` 与 `mise run test -- -DNAME=VALUE` 都要
      **点名**拒绝并给出 `mise run build -- -DNAME=VALUE`；不许变成"扔给 runner 然后 argparse 报一个看不懂的错"。
      （旧习惯一定会照样粘过来，这句话值两行代码。）
- [ ] **`--tier` 取值要自己校验**：不是 `fast`/`full` ⇒ 点名拒绝，**且一次构建都没跑**
      —— 因为"先构建"发生在把参数交给 runner 之前，这个次序是这条判据的要点。
- [x] `--help` 不构建、不跑测试（技术负责人复核：rc=0，一次 configure 都没有）。**复核后改判**：
      `mise run test --help` 被 **mise 自己**截住，打的是 mise 的任务信息（`Task:` / `Description:` /
      `Source:` 三行），不是本入口的用法；本入口那份用法（两组参数分开写）走 `mise run test -- --help`
      或 `mise run test /?`（实测两条都能到，后者是脚本自己的 `HELP_FLAGS` 里那一条）。
      **不改成"必须让 `--help` 打出我们的用法"**：那要走 mise 的 `#USAGE` KDL，而它会让 mise **先自己
      校验 argv**、把本入口那套点名拒绝（rc=6 的判词）整个换掉 —— 代价是换掉本票一批判据，收益只是少打
      两个字符。要做的话得连判词一起重新设计，登记为后续。
- [ ] **既有判据跟着改，不留第二套**（用户裁定：不为过时判据留技术债）：
      `tests/test_tools_mise_test.py` 第 264-273 行（构建参数到构建）、第 275-282 行（mixed = 6）、
      第 310-325 行（`TestTaskCompositionTest`：整跑先建便携版）三处要**改成钉新事实**。
      模块 docstring（第 6 行）与 `TestEntryPointArgumentSplitTest` 的类名/注释也要跟着改。
- [ ] 文档四处跟着改：`mise.toml` 第 6 行那段注释、`docs/build/qt-gui.md` 第 32-33 行、
      `AGENTS.md` 第 11 行、`docs/agents/test-disciplines.md` 第 58 行；
      `AGENTS.md` 那三条命令要仍然逐条对得上（"测试、构建与打包"那一节）。
- [ ] 全绿：快档 0 失败 0 出错 0 跳过；全量档 0/0/0；结果文件路径进回报。
- [ ] 回报里要有：改动前后 `mise run test`（无参数）**建了哪几份、各多久**的读数，
      以及一次 `mise run test --tier full` 的完整时间。

## 边界

**归本票：** `mise-tasks/test.py`；`mise.toml` 里与 `test` 有关的注释/声明（**不动 `[env]` 的默认值**）；
`tests/test_tools_mise_test.py`；上面列的那四处文档。

**不碰：** `tests/run_all.py` 的**结果文件格式**（票 18 的范围）；runner 的档位名单
（`FULL_TIER_ONLY` / `PACKAGE_STAGE_CONSUMERS`）；`mise-tasks/build.py` 与便携构建的**构建逻辑**本身
（本票只决定"谁在什么时候调它"）。

**考虑过、本票不做（理由写下来，免得下一个人重新吵一遍）：把"建便携版"挪进 runner 的前置阶段。**
那样 runner 在"这次**真的**会消费包"时才建，比按 `--tier` 推断更精确（`--tier full --pattern "test_87_*.py"`
不用白付那两分钟），而且 runner 自己就自给自足了（直接从 runner 起跑的人也不会撞那条 rc=2）。
代价：runner 从此要调 `mise`（构建依赖 `mise.toml` 的 `[env]` 默认值，直接调 `mise-tasks/*.py` 会丢掉
`MMDM_QT_ROOT` / `MMDM_VCVARS` 那批值 ⇒ 必须走 `mise run portable-build`），而今天的 runner 只用
`sys.executable`、不依赖 mise。本票选小方案，白付的也就是全量档里那两分钟；
等"全量档只跑一个 pattern"成为习惯时再谈。

## Comments

**2026-10-04（用户，原话）：** "虽然你说现在 fast 不需要便携构建了，但是 mise-tasks\test.py 里的
`#MISE depends=["portable-build"]` 没有去掉，mise run test 还是会做便携构建。而且这个文件里面本身还一套
build(args) 的支持，还支持解析外部传的构建参数，有点冗余。" 并给出四条（见 What to build），
最后一句是"这样一套下来应该再也不需要回归 python run_all.py"。

**2026-10-04（技术负责人）：** 四条我都赞成；第 3 条改一处——`--tier full` 两份构建都要（见现场那条 ★）。
第 4 条要写清与已有的 `--allow-stale-binary` 的分工：
`--no-build` = 不构建、其余全不变（**守卫照旧生效**）；`--allow-stale-binary` = 连守卫也放行；
两者正交，`--no-build --allow-stale-binary` = "就测盘上这一个 exe"。
另：`--mmdm <别的 exe>` 与"替你构建默认那份"是矛盾的 —— **2026-10-04 由用户裁定：`--mmdm` 隐含
`--no-build`**（指定了自己那份 exe 就不替你建默认那份），而且这条隐含关系要**自己报一行**
（"给了自己那份 exe ⇒ 这次不构建"），不许是静默的魔法。

**2026-10-04（技术负责人，验收）：** 票 19 已合入 master（分支 `t19-mise-test-orchestration`，commit `fc11515`，
合并 `4132cf3`）。验收不是读回报，是**自己重跑**：

- 工作树里重跑判据：`python tests/test_tools_mise_test.py -v` ⇒ `Ran 28 tests in 109.182s` / `OK`。
- 退出码与"零构建"逐条自己量过（**不带管道**量 rc，不然 `tail` 会把 rc 吃掉）：

  | 命令 | rc | `[INFO] configure` 行数 |
  |---|---|---|
  | `--help` | 0 | 0 |
  | `-DMMDM_PORTABLE_BUILD=ON` | 6 | 0 |
  | `-- -DMMDM_PORTABLE_BUILD=ON` | 6 | 0 |
  | `--tier quick` | 6 | 0 |
  | `--nosuchflag` | 6 | 0 |
  | `--tier`（缺值） | 6 | 0 |
  | `--no-build --pattern …` | 0 | 0 |
  | `--mmdm build/mmdm.exe --pattern …` | 0 | 0 |

- 判据 1（快档不建便携版）的正控我自己做了一遍：`touch src/cli/main.cpp` → `mise run test --pattern …` ⇒
  `build/mmdm.exe` 的 mtime `1791117753 -> 1791120123`（重建了），`build/portable-build/mmdm.exe` 的 mtime
  `1791118352` **一个纳秒都没动** ⇒ 快档确实没建便携那份。
- 编排表、`--mmdm` 隐含 `--no-build`、`--tier` 在构建**之前**校验，这三条我读了实现（`build_plan()` 是唯一的
  编排声明，`main()` 里 `refuse_tier` 在 `build_plan` 之前）—— 与判据对得上。

**改判一处**（见上面 `--help` 那条）：`mise run test --help` 是 mise 自己截住的（实测它打
`Task:/Description:/Source:` 三行，不是"This task does not accept any arguments."；回报里那句话与实测不符，
按实测记），本入口的用法要 `-- --help` 或 `/?` 才到。不为此上 `#USAGE`：那会换掉本入口整套点名拒绝的判词。

**实现代理登记的三条不在射程内的缺陷，我确认登记、不修**（都写进它的回报，这里只记要点）：
① `--help` 被 mise 截住（本条的改判就是它的处置）；
② `mise-tasks/build.py` 的 `[INFO]` 行在 stdout 是管道时块缓冲（它在本票的 `test.py` 里加了 `flush=True`，`build.py` 没动）；
③ 入口对"runner 拒绝"记 rc=3（入口的 2 是"构建失败"，两件事不共用一个码）。

