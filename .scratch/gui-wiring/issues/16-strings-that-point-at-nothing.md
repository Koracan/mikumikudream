# 16: 用户看得见的字符串指向**不存在的东西**（输出文本里的死指向 + 两处从来是假的许可指路）

**What to build:** 让**用户读到/在包里拿到**的每一句指路都指向**真的存在、且真的写着那件事**的地方；并在**产物**上判它（不是在 docs 散文上判）。

**Blocked by:** 12（它会动 `src/gui/app_session.cpp` 的关于文本）

★ **范围排除（用户 2026-10-01 的口径）**：`--help` / 用法那一批**引用文档的字符串现在不动** —— 用户之后会对 `--help` 做一次重构。所以本票**不碰** `src/gui/usage_text.*` 里的任何文字。
本票仍然处理：① 报错/日志文本里指向**已不存在**的文档小节（`project_file.cpp` / `timeline.cpp`）；② **两处"从来就是假的"许可指路** —— `licenses/README.md`（★ 随包分发）与关于文本里那句"Qt 源码 tarball 的 URL 与 md5 记在 docs/build/qt-gui.md"。
⚠ **关于文本那一条与 `--help` 重构有重叠**：如果那次重构会把关于文本一起改写，这条就并进去做（或者直接删掉那句承诺）—— 由用户定；在它定之前，本票按现状写。

**Status:** done（实测更正了票面两处前提，见 Comments：`licenses/README.md` 其实**不**随包分发；包内 `THIRD_PARTY_NOTICES` 确实记着 URL 与 md5 —— 关于文本那句承诺的病是「指错了地方 + 与生成物口径相反」；两次全量各有一条红：`test_62` 是真窗口事件流（单独重跑绿），`test_63` 那条我自己给了名字与产物对，与票 15 的名字并列写在 Comments 里，留给 tech lead 仲裁）

## 为什么（三类，都是"说了但指不到"）

### A. 输出文本里指向**已经不存在**的文档小节（票 14 按字节冻结停在原地）

* `src/gui/project_file.cpp:567` —— 报错文本："这条适用域登记在 docs/build/qt-gui.md 的**票 20 那一节**"（那一节已随票 13 删除）。
* `src/gui/timeline.cpp:838` 与 `:929` —— 日志/报错文本："见 docs/build/qt-gui.md **§19.2**"（同上）。

### B. ★ 两处**从来就是假的**指路（比 A 更硬：它承诺的东西那份文档里**从来没有**）

* `src/gui/app_session.cpp`（关于文本）："源码获取路径：licenses/Qt-SOURCE-OFFER.txt（…；**Qt 6.11.2 源码 tarball 的 URL 与 md5 记在 docs/build/qt-gui.md**）"
* `licenses/README.md:34`（★ **这个文件随包分发**）："这里**没有** Qt 的源码：Qt 源码按 `docs/build/qt-gui.md` 里记的 **URL** 获取（**tarball 的 md5** 与 git tag/commit 都记在那份文档里）"

**实测**：我 grep 过**重写前**那份 980 行的文档（`git show 845551a:docs/build/qt-gui.md | grep -n "download.qt.io|code.qt.io|源码获取|md5"`）⇒ **零命中** —— 也就是说这两句**在票 13 重写之前就已经是假的**（不是这次重写弄丢的）。
而"源码在哪拿"这件事**真的**写在别处：`tools/pack_portable.py` 生成的 `licenses/Qt-SOURCE-OFFER.txt`（官方发布页 + `code.qt.io` 的 git tag），并且那份文件**明确说"本包不复制官方发布页的哈希，避免转抄出错"** ⇒ 那句"tarball 的 md5"连**承诺的方向**都是错的。

⇒ 这正是 ADR-0018 说的那件事的**镜像**：写进文档的副本会烂；**指向副本的字符串**也会烂，而且烂在**用户手里**（关于对话框 + 包内 `licenses/README.md`）。

## 交付物

