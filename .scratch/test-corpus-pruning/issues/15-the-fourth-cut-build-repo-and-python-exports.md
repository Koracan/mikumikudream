1	# 15: 第四刀·构建、仓库与 Python 出口的守卫
2	
3	**What to build:** Python 的固定与嵌入、便携数据根、仓库根与 scratch 落点、厂商校验，以及仓库级那批守卫。这里是形状判据最密集的地方，也是误咬最容易发生的地方（"这个默认值只许写在一处"这类）。只留能指名"哪个坏法会让它红"的；若某条只钉某一处源码的写法，按换形次序换成编译器或解释器能看到的事实。
4	
5	**Blocked by:** 03, 04, 05, 06.
6	
7	**Status:** ready-for-agent
8	
9	- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
10	- [ ] 只钉"某一处源码怎么写"的判据消失或换形；换形的落点是编译期/链接期事实或既有读数
11	- [ ] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
12	- [ ] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
13	- [ ] 削过的模块各留一行 docstring；整份删的不留
14	- [ ] 快档（或这一域的窄跑）绿，贴一次读数路径
(End of file - total 14 lines)

## Comments

落账：分支 `pr/prune-d4`（基于 main `c5bf468e`），本票一个提交。快档全量 `mise run test --tier fast --no-build -j 3` 绿：
`build/test-results/20261023T143500Z-fast-j3.txt`（head `c5bf468e`，verdict `green`，`cases=2969 passed=2969 failed=0`）。
全量档窄跑（本票那 3 个全量档专属模块 `test_03_qt_whitelist` / `test_86_deterministic_relink` / `test_69_strings_point_at_real_things`
与票 13 的六个一起）绿：`build/test-results/20261023T142352Z-pattern-j3.txt`（`cases=133 passed=133`）。

**一处 `tools/` 的改动，必须报备**：删掉 `test_08_manifest` 里手写 manifest 那一条之后，`tools/check_sha256_implementations.py`
给 `tests/test_08_manifest.py` 登记的 `count=3` 变成了 2（`[B] an exemption entry does not match reality: registers count=3,
measured 2`）。按 test-disciplines §3.5「改一边必须把另一边跟上」把那条 count 改成 2、理由里少一个 payload；这是本票
唯一一处 `tests/` 之外的改动，除此之外没动 `tools/`。

### 一、每个模块拦哪几件真实会出错的事（今天的用例数 → 留下的条数）

