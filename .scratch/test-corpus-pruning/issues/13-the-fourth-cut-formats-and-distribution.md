1	# 13: 第四刀·格式与分发
2	
3	**What to build:** 导出与烘焙产物、原子产物、便携包与它的打包验收这一域。包里的事实（清单、sha256、白名单两向对账）留下；"这份文本怎么写"已经归 04，与 04 重复的在这里删掉，不要在两处判同一句话。
4	
5	**Blocked by:** 03, 04, 05, 06.
6	
7	**Status:** ready-for-agent
8	
9	- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
10	- [ ] 同一件坏事只留一条；与 04 重合的文本判据在此不再出现（同一句话只判一处）
11	- [ ] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
12	- [ ] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
13	- [ ] 削过的模块各留一行 docstring；整份删的不留
14	- [ ] 快档（或这一域的窄跑）绿，贴一次读数路径
(End of file - total 14 lines)

## Comments

落账：分支 `pr/prune-d4`（基于 main `c5bf468e`），本票一个提交。快档全量 `mise run test --tier fast --no-build -j 3` 绿：
`build/test-results/20261023T143500Z-fast-j3.txt`（head `c5bf468e`，dirty=yes（本票未提交的树），verdict `green`，
`counts: cases=2969 passed=2969 failed=0 errored=0 skipped=0 unknown=0`）。全量档窄跑（本票那 6 个全量档专属模块
加上随票 15 一起动的三个）`--tier full --no-build -j 3` 绿：`build/test-results/20261023T142352Z-pattern-j3.txt`
（`counts: cases=133 passed=133`）。

### 一、每个模块拦哪几件真实会出错的事（今天的用例数 → 留下的条数）

