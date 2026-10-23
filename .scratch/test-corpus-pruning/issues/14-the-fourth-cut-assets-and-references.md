1	# 14: 第四刀·资产、参照与样机
2	
3	**What to build:** 资产铸造与策略、采集与 ingest 的见证、真值样机、fixture 形状这一域。参照物与样机是证据不是规格，按误咬轴逐条判：留下"我们的结果对得上 MMD""这份样机的形状是那一份"这种，删掉把某次采集的具体路径或计数钉死的形状。
4	
5	**Blocked by:** 03, 04, 05, 06.
6	
7	**Status:** ready-for-agent
8	
9	- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
10	- [ ] 同一件坏事只留一条：留带反证、判产物字节或读数的那条；正控与它的反证一起留一起走
11	- [ ] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
12	- [ ] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
13	- [ ] 削过的模块各留一行 docstring；整份删的不留
14	- [ ] 快档（或这一域的窄跑）绿，贴一次读数路径
(End of file - total 14 lines)

## Comments

落账：分支 `pr/prune-d4`（基于 main `c5bf468e`），本票一个提交。快档全量 `mise run test --tier fast --no-build -j 3` 绿：
`build/test-results/20261023T143500Z-fast-j3.txt`（verdict `green`，`cases=2969 passed=2969`）；全量档窄跑见票 13 的读数
（`20261023T142352Z-pattern-j3`，133 例绿，含本票的 `test_69`）。

### 一、每个模块拦哪几件真实会出错的事（今天的用例数 → 留下的条数）