| 模块 | 事实 | 今天 | 留下 |
|---|---|---|---|
| `test_01_python_home` | ①exe 旁边那份最小运行时被用上（不是编译期烘进去的那份）②--python-info 说清哪份运行时、找过哪些候选 ③._pth 按 ABI 命名（改名即红、脚本不许跑）④._pth 的内容压过默认路径 ⑤旁边那份坏运行时具名红、不静默回落 ⑥旁边那份 ABI 不符具名红（找到的与期望的都点名）⑦旁边没有运行时可见地回落到烘进去的那份 | 7 | 7 |
| `test_02_python_embed` | ①pin 是系列、ABI 由系列推导、shipped 那份属于该系列、系列字面量只有一个来源、发布摘要与发布页 ②盘上归档等于发布摘要 ③工具自己的反证成立 ④dll 在 exe 旁、标准库进 python/ ⑤解出来的运行时按系列判（同系列另一个 patch 放行、错系列点名三样） | 5 | 5 |
| `test_02_python_pin` | ①pin 是系列不是 patch ②跑测试的解释器就是那个系列（含找不到 python 的检查器）③三条失败路（错系列、前缀里没有 python、完全没给）④configure 阶段同一道闸（含缺前缀）⑤三个入口 + cmake 共享一条纪律、默认值只声明一次、pin 系列不写在别处 ⑥宿解释器是那个系列 ⑦没有机器路径（含具名例外非空的反证）⑧烘进 mmdm 的解释器是那个系列 | 16 | 16 |
| `test_128_two_python_exports` | ①窗口程序的出口两块、CLI 出口只有算子那块 ②出口是纯读（空目录不留文件、不起解释器、不打算子输出）③两块的模块就是真在那里的模块 ④UI 那块点名的拒绝类就是算子层那个类 ⑤CLI 前门没有 UI 层（按名字导入失败、后面一行没跑）⑥脚本能问问题并拿到喂进去的答案/路径、坏答案与未知 kind 具名拒 ⑦文档里的示例真的在窗口上跑（每个入口一例）⑧反证：抽块/空块/没人实现的入口/「找不到名字」不许当具名拒绝/没跑完的示例 | 28 | 21 |
| `test_05_portable_data` | ①portable 模式把数据放在 exe 旁 ②user 模式落在 LOCALAPPDATA 下 ③mode 打错具名红 ④--data-dir 不收参数 ⑤真写不进去时回落且可见 | 5 | 5 |
| `test_02_dsh_root` | ①主检出是第一个自动候选（ground/miku/vendor/qt 四条）②消息里主检出排在锚前 ③显式覆盖压过主检出 ④显式给了却没有就红、不回落 ⑤去掉主检出那一步，四条定位都回到锚 ⑥git 给意外形状时不许猜（两条臂）⑦候选全是绝对路径、存在性检查 ⑧这棵树真的解出主检出 | 19 | 14 |
| `test_no_machine_local_paths_in_tests` | ①测试里没有谁的本机绝对路径 | 1 | 1 |
| `test_02_vendor_verify` | ①参考源验证器绿且把测得的摘要印在 pin 旁边 ②每个脚本能重建自己的输入（走 vendor_refs）③摘要不符即拒 ④改 pin 让验证红 ⑤被改一个字节的 vendored 树被检出并点名 ⑥定位器的 skip 契约（候选表 + 取回命令）⑦显式给错的 vendor 根是红不是 skip ⑧指对真根是绿 | 12 | 8 |
| `test_03_qt_whitelist` | ①白名单与 windeployqt 两向对账 ②多一条没写理由即红 ③真用的 dll 被抽掉即红（含恢复后转绿）④候选表不许随机器 PATH 变 ⑤包里恰好只有白名单、没有禁运目录/名字 ⑥导入闭包覆盖每个 Qt dll ⑦manifest 记 Qt 版本与白名单 | 8 | 7 |
| `test_60_sha256_single_implementation` | ①干净副本绿且扫描面不空 ②新裸实现点名 file:line ③改用共享 helper 仍绿（不许误咬）④豁免项的实现没了即红 ⑤这份读数走过整棵树 ⑥实现只被一个目标编译 ⑦每个算摘要的目标都链那个库 ⑧第二个编译副本即红 ⑨掉链边的目标即红 ⑩没人读那个头即红 | 11 | 10 |
| `test_81_engine_math_single_implementation` | ①双精度数学只有一个编译家 ②每个 physics 源只有一个编译家 ③读那个头的每个目标都链它的家 ④第二个副本即红 ⑤physics 源编进窗口层即红 ⑥掉链边的读者即红 ⑦没人读那个头即红 | 8 | 7 |
| `test_85_link_determinism_flag` | ①真图每条链接边都带确定开关、两个 exe 都在 ②图比构建描述新 ③抽掉开关即红并点名每个 exe ④非链接边带开关即红 ⑤空图即红 | 6 | 5 |
| `test_86_deterministic_relink` | ①冷构建真的编了、链了 ②第二次只重链 ③两次链接逐字节相同 ④判据能分开两批字节 | 4 | 4 |
| `test_137_the_interface_layer_is_absent` | ①这个前门没有界面层：按名字导入失败、后面一行没跑 ②那句具名理由只有一个编译家、五个回落点都链它 ③无窗产品的链接闭包与导入表里没有 Qt（有窗的必须有，反证有牙）④同一条请求在两个前门给一个 code 与一句话 ⑤拿路径的那个动作声明 `path`、给了就跑、没给就拒 | 27 | 22 |
| `test_148_the_session_actions_are_the_library_private` | ①会话动作一族从声明表读出来 ②没有一个会话动作能从外面够到 ③宿主面为外部 TU 编得过 ④那条一次调用的见证仍被拒 ⑤读数能红（公开动作、空家族、失败没点名私有成员） | 10 | 8 |
| `test_61_recorded_bytes_eol` | ①真树绿且命中表不空 ②小树先绿 ③抽掉规则即红并点名路径与要加的规则 ④陈旧条目即红 ⑤期望值变了即红 ⑥空清单即红 ⑦被记账的 profile 是 CRLF 且是新字段集 | 9 | 7 |
| `test_82_i18n_catalog` | ①产品问到的每个 key 都在目录里 ②删掉一个 key 要点名 ③少一行语言是另一条判决 ④默认语言跟系统 locale（含回退理由）⑤每种语言渲染自己那一列 ⑥渲染的面板就是目录行 ⑦界面上看得见在用哪种语言 ⑧中文 locale 下菜单标题是中文那列 ⑨没有 fr 列就回落英文并说明 ⑩目录读不到仍要渲染 key 且可见 ⑪key 缺了渲染 key 本身 ⑫点语言格立即重绘、不重启 | 14 | 12 |
| `test_71_comments_carry_no_ticket_or_doc_pointer` | ①任何被跟踪的文本文件都不写那条历史路径 ②把路径放回一个真文件时判据点名行 ③豁免表短且每条都不陈旧 ④扫描覆盖整棵树、跳过规则只在根点目录、不打开 `src/` | 5 | 4 |
| `test_141_the_sources_say_it` | ①目录是 UTF-8 一行一 (key, language)、无 BOM、行尾确定、有序、不重复、每个 key 有英文行 ②语言集合就是代码认识的那几个 ③每条 README 句子每种语言都有行 ④删一个 key / 删一行英文 都要点名 ⑤目录路径自带行尾规则 | 6 | 6 |
| `test_144_the_internal_headers_are_guarded` | ①这一族非空 ②每个内部头对外部 TU 编不过 ③每个内部头对库自己编得过 ④一对编译只差那个宏 ⑤宏只给库（别人抄了即红、库里的 TU 少了即红、空表即红）⑥一条不点名层的诊断读不成守卫 | 12 | 9 |
| `test_69_strings_point_at_real_things` | ①「不可复算」那句只出现在那条路上 ②加载日志里的代码指针落在真文件上 ③非有限值那条拒绝点名字段、什么都不写、控制组能写 ④about 点名的那几条许可路径与源码要约都在包里 ⑤licenses/README 点到的路径、notices 的那一节、源码要约都在包里 | 17 | 13 |
| `test_94_cjk_literals` | ①CJK 字面量点名行号 ②注释里的中文不算字面量 ③全角形式与 CJK 标点也算 ④原串跳过 ⑤没有收尾引号停在行尾 ⑥器械读全了没有 ⑦扫出来的 ⊆ 白名单 ⑧白名单两向（扫出来没被盖住即红；被盖住的字面量少了仍是绿）⑨读数的形状（读少了、空表、自相矛盾） | 23 | 20 |