| 模块 | 事实（每一条都是「哪个坏法会让它红」） | 今天 | 留下 |
|---|---|---|---|
| `test_06_bake` | ①bake 写出一份 VMD 与一份可核的清单（digest/字节数对得上盘）②密集物理键 + 稀疏 FK 键的键数形状 ③曲线是真 Bezier 不是默认块 ④第 0 帧 IK-off 键替换源 IK 轨 ⑤付与子拿到逆变换后的 local ⑥烘焙产物回放回同一批世界矩阵 ⑦physics profile 改变产物 ⑧内置默认 == 命名 stable 那份（数值等价，且清单记来源）⑨真资产回放对得上 ⑩交接的 profile 摘要被记账、摘要不符即拒 | 14 | 11 |
| `test_07_abc` | ①abc_selftest 写出 Ogawa 归档 + expected.json ②expected.json 与 ABC 参数一致（帧、面、闭合网格、绕向）③坐标规则 (x,y,-z) ④写不进去要红且不留半成品 ⑤缺参数拒 ⑥真模型静止姿势导出 | 7 | 6 |
| `test_07_export_abc` | ①ABC + 清单写出且记账对得上 ②面索引原样传过（绕向）③物理改变导出顶点 ④dump_bones 与导出对得上 ⑤静止姿势在夹具上精确（BDEF 权重和为 1）⑥帧范围参数驱动时间线 ⑦参数拒绝（end<start、缺必填、未知 profile 不许静默回落）⑧真模型静止/多帧导出 | 12 | 11 |
| `test_08_manifest` | ①写出的清单有 plan 6.1 那几格、digest 与字节数对得上、正斜杠、无时刻 ②读清单的 JSON 出口是一份文档且 ok/warning_count 对 ③sha256 与 stdlib 在块边界上一致 ④干净清单 verify 绿 ⑤字节被改 verify 红且点名文件 + 两个摘要 ⑥不是这个 schema 的清单被拒并点名两个版本 ⑦缺字段的清单被拒并点名字段 ⑧失败时 JSON 出口仍是一份文档（entries_failed / problems[0].entry）⑨report 模式参数校验 ⑩确定性：整条管线两遍逐字节相同（含四个 checker 反证）⑪stamp 只差那一格 ⑫写模式参数校验 ⑬清单旁的副本优先于 cwd（带诱饵）⑭cwd 回落 | 29 | 20 |
| `test_08_e2e` | ①compose 出的清单带全部节 ②输入输出覆盖整条管线（role 不多不少）③physics 节点名那次跑用的 profile ④算子表列两个上游算子 ⑤每条路径相对清单位置 ⑥从别的 cwd verify 绿 ⑦上游不可复算就拒（stale sha / 缺文件）⑧驱动脚本报一场绿的端到端跑 | 14 | 9 |
| `test_63_export_baked_vmd` | ①GUI 动作导出的字节 == CLI 的字节（源文件不动、只有产物落地、无 .part 断言都在同一条里）②结果点名 run_operator(bake) 与参数 ③交给算子的运动 == 会话运动逐字节 ④状态栏报产物路径与字节数 ⑤菜单项走同一条命令（注入答案）⑥项目文件那条路解析出模型并仍走算子入口 ⑦拒绝面（没有会话、写不进去、对话框队列拒绝）不许留半成品 ⑧读回只有一份实现、一次读、缺文件具名 ⑨帮助渲染的即是入口声明的参数集、未声明参数拒 ⑩真资产探针（模型名、骨数、长度） | 33 | 18 |
| `test_68_export_progress` | ①进度是真实的帧序列、控件真的跟着走 ②带进度的产物 == CLI 产物 ③事件循环真的转了（夹具 + 长真资产）④取消决定写在界面与结果里、进度停在落点 ⑤已存在的目标文件不动、无半成品 ⑥一次取消只花一条命令、不留半个 undo 点 ⑦取消后再导出得到从未取消的字节 ⑧回调抛异常不冻住窗口且被具名 ⑨进度不是命令（出口只写一条账）⑩两条「判据能红」的读法（取消/尾段）⑪五种 doctored 读数收成两种 | 33 | 20 |
| `test_70_atomic_bake_products` | ①观察三段判决与 tally（unreadable 不算半成品）②产物长时间读不回来要红（两种阈值）③读回只有一次 ④出口自报每条进度与那一次 rename（有缝/无缝两臂）⑤账本：健康为空、摘要不是这一跑的、一次也没看过 ⑥参考 bake 绿且清单带盘上摘要 ⑦别人按住产物时不读回 ⑧算子失败不带问题文本即具名缺陷 ⑨两个进程同一相对目标不共用 scratch ⑩轮询从没看见完整但非最终状态 | 23 | 17 |
| `test_06_portable_package` | ①整棵树一遍判定绿 ②zip 只有一个顶层目录且名字对 ③三处版本号相同 ④两个入口在根、EXE_MAP 一份映射 ⑤CLI 不链 Qt ⑥产物被 gitignore ⑦清单里没有时刻、记 commit、zip mtime 固定 ⑧生成期字段在包外且记 zip 摘要 ⑨打包器拒绝坏树、不留 zip ⑩许可全声明 + PSF 原文同一份 ⑪抽掉一个组件要红 ⑫字节可复现（两遍同字节 / mtime 不影响 / 一个字节翻转改摘要与判定）⑬解出来的树与清单逐文件对账 ⑭净化环境真的是净化的 ⑮无窗宿主真的能跑 ⑯只拿外部输入跑一次真 bake ⑰这一跑没读仓库 ⑱GUI 真的渲染出图 ⑲四个反证（缺 dll / 烘焙绝对路径回来 / python dll 改名 / 运行时系列）⑳堵住数据根让宿主那条红 ㉑一条脚本臂不可能绿的读数 | 37 | 27 |
| `test_15_packaged_acceptance_extended` | ①净化环境没有 Qt/Python 且那问题不空（放 Qt 上 PATH 会翻）②port 那一族在副本上跑、包不动 ③新入口名下窗口路径绿且点名入口与旧拼法 ④那条准则仍判状态与上传摘要 ⑤旧拼法被包内二进制拒（rc=2）⑥包内目录与仓库逐字节相同 ⑦每种语言渲染目录文本不是 key ⑧干净屋里控制端口默认开、答一个请求、协议号 ⑨偏好关掉就不监听且可见 ⑩三处报同一个端口 ⑪反证：删目录/清空目录/换 GUI 为 CLI/偏好说 off ⑫shim：净化环境、到达那个窗口并点名 pid、驱动会话状态、截图字节按摘要、上传批摘要、索引不靠窗口、错数据根具名 ⑬前门不是可选的（缺 mcp 目录红、shim 依赖 PATH 解释器红） | 30 | 24 |
| `test_93_control_port_notices_in_the_package` | ①每种语言 README 带着不多不少的通知 ②包里那些通知就是包里目录自己声明的那几条（两向）③抽掉一条要红并点名 | 3 | 3 |
| `test_182_the_internal_operator_list_ships` | ①内部文档那一半 == 出口那一半（两向）②可见/内部算子各不进对方文档（两向）③两份文档的逐算子节是同一段渲染 ④新增内部算子自己多一节而散文一个字节不动 ⑤缺读数格即拒、不渲染 ⑥默认程序就是 build 下那个窗口程序 ⑦那条命令渲染出的就是包内准则比的那份字节 ⑧替身程序带自己的节 ⑨程序不在/跑不起来具名拒且不打印 ⑩包内副本就是渲染出来的那份字节（改一个字节即红） | 18 | 14 |

