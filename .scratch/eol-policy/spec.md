# 行尾政策：被记账的文本必须有确定字节

**Status:** ready-for-agent

## Problem Statement

仓库里有一批守护会**校验文件的 sha256**，其中一部分校验的是**文本文件**；而 `core.autocrlf=true` 来自**系统级** gitconfig（`C:/Program Files/Git/etc/gitconfig`），仓库根**没有** `.gitattributes`。于是同一份内容在不同机器上的**工作树字节不同**——实测 `git ls-files --eol` 在 1244 个受版本控制文件上是：404 个 `i/lf w/crlf attr/`、742 个 `i/lf w/lf attr/-text`、22 个 `i/crlf w/crlf attr/-text`、48 个 `i/-text w/-text attr/-text`、24 个 `i/lf w/lf attr/`、2 个 `i/lf w/mixed attr/`、2 个 `i/-text w/-text`。

后果已经发生过，而且不都是一眼能看见的：

1. **一处活的、脆的 pin**：`scripts/mmd_oracle_collect.py` 在工作树里是 CRLF（46802 B / 822 CRLF）。`tests/test_58_real_mmd_attribution.py:73` 的 `COLLECTOR_SHA256 = 674749c8…` 就是**这串 CRLF 字节**的值（LF 归一化后是 `014f35ed…`）。它今天绿，只是因为这台机器的检出恰好是 CRLF；换 `core.autocrlf=false` 的检出就**无谓变红**。同一枚值还有三个读侧：`tests/test_09_oracle.py:186`、`tests/test_27_collect_semantics.py:260`（现场副本）、`scripts/mmd_oracle_collect.py:373`（采集器自己算自己，写进 `provenance.json`）。
2. **一处静默的产物漂移**：`profiles/stable.json` 是 `i/lf w/crlf`、无 `-text`，它的 sha256 会进 `manifest.json` 的 `physics.profile_sha256`（`tests/test_07_export_abc.py:236` 用的就是真实那一份）⇒ 同一个 bake 在不同检出配置下给出**不同的 manifest**，而没有任何守卫会看见。
3. **一处跨平台隐患**：13 个 `.bat`（12 个在 `tools/`、`tools/saba_harness/build.bat` 一个）在**索引里全是 LF**（`i/lf w/crlf attr/`），工作树是 CRLF 只因为本机全局 `autocrlf=true`；而 `tests/test_11_cli_closure.py:466` 要求它们必须 ASCII + CRLF ⇒ 任何 `autocrlf=false/input` 的机器上会无谓变红。
4. **同一件事有三十多种写法**：`tools/`+`scripts/` 里 13 处、`tests/` 里二十余处各自命名的 `sha256_of` / `sha256_file` / `file_sha256` / `sha256_of_bytes`，于是"这一处该按字节还是按内容判"每次都要**重新隐式决定**。

原先的直觉解法是"写一个公用 sha 工具，文本文件先 CRLF→LF 归一化再校验"。**实测之后这条路被收窄了**：本仓对"文本字节要稳定"的既有答案是 `.gitattributes`（`licenses/.gitattributes` 白纸黑字写着「让检出字节 == blob 字节」，`assets/oracle/`、`third_party/{bullet-2.76,nanoem,alembic,imath}` 同理），而**归一化一个活用户都不剩**——理由见 `## Solution` 与 `## 机制`。

## Solution

**一条政策 + 一份实现 + 一条不变量**：

1. **逐路径的行尾政策**（票 01）：谁被记了字节，就给它一条"确定行尾"的规则；规则住在那棵树**旁边**的 `.gitattributes` 里，与理由注释在一起。**不做仓库根的全局规则**——那会一次动 404 个文件的字节，而逐路径能做到**零迁移**。
2. **唯一一份 raw 实现**（票 02）：`sha256_file` / `sha256_bytes` 只算字节；**不提供归一化入口**（没有调用点 = 没有会失败的路径 = 死代码）。
3. **一条机器判的不变量**（票 03）：**凡是被记账的文本对象，必须落在一条 `eol=` 或 `-text` 规则下**；判据是 `git check-attr text eol` 不许 `unspecified`。
4. **ADR + 词条**：**行尾是接口的一部分**。

## 机制（实测，不是推理）

临时 lab（`git init` + `core.autocrlf=true`，加进去的是 CRLF 文件；复现命令见票 01 的 Comments）：

| 属性 | blob 里是什么 | 换个平台（`autocrlf=false`）检出 |
|---|---|---|
| 无属性 | LF | **CRLF**（Windows）/ LF（Linux）← 平台相关 |
| `-text` | **你给什么就是什么** | 同 blob |
| `text eol=crlf` | LF | **恒 CRLF** |
| `text eol=lf` | LF（CRLF 输入被归一化） | **恒 LF** |