本票合计 253 → 211（−42）。整份删的模块：无。

### 二、同一件坏事只留一条（本票收拢的组）

- `test_02_dsh_root`：「git 给出意外形状」五条收成两条；「祖先链长度是 6」是默认值形状，删；「第一个自动候选
  就是主检出」与「消息里主检出排在锚前」重复。
- `test_02_vendor_verify`：三个参考源的「验证器绿」收成一条（bullet，它把测得的摘要印在 pin 旁边）；
  「改 pin 让 nanoem 红」与「改 pin 让真 tarball 红」重复；「显式根缺这一份」与「显式根不存在」重复。
- `test_03_qt_whitelist`：「删一个必需插件让整棵树红」与 `test_06_portable_package` 的 proof_1 是同一条 `check_tree`，删这里。
- `test_60`：两条「陈旧豁免」收成一条。
- `test_81`：「这份读数走过整棵树」与 `test_60` 的同名那条读的是同一张 build graph，删这里。
- `test_85`：「cache 与图对 GUI 意见一致」与两条「两个 exe 的链接边都在」重复。
- `test_137`：宿主上读到同一句导入失败 / 导入失败什么也没做，与「按名字失败、后面没跑」重复；「src/ 下没有库
  直接链那套工具」是链接闭包那条的树级版本；两向那一族的两条 doctored 形状收进留下的两条；「吞掉路径的拒绝」
  与「没有路径就跑」重复。
- `test_148`：两条读数反证（成员离开了类、编译没提过这个名）与留下的三条覆盖同一族误读。
- `test_61`：两条注入（只写 text 不写 eol、src/ 那一族掉规则）与留下的两条是同一件坏事。
- `test_82`：「装了模型的会话下面板也渲染目录列」与「渲染的面板就是目录行」重复；「语言格是个按钮、点击是真的
  点击」与「点一下立即重绘」重复（且窗口控件那一半归 09/10）。
- `test_71`：「每一种载体都被点名」与「把路径放回一个真文件时点名」是同一个判定函数的两个样本。
- `test_144`：见证对那三条判的是同一个具体头，而「每个内部头」两条已经判了整族。
- `test_69`：两条日志指针收成一条；两处文档里「源码要约在哪里」各判一遍，留一处；「about 里没有哈希承诺」判
  那句话怎么写；「README 点到的 notices 两份都在」是「点到的每条路径都在」的子集。
- `test_94`：字符字面量、注释剥离两个扫描器内部样本删；「每条登记都带一句为什么它是数据」判的是登记表的散文
  （含 `must contain 'data'` 这条措辞），删。