本票合计 253 → 180（−73）。整份删的模块：无。

### 二、同一件坏事只留一条（本票收拢的组）

- 确定性：`check_determinism` 那一趟真实管线（`test_08_manifest.DeterminismCheckerTest`，正控 + 三条反证）留下；
  删掉 `test_06_bake` / `test_07_abc` / `test_07_export_abc` / `test_08_e2e` / `test_08_manifest` 里各自的第二次判决
  （写两遍逐字节相同、带 stamp 跑两遍、两个 compose、两次烘焙同一清单）。
- 逐字节相同的入口：`test_63` 原来四个入口（CLI / GUI 动作 / 项目文件 / 真资产）各判一遍，留 GUI 对 CLI 那一条
  （它已经断言源文件不动、只有产物落地、无 .part）；「两个 GUI 入口互相比」是推论。
- 拒绝面：`test_63` 八条收成三条（没有会话、写不进去、对话框队列拒绝），其余五条是同一件事的第二个前提；
  `test_06_bake` 的五条参数错误（钉五句话）与 `test_07_export_abc` 的拒绝重复，整条删。
- 清单校验：`test_08_manifest` 的四条 schema 拒绝收成两条（版本不符、缺字段）；三条「manifest 与盘不符」收成两条
  （字节改了、文件不在），「大小不符」与「python 写的清单缺文件」是它们的第二次判决。
- 包内副本：`test_182` 的四条包内副本反证（改字节 / 翻读数格 / 混可见小节 / 整份不在）收成「改一个字节」一条
  （包内副本就是渲染出来的字节，字节判据覆盖另三种）。
- 随包文本：`test_06_portable_package` 的 README 五个 needle（票 04 点名）与它的 proof_7、Qt 源码要约的四个词
  一并删——「这份文本怎么写」归 04；包里那份文件在不在由许可清单与 manifest 记账判。
- 窗口路径：`test_06_portable_package` 那三条与 `test_15` 的同一条准则重复，留 `test_15`（带自己的正控与反证）。
- 自检输出：`test_06_portable_package` 的 `--version/--python-info/--data-dir` 三截，后两截分别由
  `test_01_python_home` 与 `test_05_portable_data` 判，整条删。
- `test_08_manifest` 的 `test_summary_text_reports_the_key_numbers`（逐句钉住文本输出）删，JSON 出口那一格留下。

### 三、注入表（事实 → 坏法 → 红的原始输出 → 覆盖的用例）

外部注入（坏法只落在副本上，跑完从副本还原）：