| 模块 | 事实 | 今天 | 留下 |
|---|---|---|---|
| `test_80_asset_policy` | ①手工模块表与真用真资产的模块两向对账、每条都走 require_miku ②没有覆盖时控制模块真的绿 ③显式给的 miku 不在 ⇒ 每条臂红，点名路径/候选表/取回入口/「显式给了但不在」 ④干净克隆上一条也不许自动 skip ⑤本机 miku 就是 pin 的那一份 | 6 | 5 |
| `test_c3c5_collect_assets` | ①新 PMX 读到 EOF 且带 morph / 表情帧（MMD 9.32 的硬要求）②SDEF 顶点真是 SDEF 且有 BDEF2 孪生 ③移动付与只隔离那一位 ④物理后变形只差那一位 ⑤IK 开关对只差 IK 段 ⑥单摆对只差那个关节 ⑦manifest 列出每个新文件（serves 号）⑧产品读得完每个新文件 | 9 | 8 |
| `test_28_clean_ik_truth_ingest` | ①census 与目录、status.json、字节两向对（含反证）②每条样本的行数/帧/骨与记账自一致 ③v1 就是 v1、unknown 不许被当成值（含反证）④运动就是夹具那批字节（含翻转一字节的反证）⑤ingest 副本 == 源只改一处（含反证）⑥IK off 让腿逐位不动、IK on 让膝盖动 | 12 | 11 |
| `test_58_real_mmd_attribution` | ①census 与读侧门一致、这条样本记在 status.json 里 ②ingest 的字节被钉住、形状是 /2、switches/physics_reset/collector/vertex_stream 各就各位、行与帧自一致 ③ingest 块不存在 ④这段运动的原文就是那条 296 字节、换两块只动 80 字节 ⑤两侧输入在两个键上一致 ⑥我们的归因对得上真 MMD（0.033669 度那一条）⑦换掉两块就红 | 7 | 7 |
| `test_42_ik_chain_matches_real_mmd` | ①采集钉住的正是喂给求值器的那两个文件、IK 开关记成 unknown ②真 MMD 在窗口内到达目标 ③我们也在窗口内到达 ④到达量对得上 ⑤膝盖内角对得上 ⑥锚骨逐位相同 ⑦链上各关节世界位置在实测界内 ⑧被污染的窗口上两侧必须差很多（这条量具有牙）⑨采集缺失/短矩阵具名拒 | 13 | 11 |
| `test_50_lamb_witness` | ①缺资产是失败不是 skip（类型 + 真跑一次）②显式给错要红、带两个网址与候选表、不回落 ③这条标准运动不许入库 ④这份运动就是记录的那 296 字节那份 + 读侧记录数自一致 ⑤段记账：带哪些段、缺哪一段、走到文件尾 ⑥文件级往返拒并点名缺的 4 字节 ⑦非法名与记录块形状 ⑧短骨变体是另一份文件 | 13 | 10 |
| `test_26_saba_harness_recipe` | ①每个配方文件在盘上且被 git 跟踪（删了就重建不了）②vendor_refs 那张参考源表登记了 saba-harness 与它自己的取回命令 ③真机上验证器绿 ④被改过一个字节的部署副本被拒并点名文件 ⑤显式给错的根是红不是 skip | 8 | 5 |
| `test_02_fixtures` | ①每个夹具存在非空、魔数/版本对 ②独立字节校验器逐个接受 ③坏样本被拒并给出理由 ④提交的资产 == 当前代码生成的字节、冻结项逐值对 ⑤manifest 描述的文件与字节对得上 ⑥VMD 骨名就是 PMX 原名 ⑦超长骨名从任何 VMD 都够不着 ⑧相机段有真关键帧 ⑨每个 VMD 带 IK 开关轨 ⑩严格解析器几乎每个夹具读到 EOF ⑪声明的宽度就是写出的宽度（含反证）⑫每个夹具都有 morph 与表情帧 ⑬morph 不是空壳、索引在范围内 ⑭生成器造的坏宽度样本被拒 | 19 | 16 |
| `test_13_oracle_samples` | ①oracle 字节就是记录的那几份（sha/行数/帧/骨）②每条 provenance 钉的是仓里的夹具、输入记账门绿 ③改一处摘要要红 ④样机集变大不许让逐条判据红 ⑤manifest census 只是诊断 ⑥四份骨架样本的 provenance 结构 ⑦collected 不等于有默认 oracle ⑧矩阵良形、平移在 3/7/11 | 8 | 8 |
| `test_19_vertex_oracle_samples` | ①顶点那几份的字节/记账/provenance 钉对 ②改一处摘要要红 ③记录形状与 buffer 语义 ④buffer 索引就是 PMX 顶点号、世界位移与 morph 偏移不同 ⑤重复采集逐字节相同、换状态才不同 | 7 | 5 |
| `test_09_oracle_vertices` | ①默认配置只写那两个文件且字节不变 ②vertices=all 写顶点文件、骨产物一字节不动 ③索引表与 buffer 子集 ④没有顶点 API 时降级为 none 并告警 ⑤同一件事走既有假双 | 5 | 5 |
| `test_14_sdef_real_spherical_deform` | ①夹具前提：孪生对逐位相同、C/R0/R1 与实测对 ②SDEF 修正对得上真 MMD 的锚点（逐帧）③BDEF2 孪生不受影响 | 3 | 3 |
| `test_fixture_channel_discipline` | ①生成器绿并记录已登记的历史违规 ②提交的 manifest 遵守通道纪律（含两条反证）③已知违规就是冻结的那九条 ④新夹具被声明并记账 ⑤nocam 对只差相机段 ⑥nocam 对只差 IK 开关位 ⑦camera-only 夹具带真相机键 ⑧没有 VMD 混骨键与相机键 ⑨既有混装夹具被字节冻结 | 14 | 11 |

本票合计 124 → 105（−19）。整份删的模块：无。参照物与样机（真 MMD / MMDBridge 采集、mmd_tools 回放、SDEF 锚点、
独立 Python 镜像）一条没删；删的都是「同一件坏事判第二遍」与「钉某次采集的具体计数」。

### 二、同一件坏事只留一条（本票收拢的组）