| 位置 | 改法 |
|---|---|
| `src/gui/project_file.cpp` / `src/gui/timeline.cpp` 那三句 | 输出文本改成指向**真的在的地方**：能指代码/测试就指那里；只能指文档就指**现有的节**（`docs/build/qt-gui.md` 现在只有环境与构建六节 —— 这三句讲的都不是环境与构建，所以**应当指代码或测试**，或把那半句**删掉**并把事实本身补在被指的代码/测试里）。改文本 ⇒ 同步改**读它**的用例。
| `src/gui/app_session.cpp` 关于文本 + `licenses/README.md` | "源码在哪拿"只许指**那个真的写了它**的产物：`licenses/Qt-SOURCE-OFFER.txt`（随包生成）。**不许**再承诺"md5 记在某处" —— 要么把 md5 真的放进去（你决定，并让生成脚本与 `tools/check_portable.py` 一起判），要么**删掉 md5 这个承诺**、只承诺"官方发布页 + git tag"。两条路都要在票面写清选了哪条、为什么。
| 读这些字符串的用例 | 同一票内对账（例如 test_28 的 `HelpPinsTest`、test_67 的许可清单断言）—— 改文本不改判据就是"判据与产品脱节"。

## 验收清单（要有牙）

- [ ] **在产物上判，不在 docs 上判**（ADR-0018）：新判据读**包内**的文件（`licenses/README.md`、`Qt-SOURCE-OFFER.txt`、以及 exe 自己打印的关于文本），断言其中每一句"指路"指向的东西**在包里存在且写着那件事**；命名/格式你定，但★不许★写成"docs 里必须出现某段散文"。
- [ ] 三句输出文本：改完之后，运行到那三条失败/日志路径（用例里构造），断言文本**点到的位置真的存在**（文件 + 那一节/那个符号），且该处**真的写着**那件事。
- [ ] **反证**（真做，至少两条）：A 把那句指路改回指向一个不存在的位置（例如 `docs/build/qt-gui.md §19.2`）⇒ 红并点名；B 从生成脚本里删掉 `Qt-SOURCE-OFFER.txt` 的产出 ⇒ 红（包里没有那份文件、或它没写"源码在哪拿"）。
- [ ] 不许改 `docs/**` 的**内容**（若某个指路最后决定指文档的现有一节，那是**改代码字符串**，不是往 docs 加东西）；不许新增 skip；全量 ⇒ OK + `[SKIP-CENSUS]` 跳过 0 条；票面写计数账。

## 纪律