两条因此被钉死的结论：

- **`-text` 不能用来"钉 CRLF"**：它保的是 **blob**。`scripts/mmd_oracle_collect.py` 的 blob 是 LF，给它加 `-text` 的结果是**工作树变成 LF** ⇒ `COLLECTOR_SHA256` 当场断，正好与目标相反。要"工作树恒 CRLF 且不动历史"，正确拼法是 `text eol=crlf`。
- 要"仓库里的数据永远是 LF、而检出也确定"，正确拼法是 `text eol=lf`：它同时给出 git 的**归一化保证**（谁写的 CRLF 都在 `git add` 时变 LF），堵掉 `-text` 下"生产者写什么就存什么"的缺陷。**退回默认 autocrlf 是降级**——Windows 检出会变 CRLF，那批记账值要么重记（然后只在 Windows 成立）、要么全改成正则归一口径，连两处"逐字节"站点比较都要降级成"只在同平台可比"。

## Implementation Decisions

### 规则表（逐路径）

| 路径 | 规则 | 为什么 |
|---|---|---|
| `*.bat`（13 份） | `text eol=crlf` | 索引里全是 LF；`tests/test_11_cli_closure.py:466` 要求 CRLF ⇒ 现在只靠本机全局 autocrlf |
| `scripts/mmd_oracle_collect.py` | `text eol=crlf` | 被 4 处钉住（`test_58` / `test_09` / `test_27` / 采集器自己算自己） |
| `profiles/stable.json` | `text eol=crlf` | 它的 sha 进 `manifest.json` 的 `physics.profile_sha256` |
| `assets/oracle/**` | `text eol=lf` | 替换现 `*.jsonl -text` / `*.json -text` / `*.md -text` |
| `licenses/**` | `text eol=lf` | 替换现 `* -text` |
| `assets/fixtures/{manifest.json,README.md}` | `text eol=lf` | 替换现两条 `-text` |
| `tools/saba_harness/**` | `text eol=crlf` | 8 份配方要被"部署副本 == 仓库"逐字节比 |
| `third_party/{bullet-2.76,nanoem,alembic,imath}/**` | `-text`（保持） | blob 必须等于上游字节（实测 bullet 的 blob 是 CRLF，要与官方 tarball 逐字节比） |
| 二进制（`*.pmx` / `*.vmd` 等） | `binary`（保持） | — |
| 其余源码/文档 | 不动 | 没有任何守卫记它们的 sha |

### 零迁移是验收条件，不是希望

在 lab 里把本仓今天的四种真实组合照搬（`i/lf w/crlf` / `i/lf w/lf -text` / `i/crlf w/crlf -text` / `i/lf w/crlf`），换成上面的属性后：`git status --porcelain` **空**、`git add --renormalize .` 之后**仍空**、四种文件的工作树 EOL 与 blob **都没变**；把 `core.autocrlf` 改成 `false` 再检出，**结果一模一样**。⇒ 一次 `.gitattributes` 改动，**不动一个字节的索引**、不动 `provenance.json`、不动任何记账值。

### 公用实现（票 02）

- 新模块（建议 `tools/hashing.py`）只有两个入口：`sha256_file(path)` 与 `sha256_bytes(data)`；**不提供** `text=` 参数或归一化函数。
- 收编 `tools/` + `scripts/` + `tests/` 里那三十余处具名实现（清单在票 02 正文），`tools/verify_saba_harness.py:141` 的 `normalized_sha256` **退休**（8 份配方今天 raw 就 8/8 相等，实测），`recipe_drift` / `tree_hashes` 改比 raw。
- 反分散守卫：扫描 `tools/ tests/ scripts/` 里裸的 `hashlib.sha256(`，只允许出现在新模块与一张**带理由**的豁免表里；**豁免表本身要被判**（条目必须仍存在，陈旧条目判红）。形状照 `tools/check_purged_summaries.py`。

### 不变量守卫（票 03）

- **被记账路径清单** = ①测试里被钉的对象（`assets/oracle/**`、`licenses/*.txt`、`profiles/stable.json`、`scripts/mmd_oracle_collect.py`、`tools/saba_harness/**`）②文档里给读者的**复算配方**指向的路径（"有人会去 `sha256sum <path>`"也算被记账，面就是 `tools/check_purged_summaries.py` 的登记面）。
- 判据：`git check-attr text eol -- <清单里的每条>` 都不许 `unspecified`；清单条目必须仍存在（陈旧判红）。
- ★ **诚实标注局限** ★：新增一口 pin **不会**自动进清单，靠"改 pin 必须同时加清单条目"的文档规则 + 陈旧检查兜底。这是一块**手维护面**，不假装它是自动的。