| # | 事实 | 注入 | 红的原始输出要点 | 覆盖 |
|---|---|---|---|---|
| R1 | 包里的事实：清单逐文件对账 / 必需文件在 | 把 `build/test-tmp/portable/stage` 复制到 `.dsh/inj/stage`，删掉 `platforms/qwindows.dll`，用 `MMDM_TEST_PACKAGE_STAGE` 喂给同一个模块 | 判什么：check_tree 的必需文件；期望 rc=0，实际 rc=2；`[FAIL] the manifest lists platforms/qwindows.dll and the package does not have it` | `test_06_portable_package.TheManifestAndLayoutTest.test_the_whole_judgement_is_green`（同一族还有 `test_the_extracted_tree_matches_the_manifest_file_by_file` 与 `test_03_qt_whitelist` 的白名单必需项） |
| R2 | 解出来的树与清单逐文件对账 | 同一份副本里把 `Qt6Core.dll` 第 2048 个字节翻转 | 判什么：盘上 sha256 vs 清单记账；期望 `22c113a5…`，实际 `3b4a5cee…`，路径 `Qt6Core.dll` | `test_06_portable_package.TheZipIsByteReproducibleTest.test_the_extracted_tree_matches_the_manifest_file_by_file` |
| R3 | 包内目录就是仓库那一份字节 | 同一份副本删掉 `i18n/catalog.tsv` | 判什么：包内有那份目录文件；实际 `AssertionError: the package has no i18n/catalog.tsv` | `test_15_packaged_acceptance_extended.ThePackagedCatalogDrivesTheWindowTest.test_the_catalog_is_in_the_package_byte_for_byte` |
| R4 | 包里那些通知就是目录声明的那几条 | 同一份副本从 `README.txt` 抽掉 `no-authentication` 那一行 | 判什么：两向对账；期望 `[]`，实际 `['the notices in the en README: declared over there but missing here: [\'no-authentication\']']` | `test_93_control_port_notices_in_the_package` 的两条正控 |

模块自带的注入（坏法由用例自己写在副本上；留下这一条 = 它的红路径仍在，绿的那一趟就是它真的看见过那次红）：

| 事实 | 用例内的注入 | 它断言的红 |
|---|---|---|
| 06_bake ①⑤⑩ | `HandedOverProfileDigestTest` 用一份改了 gravity 的 profile 副本 + 错摘要 | rc≠0，文本点名 profile 路径与两个摘要，产物目录为空 |
| 06_bake ⑥⑨ | `--ground-truth` 与 dump_bones 回放比世界矩阵（真资产 0..120 帧） | 最坏偏差 > 容差即红，红里点名帧与骨 |
| 07_abc ④⑤ | 写不进去的目录、缺 `--expected-file` | rc≠0 / `[FAIL]` / 不留归档 / 文本点名参数 |
| 07_export_abc ⑦ | end<start、缺参数、未知 profile 路径 | rc≠0（缺参数是 rc=2）且点名参数/路径、不留 ABC |
| 08_manifest ②⑤⑥⑦⑧⑨⑫⑬⑭ | 改产物一个字节、删字段、改 schema、写非 JSON、带诱饵的 cwd、写模式 end<start | 每一条都断言 rc≠0 / entries_failed=1 / problems[0].entry，并点名文件与两个摘要 |
| 08_manifest ⑩⑪ | 把 stamp 豁免关掉、用一条真不确定的命令、只在一次跑里出现的文件 | checker rc≠0 并点名 manifest.json / stamp.txt / run1 only |
| 08_e2e ⑦ | 上游清单里写一个不存在的 sha、删掉一个上游文件 | compose rc=1 且不留半份清单 |
| 63 ⑦⑧⑨ | 没有会话、写不进去、对话框队列拒绝、缺文件的产品回读 | ok=0 / status=refused / rc≠0，点名路径，无 .part |
| 68 ④⑤⑥⑦⑧ | 在第 N 个进度事件后取消、已存在目标文件、回调抛异常 | 进度停在落点、目标文件 sha 不变、无半成品、异常被具名且产物仍等于 CLI |
| 68 ⑩ | 两条 doctored 读法（没有取消仍绿 / 假取消仍绿）、尾段结论回落到帧号 | 判据红并点名「ok=1 / left a product behind / NOT discarded / does not name」 |
| 70 ①②③⑤⑥⑦⑧⑨⑩ | 观察序列与 tally、长时间读不回来、按住的产物、没有 commit 事件的账本、摘要不是这一跑的、两个进程同一相对目标 | 每条断言具体的 excuse / 问题行（产物长时间读不回来 / 摘要不是这一跑的 / 没看过产物 / 共用 scratch） |
| 15 ①③⑤⑧⑨⑪⑫⑬ | 放 Qt 上 PATH、旧拼法、偏好说 off、删目录、清空目录、换 GUI 为 CLI、错数据根、缺 mcp 目录、shim 依赖 PATH | 每条断言 rc=2 或那条准则的红行与它点名的那个名字 |
| 182 ①②③④⑤⑩ | 删一节、把可见算子混进来、改散文里的名字/数字、缺读数格、包内副本改一个字节 | 每条断言 problems 非空且点名 operator-missing / other-half-section / API_DOC_READING_KEY / not the same bytes |