- 缺 lamb 的取回契约：`test_50` 四条（缺资产不许 skip、显式文件给错、显式目录给错、没有候选）收成两条
  （显式目录给错——它带 `lamb_path()` 不回落这一格；以及真跑一次的复制树模拟），`test_80` 里同一件事的第二遍删掉。
- 配方被跟踪：`test_26` 两条「在盘上且被 git 跟踪」收成一条。
- 源文本形状：`test_26` 删掉「pin 只在验证器里且是 40 位」「fetch 任务走验证器」两条——它们读的是 tools/ 脚本的写法，
  而它们拦的事（pin 漂了就红、取回走一条实现）由验证器在真机上跑一次与 `vendor_refs` 那张表判。
- 读到 EOF：`test_c3c5` 的「严格解析器读到 EOF」与样机自检里那条重复，删；产品读得完由 `test_our_reader_accepts...` 判。
- census：`test_28` 的「两条新样机录进 status.json 且过读侧门」与同模块 census 那条重复，删。
- loader 反证：`test_42` 四条收成两条（缺采集、短矩阵）。
- 生成器：`test_02_fixtures` 的「退出码 + ≥15 条 [OK]」「两次生成逐字节相同」「manifest 列出关键帧」三条删
  （第一次的计数是布局假设，第二次与「提交的资产 == 当前代码」重复，第三条由相机段/IK 段两条判）。
- 顶点 census：`test_19` 的两条与 `test_13` 里同名同 helper 的那两条重复，删 `test_19` 的两条。
- 通道纪律：`test_fixture_channel_discipline` 里「新生成的 manifest 遵守纪律」与提交的那一份重复；「README 指向
  disciplines.md」与「disciplines.md 的表与字节对账」判的是仓内文本怎么写/放在哪，删（纪律本身由 manifest 的两向
  不变量与两条反证判）。

### 三、注入表（事实 → 坏法 → 红的原始输出 → 覆盖的用例）

外部注入（坏法只落在副本上，跑完从副本还原）：

| # | 事实 | 注入 | 红的原始输出要点 | 覆盖 |
|---|---|---|---|---|
| R5 | 提交的夹具 == 当前代码生成的字节 | 把 `assets/fixtures/ik-toggle-on.vmd` 复制到 `.dsh/inj` 后从树里删掉，跑同一个模块，再从副本还原 | 判什么：两边的文件集合；期望两边相等，实际少一条：`'ik-toggle-on.vmd' / First extra element 75: 'two-material-shared-vertex.vmd'`，尾句 `assets/fixtures and the file set just generated differ (it has to be regenerated and committed)` | `test_02_fixtures.FixtureGenerationTest.test_committed_assets_match_the_current_code` |

我还试过两条不落到磁盘产品的注入（把夹具 VMD 末 4 字节清零、把首字节改掉），两条都没让本票的对应用例红——
本票的判据读的是 products/采集字节，不是夹具的签名；这两条实测写在票 13 的「判不准」里。

模块自带的注入（坏法由用例自己写在副本上）：