### 三、注入表（事实 → 坏法 → 红的原始输出 → 覆盖的用例）

外部注入（坏法只落在副本上，跑完从副本还原）：

| # | 事实 | 注入 | 红的原始输出要点 | 覆盖 |
|---|---|---|---|---|
| R6 | 被记账的 profile 是 CRLF（盘上字节与行尾） | `cp profiles/stable.json .dsh/inj/…orig`，把 CRLF 全换成 LF 跑同一条，再从副本还原（还原后 45 个 CRLF 逐字回来） | 判什么：被记账字节里不许有裸 LF；`AssertionError: b'\n' unexpectedly found in b'{\n  "schema": …' : profiles/stable.json has bare LF mixed in: the checked-out bytes vary with the platform and so does the recorded sha` | `test_61_recorded_bytes_eol.RecordedBytesEolTest.test_vi_the_recorded_profile_carries_the_new_field_set_with_crlf` |
| R7 | 包内目录就是仓库那一份字节、包里那些通知就是目录声明的那几条 | 见票 13 的 R3/R4（同一份 doctored stage） | `the package has no i18n/catalog.tsv`；`declared over there but missing here: ['no-authentication']` | `test_82_i18n_catalog` 的目录完整性在仓库侧，包内侧的读数由 `test_15`/`test_93` 判 |

模块自带的注入（坏法由用例自己写在副本上）：

| 事实 | 用例内的注入 | 它断言的红 |
|---|---|---|
| 01 ③④⑤⑥⑦ | 改 `._pth` 名字、把 `._pth` 指向不存在的目录、旁边放一份坏运行时、改 ABI、拿走运行时 | 每条断言 rc≠0 且点名那份运行时/两个 ABI；回落那一条断言 `[WARN]` 里点名烘进去的那个 home |
| 02_embed ②⑤ | 改盘上归档、换成错系列 | 摘要不符即拒；错系列点名期望系列/钉住系列/shipped 版本 |
| 02_pin ③④⑤⑦ | 错系列、前缀里没有 python、完全不给、把系列写进别处、机器路径、具名例外 | 每条断言 rc=1 或 configure 非零并点名；例外非空那一半是反证 |
| 128 ⑧ | 抽掉 UI 块、空块、null 块、没人实现的入口、把「找不到名字」当拒绝、没跑完的示例 | 每条断言 problems 非空并点名 UI_BLOCK_KEY / victim / NOT_FOUND_MARK |
| 05 ③⑤ | mode 打错、真写不进去 | rc=2 并点名那个值；回落 `[WARN]` |
| dsh_root ④⑤⑥ | 显式给错、去掉主检出那一步、git 的两条意外形状 | `RequiredAssetMissing` / `VendorRefBroken`；候选表里没有「main checkout」 |
| vendor ③④⑤⑥⑦ | 摘要不符、改 pin、改一个字节、没有参考源、显式给错 | 每条断言 rc≠0 并点名（VERDICT / f*63 / DIFFER vendor/nanoem/nanoem.h / candidates searched） |
| qt ②③④ | 多一条没理由的 dll、抽掉 Qt6Network、带/不带 PATH 比候选表 | rc=2 并点名；候选表必须相等 |
| 60 ②④⑧⑨⑩ | 新裸实现、豁免项实现没了、第二个编译副本、掉链边、没人读头 | 每条断言 rc≠0 并点名 file:line / 那一项 / 目标与库 |
| 81 ④⑤⑥⑦ | 第二个数学副本、physics 源编进窗口、掉链边的读者、没人读头 | 同上，点名 DOBLE_MATHS / physics_driver.cpp / mmdm_report / MATHS_HEADER |
| 85 ③④⑤ | 抽掉开关、把开关放到非链接边、空图 | 每条断言点名的 exe 数 == 链接边数，或点名 archive-probe.lib / has no target |
| 86 ④ | 两批不同字节 | 判据必须能分开它们并点名 exe |
| 137 ③④⑤ | 让一个核库链 Qt6Gui、导入表带 Qt6Gui、两个前门给不同 code/句子、空导入表 | 每条断言 problems 非空并点名 Qt6Gui.lib / Qt6Gui.dll / 那一行 |
| 148 ⑤ | 公开动作、空家族、失败没点名私有成员 | 每条断言 problems 非空并点名家族里那个名字 |
| 61 ③④⑤⑥ | 抽掉规则、陈旧条目、期望值变了、空清单 | 每条断言点名的路径与 `text eol=lf` / `[STALE]` / `the registry is empty` |
| 82 ②③⑪ | 删一个 key、删一行语言、删两行让 key 渲染自己 | 每条断言点名那个 key 或那一行 |
| 71 ②③④ | 把路径放回一个真被跟踪文件、一条陈旧豁免、`src/` 不许被打开 | 断言点名那个文件与行号；`inside == []` |
| 141 ④ | 删一个 key、删一行英文 | 断言点名 `dock.help` |
| 144 ⑥⑤ | 一条不点名层的诊断、别人抄宏、库里的 TU 少宏、空表 | 每条断言 problems 非空并点名文件与宏 |
| 69 ②③ | 把日志里的指针改成不存在的文件 | `src/session/no-such-unit.cpp` 被点名 |
| 94 ⑦⑧⑨ | 一条没被盖住的字面量、删一条登记、空表、读少了、自相矛盾 | 每条断言点名 `src/core/flag_scope.cpp:361` 或那个形状 |

