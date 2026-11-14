# 10j 报告：冠词规则退休

## 一、一句话

`scripts/lint/source_hygiene.py` 里"新层的名字不许披冠词"那一条，连同只属于它的 `NEXT_LAYERS`、两张棘轮表与三个小函数一起删掉了。脚本本身留住：它还判另外两条——注释里不许出现票号与文档指针、字符串字面量里不许出现 CJK——那两条一行未动。`mise run lint` 的清单一个字没改，因为清单点的是脚本，而它从来没有点过冠词这一条。

## 二、这条规则当年判什么

只扫 `NEXT_LAYERS` 那三片目录（`src/session/`、`src/operators/`、`src/host/`）：

- 文件名以 `the_` 开头，一条 `article-in-file-name`；
- code 里任何 `The` 加一个大写字母开头的标识符，一条 `article-in-a-name`——声明、枚举子、成员、局部一视同仁，注释与字符串里的不算；
- `ARTICLE_NAMES_FROZEN` 与 `ARTICLE_FILES_FROZEN` 两张表是棘轮：披着冠词的名字只许待在表里，表只许变短。两张表今天都是空的。

它判的是名字里那个 the 有没有被证明：迁移期里，只有"程序里只有一份"的东西才配叫 The 某物，否则名字就该直接命那个东西。

## 三、为什么现在不该判

它是**迁移期工具**：影子层还没进产品时，靠这条规则逼新名字先长对。影子层成了产品本身（10g 把目录名回正），被扫的那三片目录不再是"新层"，这条规则的对象就没了——它的射程一直是那三片目录，从来不是全仓，也不是命名这件事。名字现在住在产品里：改它要带版本、要有理由，不由一条 lint 判。留着这条规则，等于把一次搬家的规矩变成永久的命名审查，而后者没有产品理由。

## 四、删了什么

| 删除项 | 原来是什么 |
| --- | --- |
| `NEXT_LAYERS` | 三片"新层"目录，冠词规则唯一的射程 |
| `ARTICLE_NAMES_FROZEN` / `ARTICLE_FILES_FROZEN` | 两张空的棘轮表 |
| `ARTICLE_NAME` | `\bThe[A-Z]\w*` |
| `in_next_layer` / `article_noun` / `article_message` | 只服务冠词的三段 |
| `problems_of` 里的两处判定 | 文件名的 `the_` 前缀、code 里的 `TheXxx` |
| docstring 里讲冠词的话 | 开头一句、讲冠词的一整段（六行）、边界段最后一句 |

3 增 / 50 删，286 行 → 239 行。留下的一个字没改：注释卫生（`MARK`）、CJK 字面量（`CJK` 与 `ALLOWED_FILES`）、`--staged` / `--all` 两个入口、两片目录的下界。

冠词那条确实不在了，另外两条确实还在（同一份实现，喂字符串进去读 `problems_of`）：

| 输入 | 命中 |
| --- | --- |
| `src/session/the_foo.h` + `class TheFoo {};` | 空（改前是两条） |
| `src/host/the_bar.cpp` + `TheBar b;` | 空（改前是两条） |
| `src/x.cpp` + `// ADR 14 says hi` | 一条 comment |
| `src/x.cpp` + `const char* s = "中";` | 一条 cjk-literal |

## 五、没有东西替它

删掉之后**没有东西替它**：没有全仓的命名 lint、没有冠词黑名单、没有别的脚本接手"名字里不许有 the"。这是有意的——产品不再靠 lint 约束命名。

## 六、名字一个没动

`git diff --stat` 只有一个文件；`git diff --stat -- src` 为空。`The*` 的标识符与 `the_` 开头的文件名一个也没改。这一票只退休规则，名字要改得另起一票、带版本、带理由。

## 七、lint 清单前后

- `mise.toml` 的 `[tasks.lint]`：前 = 后，`run = "python scripts/lint/source_hygiene.py --all"`；description 也前 = 后——它本来就只写注释与 CJK 两条，从没写冠词。清单没有"跟着改"的地方：整个脚本不只有冠词这一条判据，所以脚本不退休，目录里也没有空壳可删。
- `scripts/githooks/pre-commit` 里两处"两条源码卫生"仍然成立（注释 + CJK），未改。
- 指向它的说明：`git grep -n 'source_hygiene' -- docs AGENTS.md mise.toml mise-tasks scripts` 余下八行，全在说另外两条规则（`docs/adr/0014-text-is-not-contract.md` 一行、`docs/build/qt-gui.md` 一行、`mise.toml:76`、`pre-commit` 四行）或就是脚本自己的用法行；`冠词` 与 `article` 在这几条路径里零命中（`licenses/Qt-GPL-3.0.txt` 里那个英文 article 不在射程，也不是本仓的话）。也就是说：冠词这条规则的说明只写在它自己的 docstring 里，docstring 删干净，仓里就没有第二处在说一件不存在的事。

## 八、读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run lint` | exit 0 |
| 2 | `mise run build` | exit 0；`build/mmdm.exe` 与 `build/mmdm_gui.exe` 都产出 |
| 3 | `mise run test --tier fast --no-build -j 4` | cases=134 passed=134 failed=0 errored=0 skipped=0（20261114T021914Z-fast-j4） |
| 4 | `mise run test --tier self-test --no-build -j 4` | cases=383 passed=383 failed=0 errored=0 skipped=0（20261114T022712Z-self-test-j4） |
| 5 | `mise run test --tier full -j 4` | cases=196 passed=196 failed=0 errored=0 skipped=0（20261114T024155Z-full-j4；这一档自己建了 `build/portable-build`） |
| 6 | `git grep -n '冠词\|article' -- docs AGENTS.md mise.toml mise-tasks scripts` | 空 |
| 7 | `git diff --stat -- src tests` | 空 |

## 九、改动清单

| 路径 | 改动 |
| --- | --- |
| `scripts/lint/source_hygiene.py` | 3 增 / 50 删：冠词那条判据连同它的常量、两张表与三个函数、docstring 里讲冠词的话 |
| `.scratch/the-session-is-three-values/10j-report.md` | 本文件 |