| 事实 | 用例内的注入 | 它断言的红 |
|---|---|---|
| 80 ③④ | 显式给一个不存在的 miku / 在一个没有 `.dsh` 的干净克隆里跑每一条臂 | rc≠0、文本不许出现 skip、点名路径与候选表与取回入口 |
| c3c5 ②③④⑤⑥ | 夹具本身就是反证对（SDEF vs BDEF2、付与开/关、物理后变形开/关、IK 开关对、单摆有/无关节） | 每对只差那一位/那一段，差多了就红 |
| 28 ①③④⑤ | 改 census、把 /1 提成 /2、翻转夹具一个字节、手改 ingest 副本 | 每条都断言 problems 非空并点名（does not match / switches / 重建摘要不等） |
| 42 ⑧⑨ | 被污染的窗口读数、缺采集、短矩阵 | 两测差得不够大就红；三种坏采集具名拒 |
| 50 ②③⑥⑦ | 显式目录给错、`.gitignore` 少一条、文件级往返、非法名 | 每条断言 rc≠0 / RequiredAssetMissing / 点名两个网址与候选表 |
| 26 ③④⑤ | 改一个字节的部署副本、显式给错的根 | 验证器 rc≠0 并点名文件；`VendorRefBroken` |
| 02_fixtures ②③⑤⑦⑩⑪⑬⑭ | 独立校验器、坏样本、manifest 与字节、超长名、严格解析器错宽度 | 每条断言点名那份文件或那条坏样本 |
| 13/19 ①③ | 改一处 provenance 摘要 | `does not match` |
| 09 ④ | 没有顶点 API 的采集 | 降级为 none 并打印告警，骨产物字节不动 |
| 14 ①②③ | 真 MMD 的锚点表（TRUTH_ABS_DELTA）与 BDEF2 参照 | 逐帧偏差超过容差即红；v22 取了 BDEF2 语义时那条 7.0e-02 的红 |
| channel ②③④ | 给一份 model motion 加一个相机键、去掉一条登记 | 每条断言 problems 非空并点名目标与 `model_motion` / `no pollution record` |

### 四、削过的模块的 docstring 行（git diff 片段）

```
+"""票 14：删了「缺 lamb 的消费者要红」那一条——它与 test_50 的缺资产红臂、与这里缺 miku 那一条是同一件坏事…"""
（test_80_asset_policy.py）
+"""票 14：删了「严格解析器读到文件尾」那一条…（test_c3c5_collect_assets.py）
+"""票 14：删了「两条新样机录进了 status.json 且过了读侧门」…（test_28_clean_ik_truth_ingest.py）
+"""票 14：删了「空采集」「断行采集」两条…（test_42_ik_chain_matches_real_mmd.py）
+票 14：删了「显式文件给错」「没有任何候选」两条与「相机段不存在」那一条…（test_50_lamb_witness.py）
+"""票 14：删了「验证器与任务也被跟踪」「pin 只在验证器里且是 40 位」「fetch 任务走验证器」三条…（test_26_saba_harness_recipe.py）
+"""票 14：删了「生成器退出码与 ≥15 条 [OK]」「两次生成逐字节相同」「manifest 列出关键帧」三条…（test_02_fixtures.py）
+"""票 14：删了「样机集变大不许让逐条判据变红」与「manifest census 只是诊断」两条…（test_19_vertex_oracle_samples.py）
+"""票 14：删了「新生成的 manifest 遵守通道纪律」…（test_fixture_channel_discipline.py）
```

### 五、判不准

1. **本票的删除比例最小（−15%）**：这里的用例大多是「真采集的参照物 + 它的读数」，正是 spec 保留清单里的那几样。
   我把每一对「正控 + 反证」当成一个单位看，能收的只有同一件坏事的第二遍（上面的组），再往下删就要动参照物本身了
   （例如 `test_50` 里那一串「记录的 296 字节 / 段记账 / 缺 4 字节」）。若这一域还要再减，我建议先裁「同一次采集在
   两个模块各判一遍」的那几对（`test_28` 与 `test_58` 的 census、`test_13` 与 `test_19` 的 census），但那会丢掉
   「每条样本自己的记账」和「整份目录的记账」的区分——我没敢在没有人拍板的情况下丢掉它。
2. **`test_02_fixtures` 的严格解析器那三条**（读到 EOF、声明宽度、错宽度反证）与 `test_c3c5` 的样机自检有重叠，
   但我只删了 `test_c3c5` 那一条：解析器是独立的读法（不读产品），它自己带反证。
3. **`test_26` 删掉的两条读源码（tools/ 下的脚本）**：按 §7 它们不是禁区（不是 `src/`），但按「只钉某一处写法」
   的口径该走换形次序。换形的落点（验证器真跑一次、`vendor_refs` 的表）已经在了，所以这里是删而不是换形；
   若有人要一条「配方只在验证器里登记一次」的判据，得从「验证器读到几个 pin、每个 pin 是什么」那一格立。