### 四、削过的模块的 docstring 行（git diff 片段）

```
+票 15：删了 7 条。…（test_128_two_python_exports.py）
+票 15：删了 5 条。git 给出意外形状那五条收成两条…（test_02_dsh_root.py）
+票 15：删了 4 条。三个参考源的「验证器绿」收成一条…（test_02_vendor_verify.py）
+"""票 15：删了「删掉一个必需插件让整棵树判定红」…（test_03_qt_whitelist.py）
+票 15：删了「豁免项指向一个已删文件」…（test_60_sha256_single_implementation.py）
+票 15：删了「这份读数走过了整棵树」…（test_81_engine_math_single_implementation.py）
+"""票 15：删了「cache 与图对 GUI 的意见一致」…（test_85_link_determinism_flag.py）
+"""票 15：删了 5 条。…（test_137_the_interface_layer_is_absent.py）
+"""票 15：删了 2 条读数反证…（test_148_the_session_actions_are_the_library_private.py）
+"""票 15：删了 2 条注入…（test_61_recorded_bytes_eol.py）
+"""票 15：删了 2 条。…（test_82_i18n_catalog.py）
+"""票 15：删了「每一种载体都被点名」…（test_71_comments_carry_no_ticket_or_doc_pointer.py）
+"""票 15：删了见证对的三条…（test_144_the_internal_headers_are_guarded.py）
+"""票 15：删了 4 条。…（test_69_strings_point_at_real_things.py）
+"""票 15：删了 3 条。…（test_94_cjk_literals.py）
```

### 五、判不准

1. **`test_02_python_pin`（16）、`test_01_python_home`（7）、`test_02_python_embed`（5）、`test_141`（6）一条没删**：
   它们判的是「同一个默认值只有一处」「pin 是系列」「目录与代码认识的语言一一对应」，但这些是**产品面与解释器面**
   的事实（退出码 + 编译期断言 + 目录字节），不是措辞。每一条都答得出「哪个坏法让它红」（上面表里那些注入），
   也都答得出「什么是对的改动而它仍然绿」（换一份同系列的解释器、加一种语言）。若这一域还要减，先看
   `test_02_python_pin` 的「三个入口 + cmake 共享一条纪律」那条——它读的是 cmake 与 mise.toml 的结构，
   与「configure 阶段同一道闸」那条有重叠；我没有并，因为前者判三个入口都接上了，后者判那道闸本身。
2. **`test_137`（27 → 22）与 `test_148`（10 → 8）留下的仍是编辑前被重写过的一族**（docstring 里写着「原来这一族读
   src/ 全树文本，现在改判库边界与链接行」）：它们现在判的是编译器/链接器看得见的事实，我按同一件坏事收了一遍，
   但没有把两向那一族的 doctored 形状再并到一条，因为每一条 doctored 形状对应一种不同的误读（另一个带的句子、
   空家族、编译坏了）。这里还能再收，但得有人拍板「读数的一种误读值不值得一条反证」。
3. **`test_94` 的「扫出来的 ⊆ 白名单」只判一向**是用户已经拍过的决定（CJK 少了是方向、陈旧条目是杂事），我保留；
   「每条登记都带一句为什么它是数据」删掉之后，登记表的散文不再有判据——这是有意为之（措辞不是产品面），
   但若有人要防止登记表变成一句话都不写的表格，得从「每条登记的 kind 在闭集里」那一格重新立。
4. **`test_128` 我把「没答案可给」与「没走到另一条拒绝路」两条也删了**：它们与「坏答案具名拒」「未知 kind 具名拒」
   是同一个判定函数的另外两种输入。如果那条「另一条拒绝路」真的存在过（我在代码里没找到它会走的路径），
   这一条应该重新立。