1. **一句指路就是一个承诺**：承诺的东西必须在**读者拿到的那份东西里**真实存在（关于对话框 → 包内文件；包内 README → 包内文件）。
2. 判据判**产物**（包内文件 + 程序输出），不判 docs 散文（ADR-0018）。
3. 不许把 `licenses/README.md` 变成第二份"来源清单"：它的本分是"本目录放什么"，"源码在哪拿"的唯一来源是生成出来的 `Qt-SOURCE-OFFER.txt`。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-gui16`，分支 `impl/gui16-strings-point-at-real-things`，基线 **ab033d0**（开工那一刻 `master` 的位置）。
* 实现提交：**48469d7**（5 个文件：`src/gui/app_session.cpp` / `src/gui/project_file.cpp` / `src/gui/timeline.cpp` / `licenses/README.md` + 新判据 `tests/test_69_strings_point_at_real_things.py`）。
* 票面提交：本提交（只动本文件）。
* 我做这一票期间 master 前进了若干步（`0d21ddd` 票 12 验收、`f954136` 合并票 18、`27f5eb1` 票 18 验收，到收尾时是 `425c7da`（票 15 / 票 17 的更新））：本分支**没有跟**（base 一直是 ab033d0）。合并检查（只读，收尾时用 master=425c7da 重跑）：`git merge-tree --write-tree master HEAD` ⇒ **rc=0**（合并树 `ecbc4816`，无冲突）。主检出的 HEAD 全程一个字没动。
* 新判据按**已合并的票 18**那套尺子写：没有模块 docstring，只留三处"读代码看不出来"的短注释。

### ★ 先更正票面的两处前提（实测）

**1. `licenses/README.md` 不随包分发。** `tools/portable_common.py` 的 `LICENSE_ENTRIES` 里没有它；实测那份 zip 的 namelist 只有 `README.txt` + `licenses/{LICENSE, Python-PSF-LICENSE.txt, Qt-GPL-3.0.txt, Qt-LGPL-3.0.txt, Qt-SOURCE-OFFER.txt, THIRD_PARTY_NOTICES}`。所以票面那句「★ 这个文件随包分发」是**错的**。它仍然要改（它是仓库里给读者看的"本目录放什么"那一页），判据读的是**仓库**那一份；包内文件在**打出来的那个包**里判。我**没有**把它加进 `LICENSE_ENTRIES`（那会动包内文件集合与 manifest，而这一页的内容是仓库语境的）。

**2. "md5 从来不存在"要分清。** `THIRD_PARTY_NOTICES` §10.1（**它随包分发**）确实记着 tarball 的 URL、**md5** `cb3b718e2e589b61bd781b4596604a5b` 与 git tag/commit `ef55f427…`。所以关于文本那一句的病不是"哈希不存在"，而是：① **指错了地方** —— `docs/build/qt-gui.md` 里从来没有 URL/md5（重写前那份 980 行：`git show 845551a:docs/build/qt-gui.md | grep -n "download.qt.io\|code.qt.io\|源码获取\|md5"` ⇒ **零命中**）；② **与生成物的口径相反** —— `licenses/Qt-SOURCE-OFFER.txt` 明写"本包不复制官方发布页的哈希，避免转抄出错"。

### md5 这个承诺：选了「删掉」

1. 那个承诺的指路对象**只能是生成出来的那一份**，而那一份**明确不转抄哈希**；要"真的把哈希放进去"就得改生成器口径 + 让 `tools/check_portable.py` 一起判 —— 更大的一条改动，且与"避免转抄出错"直接冲突。
2. **一处事实一处来源**：包内 `THIRD_PARTY_NOTICES` §10.1 已经有一份能拿到哈希与来源；再在关于文本里承诺第二个副本，只会多一份**没有判据看着**的转抄。
3. 删掉之后，关于文本那句话与生成物**逐字对得上**（官方发布页 + `code.qt.io` 的 git tag 都记在那一份里）。

★ 如实记一条同类残留（**不在本票范围**）：`THIRD_PARTY_NOTICES` §10.1 那个 md5 / commit **没有任何判据**核对它是否仍与官方发布页一致（`tools/verify_qt.py` 只管 Qt 安装目录与两份许可正文）。本票没动 `THIRD_PARTY_NOTICES`。

### 关于文本那条与 `--help` 重构的重叠：我选了「改」

* 那句承诺**不在** `src/gui/usage_text.*`（用法文本，用户口径明令本票不动），而在 `AppSession::about_text()` —— Help → **关于** 的载荷：另一条字符串、另一个消费者。
* 留着的代价是"用户点开关于就看到一句假话"，而这次只是**删掉半个从句**（指路本身 `licenses/Qt-SOURCE-OFFER.txt` 一个字没动）。
* 那次 `--help` 重构若把关于文本一起改写，新判据会**继续**盯着这条承诺（`test_the_about_box_makes_no_hash_promise` / `test_the_source_offer_it_names_is_in_the_package_and_says_where`）。
* 证据：`git diff -- src/gui/usage_text.h src/gui/usage_text.cpp` ⇒ **空**（本票一处没碰）。

### 逐处改法（5 处，全在**字符串/文本**里）

| # | 位置 | 改法 |
|---|---|---|
| 1 | `src/gui/project_file.cpp`（`finite_or_fail` 的报错文本） | 「（这条适用域登记在 `docs/build/qt-gui.md` 的票 20 那一节）」→「（适用域 = `src/gui/project_file.cpp` 的 `document_is_finite()` 检查的每一个浮点字段）」 |
| 2 | `src/gui/timeline.cpp`（`--motion` 装载日志） | 「见 `docs/build/qt-gui.md` §19.2」→「那是有意的差别；GUI 侧那句点名由 `src/gui/edit_seam.h` 的 `carrier_not_reproducible_text()` 生成」 |
| 3 | `src/gui/timeline.cpp`（工程文件装载日志） | 同上（同一句话的另一处输出） |
| 4 | `src/gui/app_session.cpp`（`about_text()` 的"源码获取路径"那一条） | 「Qt 6.11.2 源码 tarball 的 URL 与 md5 记在 `docs/build/qt-gui.md`」→「官方发布页与 `code.qt.io` 的 git tag 都记在它里面」 |
| 5 | `licenses/README.md`（"怎么用"那两条） | ①「（见 `THIRD_PARTY_NOTICES` §10 与 `docs/build/qt-gui.md`）」→「（`THIRD_PARTY_NOTICES` 的 10.2 节是这份集合的权威说明；怎么构建与打包见 `docs/build/qt-gui.md`）」；②「Qt 源码按 `docs/build/qt-gui.md` 里记的 URL 获取（tarball 的 md5 与 git tag/commit 都记在那份文档里）」→「Qt 源码按包内生成的那一份 `licenses/Qt-SOURCE-OFFER.txt` 记的官方发布页获取（那边同时给出 `code.qt.io` 的 git tag，并写明本包为什么不转抄官方发布页的哈希）」 |

**改动面**：`git diff -U0 src/ | grep "^[+-]" | grep -v "^[+-][+-]" | grep -v '^[+-][[:space:]]*"'` ⇒ **零行**（三处改动全落在字符串字面量的行上）。
**没有改任何既有用例**：这几句输出文本在本票之前**没有任何判据**在读（对 `见 docs/build/qt-gui.md` / `§19` / `不是有限浮点` / `有意的差别` / `md5` 在 `ab033d0` 的 `tests/` 里 `git grep --fixed-strings` 全是零命中）。
**行尾（ADR-0016）**：三个 `.cpp` 保持 CRLF；`licenses/README.md` 保持 **LF**；新判据按 `tests/**` 现状用 CRLF（282 行）。

### 新判据：`tests/test_69_strings_point_at_real_things.py`（16 条）

读的全是**产物**：产品自己打印的三段（`--timeline-dump` 的两条装载日志、`--project-save` 的非有限浮点拒写、窗口探针的 about 载荷）＋**打出来的那个包**的 `licenses/`。

| 组 | 条数 | 判什么 |
|---|---|---|
| 装载日志（`timeline.cpp`） | 3 | 那句话只在**不可复现**那份动作上出现（可复现的对照上出现 ⇒ 红）；`--motion` 与工程文件两条路各判一次：文本里那处「`src/… 的 symbol()`」要文件在、符号写在里面、**而且打出这句话的 `src/gui/timeline.cpp` 自己用着它**；引 `§NN` ⇒ 红 |
| 非有限浮点拒写（`project_file.cpp`） | 3 | 拒写那条要**点名字段**（`viewport.camera_aspect`）、**文件真的没写出来**；对照（aspect 合法）写得出来；指到的那道闸要在 `project_write()` 的写盘路径上真的被调用 |
| 关于 + 包 | 5 | 关于点名的每一条 `licenses/…` 都要在**包里**存在；包里真有打印它的那个 exe；`licenses/Qt-SOURCE-OFFER.txt` 在包里且**真的写着**官方发布页（`download.qt.io`）、git 仓库（`code.qt.io`）、pin 的版本与 tag；关于里"源码在哪拿"那一句不许承诺 `md5`、不许指包外的东西 |
| `licenses/README.md`（仓库那一份） | 5 | "源码在哪拿"那一句只许指生成的那一份；它点名的路径要在仓库或包里找得到；`THIRD_PARTY_NOTICES` 在仓库与包里都在、README 点的 10.2 那一节在**包内那一份**里；那份 offer 真的写着"源码在哪拿" |

判据函数（`pointer_problems` / `missing_named_paths` / `source_pointer_problems` / `offer_problems`）就是正控与反证**共用**的那几个；没有一条读 `docs/**` 的散文（ADR-0018）。

### 反证（真做：注入 → 重建 → 红 → 还原 → 重建 → 绿）

**A 把那三句指路改回指向不存在的位置**（关于文本改回「…URL 与 md5 记在 docs/build/qt-gui.md」；`timeline.cpp` 那条日志改回「…见 docs/build/qt-gui.md §19.2」）⇒ **重建 ⇒ 红**：

```text
FAIL: test_every_license_path_the_about_box_names_is_in_the_package
AssertionError: Lists differ: ['docs/build/qt-gui.md'] != [] : 关于里点名了这些，可包里没有：['docs/build/qt-gui.md']
FAIL: test_the_about_box_makes_no_hash_promise
AssertionError: Lists differ: ["承诺了 'md5'：生成的那一份不转抄官方发布页的哈希，承诺与产物方向相反",
 'docs/build/qt-gui.md（这一句点名的位置不在包里：读者手里没有它）'] != []
FAIL: test_the_motion_path_sentence_points_at_its_implementation
AssertionError: Lists differ: ["引了文档小节号 '§19.2'：它随文档改版漂，读者按它找不到东西",
 '这句话一处代码指路都没有（要指就指到代码里的符号，或把话说完整）'] != []
原句：[WARN] timeline: 装载时的这条结论留在会话里（carrier），写回路径会照念一遍 —— GUI **不**拒绝保存：…（CLI 的 motion_set_key 对同一份文件是拒绝的，那是有意的差别，见 docs/build/qt-gui.md §19.2）
Ran 16 tests in 34.431s

FAILED (failures=3)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
```

**B 让生成脚本不再写"源码在哪拿"**（把 `tools/pack_portable.py` 里官方发布页那一行换成 `https://www.qt.io/`：仍然写着"Qt 官方发布"，但**不再点名真正放着源码的那一页**）⇒ **红**：

```text
FAIL: test_the_source_offer_it_names_is_in_the_package_and_says_where
AssertionError: Lists differ: ['缺 download.qt.io（官方源码发布页）'] != []
FAIL: test_the_offer_it_names_is_in_the_package_and_says_where
AssertionError: Lists differ: ['缺 download.qt.io（官方源码发布页）'] != []
Ran 16 tests in 36.415s

FAILED (failures=2)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
```

两条都**还原 + 重建 ⇒ 绿**：

```text
Ran 16 tests in 35.617s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 16 个用例全部通过
```

反证三问：① 被测的那个数变了吗 —— 变（关于里多出一个包外指路 + 一个 md5 承诺；offer 里少一个"哪儿拿"的字据）；② 只动了被测的那一样吗 —— 是（A 只动两句字符串、B 只动生成器里一行 URL）；③ 不写这段判据会红吗 —— 不会：这四处旧文本已在树上躺了很久，正是"没有判据 ⇒ 副本烂掉没人看见"。
★ **B 第一次我改得太狠，如实记**：把两行 URL 都换掉 ⇒ **包都打不出来**（`打包失败了（rc=2）`）—— `tools/check_portable.py` 的既有判据本来就要求那一份里有 `qt.io`/`qtbase`/`sha256`。那次红在**既有**判据上、不在我这条上，所以改成"去掉真正放着源码的那一页、但保留 `qt.io` 字样"这一版，才验到**我这条判据**的牙。

注入脚本在 `.dsh/`（不进仓库）；每次还原后 `git status --porcelain` 与 `git diff` 都与提交一致 ⇒ 反证的树就是实现提交那棵树。

### ★ 两次全量都有红 —— 而且这条红**有名字**（不是"环境抖动"，我收回第一次的判断）

两次全量（`build/logs/gui16-full.log` / `gui16-full2.log`）：

```text
第一次：Ran 1592 tests in 1393.541s / FAILED (failures=2)
第二次：Ran 1592 tests in 1362.339s / FAILED (failures=1)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
```

**第一条红（只在第一次出现）**：`test_62_viewport_timeline_binding.RealWindowUploadTest.test_the_uploads_follow_the_scrub_and_clear_on_new_project`

```text
[FAIL] window op 4 trigger:mmdm_action_new_project：触发 'mmdm_action_new_project' 之后的结论属于 'mmdm_viewport'
       —— 那个 QAction 没接上（或者 objectName 与动作清单漂了）
```

单独重跑 ⇒ `Ran 23 tests in 25.608s / OK / 0 skips`。**形状**：判据读的是 `window.last_outcome()`（`src/gui/main.cpp:617`，**每窗口**一份、不是模块级全局）。那一步是**真窗口**（`platform=windows`）：触发与读结论之间只要窗口收到一条别的输入（真窗口的事件流不归探针管），结论就会被另一个动作盖掉、命令日志多出来那一行 —— 属于"真窗口探针暴露在桌面事件流里"，不是跨用例的共享状态。**如实说**：那一次的事件现场我没有留住（只有整份日志）。

**第二条红（两次都在）**：`test_63_export_baked_vmd.RealAssetsTest.test_the_real_export_is_byte_identical_to_the_cli_product`

```text
第一次：GUI 83098461 字节 sha256=7e245964f8793bb06491aebcbe0c58df1f52d67afac781fc1a56060a44ce3afe
        CLI 83098461 字节 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62
第二次：同一对 sha（GUI 7e2459… / CLI 13560604…）
```

两次全量里那两行 `[STEP]` **逐字相同**（连临时目录名 `mmdm-export-baked-vmd-fa753f845a67a9e4`、`start='0' end='7191' model='../../tda/miku.pmx' physics='off'`、`物化 1718148 字节 sha256=45254aa350fc3b908b11a0bf611d9554fed411a64a898c7d7254abc6ed5e6ec7，与源动作逐字节相同=0` 都一样）。

#### 这条红的形状（逐键 diff，产物与脚本都留着）

* 产物对留档：`.dsh/tmp/t63-red/gui-real.vmd`（`13560604…`）与 `.dsh/tmp/t63-red/miku_baked.vmd`（`7e2459…`）+ `session-motion.vmd`（`45254aa3…`）；diff 脚本 `.dsh/tmp/t63_diff.py` 与 `t63_diff_detail.py`。
* 两份都是 **83098461 字节**、**748191 条骨骼键**、`(骨, 帧)` 列表逐条相同且顺序相同、**每一条的 64 字节插值块也完全相同**。
* 735680 条键不同。按每条键的最大 |pos|/|quat| 分桶：相同 25081、`<1e-6` 3911、`<1e-4` 0、`<1e-2` 75、`<1e-1` 4585、**`>=1e-1` 714539**。
* 第一处不同：第 854 条键（`左足D`，frame 3339，四元数第 7 位有效数字，~3 ULP）。最大处：`左足D` frame 6..11 —— 一份 `pos=0.000000,0.000000,0.000000`，另一份 `pos=-0.404050,1.335480,-0.030900`（四元数相同）。98 根骨带 `>=1e-1` 的差。
* ⇒ 不是"浮点尾数"，也不是"范围错位/另一份动作"：**同一套键里，一部分键的平移是 0、另一部分有值** —— 正是"**烘焙还没跑完/还没收敛**"的形状。

#### 输入是同一份（排除掉"喂进去的东西不同"）

* 导出 op 自己印的物化动作：两次全量都是 `45254aa3…`；干净上下文里也是同一个 `45254aa3…`（`.dsh/tmp/t63_harness.py` 两轮 + `t63_env_probe.py`）。
* 模型 `.dsh/tda/miku.pmx` = `01ba8a3c…`、源动作 `.dsh/lamb/lamb-long.vmd` = `90d012e9…`：**mtime 分别是 01:44 / 00:13（都远早于两次全量 18:21–19:22）** ⇒ 这两个共享真资产在两次全量期间**没有被任何进程写过**（`.dsh/tmp/asset_poller.py` 连续 5 分钟盯 sha + mtime，零变化）。

#### 机制（代码 + 观察）

1. **烘焙的产物文件在一轮烘焙里被整份重写多次**：`src/bake/bake_operator.cpp:822-884` —— 自洽迭代循环里**每一轮都把整份产物写一遍**（`:833 write_vmd(vmd_path, candidate)`），每轮之后回放、把残差补进键里（`:857-859 key.pos = key.pos + delta`）；循环结束后 `final-check` 再推稠密曲线并**最后写一遍**（`:877-884`）。
2. **观察到了这三个状态**（`.dsh/tmp/export_poller.log`，一次导出、每 2 秒读一次那个文件）：
   ```text
   20:08:46  miku_baked.vmd  ('file', 83098461, '7e245964f8793bb0', …)
   20:09:37  miku_baked.vmd  ('file', 83098461, '51d2372d02d9f1b4', …)
   20:10:28  miku_baked.vmd  ('file', 83098461, '13560604de586c39', …)
   20:11:18  manifest.json 出现 -> gui.vmd.part ('file', 83098461, '13560604de586c39')
   ```
   **第一次观察到的 `7e2459…` 就是全量里"GUI 的产物"** —— 也就是**自洽迭代第一轮那份文件**（没收敛、还没推稠密曲线）。
3. **产物目录名只跟"仓库相对目标路径"有关**：`src/gui/app_session.cpp:1581-1586` —— `scratch = 系统临时目录 / ("mmdm-export-baked-vmd-" + sha256(resolved)[:16])`，`resolved` 是**仓库相对**的目标路径（这次 `build/test-tmp/t63-export-baked-vmd/real/gui-real.vmd` ⇒ `fa753f845a67a9e4`）。导出 op 在算子返回后**直接读那个目录里的 `<模型主干>_baked.vmd`**（`:1783-1791`），读到什么就报什么、就装什么（`:1797-1820`）。
4. **同目标并发 ⇒ 两个进程互相踩**（`.dsh/tmp/race_export.py` 与 `race_control.py`，原始输出 `race_control.log`）：
   ```text
   === 两个并发的导出，**不同**目标（对照）
   P1 rc=0 reported=13560604… disk=13560604…   -> build/test-tmp/t63-export-baked-vmd/probe-ctl-a/gui.vmd
   P2 rc=0 reported=13560604… disk=13560604…   -> build/test-tmp/t63-export-baked-vmd/probe-ctl-b/gui.vmd
   === 两个并发的导出，**同一个**目标（撞车）
   P1 rc=1 reported=-   -> build/test-tmp/t63-export-baked-vmd/probe-race2/gui.vmd   disk=MISSING
   P2 rc=0 reported=13560604… disk=13560604…
   === 单独一次导出（干净对照）
   rc=0 disk=13560604…
   （更早一次同目标并发：两个进程**都** rc=1、**都**没有产物 —— 谁被谁删掉看时序）
   ```
5. **推论（这条红的现场）**：读方（导出 op）是在**它自己的算子返回之后**才读那份文件 ⇒ 要在那里读到"非最终态"，**只能是同一个 scratch 目录里还有另一个写者** —— 而在这台机器上这是常态：`.dsh/` 与 `%TEMP%` 被多个检出 / 多个 agent 共用，而 **scratch 名不含检出**（仓库相对路径相同 ⇒ 同一个临时目录）。两次全量各撞上一次（同一对 sha 说明撞的时序也一样）；单独跑、成对跑、我自己的受控跑全是绿的。

#### 判定（按 tech lead 要的 ①/② 分叉）

* **① 产品侧（成立）**：产物文件**不是原子写**、一轮烘焙里被整份重写多次，而**导出 op 直接读那个中间文件**；产物目录名只按仓库相对路径取哈希，**跨检出/跨进程会撞同一个目录**。这条能**独立复现**（上面的 poller 与同目标并发两段），不需要整跑。
* **② 测试污染（作为这条红的载体：排除）**：把 full run 会泄漏进子进程的环境变量逐个试过 —— 泄漏的 `FAKE_MMD_BASE/START/END/FPS` + `MMDM_ORACLE_CONFIG`（`tests/test_09_oracle_vertices.py:136-140`、`tests/test_27_collect_semantics.py:220-225` 改了不还原）⇒ 导出仍然 `13560604…`；`MMDM_EXE`（`run_all` 必设）⇒ 仍然 `13560604…`；而 `src/` 里**没有任何一处**读这两个变量（`MMDM_ORACLE_CONFIG` 只被 `scripts/mmd_oracle_collect.py` 与两个测试读，`FAKE_MMD_BASE` 只被假桥读）⇒ 它们到不了烘焙的字节。那个泄漏本身是**另一条**（tech lead 已立票 20），本票不修。
* **不是"环境抖动"**：`test_62` 那条是真窗口的事件流（单独重跑绿、形状是"另一个动作盖住了结论"），`test_63` 这条是上面那条产品缺陷；两者形状不同，没有把它们混成一个。
* **我没有做的**：**没有改** `src/bake/bake_operator.cpp` / `src/gui/app_session.cpp` 的导出路径（那是产品行为，要另开票）。

#### ★ 与票 15 的关系（并列写清 —— 两边证据有冲突，留给 tech lead 仲裁）

收尾时看到 master 上的票 15 更新（`312f3fc` / `986aa23`）已经给"真资产那条红"起过名字，方向与我这条**只部分重合**：

* 票 15 的名字：**烘焙算子为了算哈希去重新打开它刚写出来的产物，打不开**（一次 Windows 共享冲突），GUI 把空的问题渲染成"内部错误" ⇒ **红是"拒绝/内部错误"那一种形态**；修法是"别重开、直接对已有的字节算哈希 + 按路径与 Win32 原因点名"，并要一条**确定性判据**（独占打开产物）。
* 我这条名字：**同一个产物文件在一轮烘焙里被整份重写多次（每轮自洽迭代一次 + final-check 一次），导出 op 读到哪一份就报哪一份、装哪一份** ⇒ **红是"ok=1 但字节是中间态"那一种形态**（`7e2459…` 正是迭代第一轮那份）。两者**不是同一个形态**：一个拒绝、一个成功。
* **冲突点（必须说清）**：票 15 用"**二十四个并发导出写同一个目标路径、零失败**"**否掉了**"并发撞车"这条假设；而我这边**两个**进程写同一个仓库相对目标时，一个 rc=1/无产物、另一个 rc=0（更早那次两边都 rc=1）。两边实验结论对不上，我没有条件在这条票里判谁对，**所以把我这边的原始输出与脚本都留着**（`.dsh/tmp/race_export.py` / `race_control.py` / `race_control.log`），请把两次实验的条件并排看（我这边：同一台机器、同一个 `%TEMP%`、两个进程、同一份"仓库相对目标"字符串）。
* **不管撞车那条成不成立，有一条独立成立的事实**（代码 + 观察都在上面）：**产物文件不是原子写、一轮烘焙里被整份重写多次**。任何**和写者赛跑**的读者（导出 op 自己、测试、别的进程、别的检出）都能读到"看着完整、其实是中间态"的产物；而 `test_63` 判的就是"逐字节相同" ⇒ 这条不原子性本身**该被点名**（票 15 要的"独占打开"判据正好会把它照出来，两者可以并成一条：既不重开、也不让读的人看到中间态）。
* 我**没有**改产品代码 —— 这条红的修法归票 15。

#### 给下一条票的线索（不是本票的交付）

* `src/gui/app_session.cpp` 的 scratch 名加**进程唯一后缀**或改用**绝对路径**的哈希（跨检出不再撞）；
* `src/bake/bake_operator.cpp` 每轮改写产物时走 `<name>.part` + 改名（读的人永远看不到中间态），或让导出 op 在算子返回后核对 `manifest.json` / `final-check` 标记再装产物；
* `test_63` 那条判据本身没问题（它读的就是"算子报的账"与"盘上的字节"）；它只是**第一个**把这条产品缺陷照出来的判据。

### 全量原始输出（两次，尾巴）

```text
$ MSYS_NO_PATHCONV=1 cmd /c "tools\pack.bat" --build-only
PACK_RC=0
[OK] portable build only

$ MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"
第一次：TEST_RC=1  Ran 1592 tests in 1393.541s / FAILED (failures=2)
第二次：TEST_RC=1  Ran 1592 tests in 1362.339s / FAILED (failures=1)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[FAIL] 1592 个用例，1 个失败/出错
[FAIL] tests failed (exit 1)
```

**本票自己的 16 条在两次全量里都绿**（`test_69_strings_point_at_real_things` 的 16 条都 `... ok`）。

### 计数账

* **用例数：1576 → 1592（+16）**。基数 = 开工那一刻的 master（ab033d0）上按同一套发现器（嵌套 suite 摊平）数出来的 **1576**（与 `0d21ddd`（票 12 验收）记的全量 1576 对得上）；本票新增 1 个模块、**16** 条（它自己 `Ran 16 tests`）⇒ 1576 + 16 = **1592**（两次全量实测都是 `Ran 1592`）。既有用例**一条没加、没删、没改**。
* **skip：一条没加** ⇒ 每次都是 `[SKIP-CENSUS] 跳过 0 条` / `0 条：本机所有用例都真的跑了`。
* 改动面 5 个文件；`docs/**` 一个字没动（`git diff -- docs/` 空）；`src/gui/usage_text.*` 一个字没动。

### 没做的 / 如实记

* **同类的另一处死指向我没动**（不在本票交付物表里）：`THIRD_PARTY_NOTICES` 第 529 行说那两份 Qt 许可正文的来源 URL 记在 `licenses/README.md` —— 而**包里没有那一份**（它是仓库文件）；另有 §10.1 那个没有判据核对的 md5。要清它们得开一条允许动 `THIRD_PARTY_NOTICES`、并把包内"指路"一起判的票。
* **新判据复用 `tests/portable_support.py` 的 `package_once()`**（与 `tests/test_06` 同一批前置条件），本机全量 `跳过 0 条`；**没有新增任何 skip 语句或条件**。顺带记一个**既有**的坑（不是本票引入、我没改）：便携构建不在时 `require_portable_build()` 用 `testcase.skipTest(...)` 调在**类**上 ⇒ `TypeError` 而不是 skip（`tests/test_06` 走同一条路）；本仓的既定顺序（先 `pack.bat --build-only` 再 `test.bat`）不会碰到它。
* **我收回第一次的"环境性抖动"判断**：那时只有"单独重跑绿"这一条证据；把产物文件盯住、把代码读完之后，它是上面那条产品缺陷。留档在这份票面里，下一个接手的人不用重新查一遍。
* 我留在 `.dsh/`（**不进仓库**）的现成证据：`t63_harness.py`（干净上下文两轮）、`t63_env_probe.py`（环境变量排除）、`t63_twice.py`（同进程两次导出：a=b=c=`13560604…`，说明导出对会话没有副作用）、`export_poller.py` + `export_poller.log`（产物被重写的三个状态）、`race_export.py` / `race_control.py` / `race_control.log`（并发对照与撞车）、`t63_diff.py` / `t63_diff_detail.py` + `t63-red/`（产物对与逐键 diff）、`asset_poller.py`（真资产没被动过）、`env_scan.py`（`os.environ` 变更清单，就是它把票 20 那两处泄漏翻出来的）。