### 文档

- 新增 ADR：**行尾是接口的一部分**（`docs/adr/0016-line-endings-are-part-of-the-interface.md`；0013–0015 已被便携打包那一轮用掉，见提交 `8f09a25`）。
- `CONTEXT.md` 加词条（词汇表，不是散文）。
- `docs/agents/test-disciplines.md` 加一句：**判字节的检查必须落在有确定行尾规则的路径上**。

## Testing Decisions

**零迁移三证**（票 01 的验收，必须在**当前工作树**上重测，不许引用本 spec 里的数字）：

1. 相关路径的 `git status --porcelain` 为空；
2. `git add --renormalize .` 之后仍为空（**一旦产生 diff 就停下重新测量**，见 Further Notes 的事故）；
3. 在**临时克隆**里 `git config core.autocrlf false` 再检出 ⇒ 各文件 EOL 与规则表一致（bat/采集器/profile/配方恒 CRLF，oracle/licenses 恒 LF）。

**反证（每条先红 → 修好 → 转绿）**

1. 抽掉 `assets/oracle/.gitattributes` 里的 `*.jsonl text eol=lf` ⇒ 票 03 的不变量守卫必须**点名那条路径**变红。
2. 把 `scripts/mmd_oracle_collect.py` 的规则从 `text eol=crlf` 改成 `-text` ⇒ 工作树变 LF ⇒ `COLLECTOR_SHA256` 必须红（证明规则真的在管事）。
3. 在带规则的临时克隆里把 CRLF 写进一份 `*.jsonl` 并 `git add` ⇒ blob 必须**仍然只有 LF**（证明 `eol=lf` 给出的是归一化保证，而不是碰巧）；把规则换成 `-text` 做同一步 ⇒ blob **带 CRLF**（反证那一次必须"红"）。
4. 在 `tools/saba_harness/` 任一配方里改一个**内容**字节 ⇒ `verify_saba_harness` 的 raw 比较必须红（证明退休归一化没把判据变空）。
5. 往 `tools/` 里新增一处裸 `hashlib.sha256(` ⇒ 票 02 的反分散守卫必须红；再删掉豁免表里一条所指向的实现 ⇒ 陈旧检查必须红。

**手套核对**：`git check-attr text eol -- <每条>` 的原始输出必须与规则表逐条一致（三条原始输出：改前 → 改后 → 反证）。

**跳过**：本政策不新增 skip 路径；skip 基线仍为 0。

## Out of Scope

- 不做仓库级 `* text=auto` / `* -text`（会一次动 404 个文件的字节）。
- 不把 `assets/oracle/**` 退回默认 autocrlf（会让记账值与两处逐字节比较变成平台相关）。
- 不给 `.py` / `.jsonl` 上 `-text`。
- 不引入"归一化哈希"入口（无活用户）。
- 不动 22 个 `i/crlf` 的 vendored 文件与 48 个 `i/-text` 的二进制文件。

## Further Notes

- **普查结论（2026-09-30：逐点读代码 + 把仓库里 151 个 64 位常量与每个文本文件的 raw/LF 两种 sha 对了一遍）**：**唯一一处既活又脆的文本 pin 是 `COLLECTOR_SHA256`**；其余文本 pin 都落在 `-text` 保护下（`assets/oracle/status.json` 里 36 条 sha 值 / 30 条不同，`licenses/*.txt` 两条）。
- `tools/saba_harness/` 8 份配方 vs `.dsh/vendor/saba-harness/` 的部署副本：**今天 raw 8/8 相等**（`saba_dump.cpp` 12419 B/313 CRLF、`build.bat` 2905 B/65 CRLF、`fidelity.py` 6350 B/115 CRLF…）。⇒ 退休归一化**连重新部署都不需要**；要重新部署（`--fetch`）时该比较也必须仍然绿。
- `profiles/stable.json`：2446 B / 41 CRLF，`i/lf w/crlf`、无 `-text`。
- 历史转抄 4 处与死代码 `tests/test_31_fold_boundary.py:101` 见票 04；跨平台产物一致见票 05（**本票不开工**）。
- 报告口径：本轮的"证据"是**测出来的**（lab 的 `git ls-files --eol` 与字节数、两条反证的原始输出）。`docs/agents/test-disciplines.md` 的硬规矩照旧：正控 + 反证，自证不算证据。