### 四、削过的模块的 docstring 行（git diff 片段）

```
+"""削过（票 13）：原来这里还判「同一输入跑两遍逐字节相同」与「五条参数错误各回哪句话」。前者与 test_08_manifest 里
+两个 run 各跑一遍真实管线的确定性是同一件坏事（判一次就够）；后者既钉措辞又与 test_07_export_abc 的参数拒绝重复。…"""
（test_06_bake.py）
+票 13：删了「同一输入跑两遍逐字节相同」那一条——它与 test_08_manifest 里两个 run 各跑一遍真实管线（含 abc_selftest）
+的确定性判据是同一件坏事，判一次就够。…（test_07_abc.py / test_07_export_abc.py）
+票 13：删了 9 条。…（test_08_manifest.py）
+票 13：删了 5 条。…（test_08_e2e.py）
+票 13：删了 15 条。…（test_63_export_baked_vmd.py）
+"""削过（票 13）：原来这里还判长真资产那一族的五条…（test_68_export_progress.py）
+"""削过（票 13）：原来这里还判「每种观察落进三种判决」…（test_70_atomic_bake_products.py）
+"""削过（票 13）：原来这里还判随包文本怎么写…（test_06_portable_package.py）
+票 13：删了 6 条。…（test_15_packaged_acceptance_extended.py）
+票 13：删了 4 条。…（test_182_the_internal_operator_list_ships.py）
```

### 五、判不准

1. **纯正控的用例没有独立的红路径可注入**：`test_06_bake.test_writes_vmd_and_manifest_is_verifiable`、
   `test_08_manifest.test_written_manifest_round_trips_with_plan_6_1_fields` / `test_summary_json_is_one_document_on_stdout`、
   `test_06_portable_package` 的布局那几条只判「产品正常时的读数」。它们的坏法只能由产品代码注入（本批不许改产品），
   所以我把它们的红路径记在同一族里真正会注入的那一条上（第三节第二张表）。我试过两条外部注入（把夹具 VMD 末 4 字节
   清零、把签名首字节改掉），两条都没让对应用例红——夹具那份运动只按长度读，这两处改动产品根本不看。这既是
   「这两条判不了那个坏法」的实测，也是它们不必再立第二条的理由。
2. **`test_70` 的 `TwoProcessesOneRelativeTargetTest` 三条保留了，但它们判的是同一场并发的三个读数**
   （两个进程都成功 / 不共用 scratch / 轮询没看见非最终状态）。我没有把前两条并掉，因为第二条的「同一相对目标」
   前提断言在并掉之后没有落点；这里可能是下一刀还能收的地方。
3. **`test_68` 删掉的长真资产三条**（进度覆盖整段、真产物落地、又一次「进度不是命令」）与夹具那几条是同一件坏事，
   但长真资产那一跑本身是这一族里最贵也最独特的一条——我留下的是「长跑下事件循环真的转了」。若有人判「长跑
   的进度覆盖必须逐帧判」，那三条得重新立。
4. **`test_15` 的 shim 那一族**（`TheAgentDrivesThatWindowThroughTheShimTest`，7 条）判的是包内 MCP 前门，
   与票 12（算子/端口/mcp）的域相邻。按「同一模块编号小的票拥有它」它归本票，我没有删到只留一条，因为
   每一条读的是不同的格子（环境、pid、会话状态、截图摘要、上传批摘要、索引、错数据根）。若 12 已经判了
   同一批格子，这里还能再收。
