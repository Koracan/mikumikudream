# 行尾是接口的一部分：被记账的字节必须落在一条确定行尾的规则上

仓库里有一批守护按 **sha256（字节）** 校验**文本文件**，而仓库根没有 `.gitattributes` —— `core.autocrlf=true` 来自**系统级** gitconfig，
于是同一份内容在不同机器上的**工作树字节不同**（实测：临时克隆里 1282 个受控文件中，**448 个**的工作树行尾随 `core.autocrlf` 变，
全部是**没有属性规则**的文本文件）。后果不都是纸面上的：`scripts/mmd_oracle_collect.py` 的字节就是它的**版本身份**（入库 provenance 的
`collector_sha256` 记的是**在跑的那份副本**的字节；2026-09-30 收编进唯一实现之后那条记录定格成历史值），
换一种检出配置，同一份脚本的「身份」就不可复算；
`profiles/stable.json` 的 sha256 进 `manifest.json` 的 `physics.profile_sha256`，于是同一个 bake 在不同检出配置下给出**不同的 manifest**，
而没有任何守卫会看见。

**决定**：**谁被记了字节，就给谁一条"确定行尾"的规则**；规则住在那棵树**旁边**的 `.gitattributes` 里（与理由注释在一起），
**不做仓库根通配**（那会一次动几百个文件的字节）。两种拼法，各有各的适用面：

* `text eol=lf` / `text eol=crlf`：blob 里恒为 LF（`git add` 时归一化），**检出**恒为指定行尾；
* `-text` / `binary`：检出字节 == blob 字节（blob 里是什么就永远是那个），vendored 上游与二进制走这条。

## 机制（实测，不是推理）

临时 lab（`git init` + `core.autocrlf=true`，加进去的都是 CRLF 文件）：

| 属性 | blob 里是什么 | 换个平台检出（`core.autocrlf=false`） |
|---|---|---|
| 无属性 | LF | **CRLF**（Windows）/ LF（Linux）← 平台相关 |
| `-text` | **你给什么就是什么** | 同 blob |
| `text eol=crlf` | LF | **恒 CRLF** |
| `text eol=lf` | LF（CRLF 输入被归一化） | **恒 LF** |

两条因此被钉死的结论：

* ★ **`-text` 不能用来"钉 CRLF"** ★：它保的是 **blob**。采集器的 blob 是 LF，给它 `-text` 的结果是**工作树变 LF**
  ⇒ 受控反证实测：`COLLECTOR_SHA256` 那条用例红（`014f35ed…` vs pin 的 `674749c8…`）—— 正好与目标相反。
  要"工作树恒 CRLF 且不动历史"，正确拼法是 `text eol=crlf`。
* ★ **`text eol=lf` 比 `-text` 多一条保证** ★：它同时给出 git 的**归一化**（谁写的 CRLF 都在 `git add` 时变 LF），
  堵掉 `-text` 下"生产者写什么就存什么"的缺陷。实测（临时克隆、`assets/oracle/*/oracle.jsonl`）：
  `eol=lf` 下把 CRLF 写进工作树再 `git add` ⇒ blob 仍 **0** 个 CRLF、`git status` 干净；把规则换成 `-text` 做同一步 ⇒ blob 里 **427** 个 CRLF。

## 为什么不用"归一化哈希"

最初的直觉修法是"公用 sha 工具在算之前把文本 CRLF→LF 归一化"。实测之后这条路被收窄成**零调用点**：本仓对"文本字节要稳定"的
既有答案就是 `.gitattributes`（`licenses/` 与 `third_party/**` 的规则注释里白纸黑字写着"让检出字节 == blob 字节"），
而归一化会把**唯一一处既活又脆的文本 pin**（采集器身份）从"字节"降级成"内容"—— 那恰恰是 `provenance.json` 想说的话
（"这份真值是哪一份采集器产生的"）。所以唯一的摘要实现（`tools/hashing.py`）**只算字节、不提供归一化入口**：
没有调用点的归一化就是死代码，而"没有会失败的路径"的检查与不存在的检查等价（`docs/agents/test-disciplines.md` §1）。

## 逐路径的规则表

| 路径 | 规则 | 为什么 |
|---|---|---|
| `tools/*.bat`（13 份） | `text eol=crlf` | 索引里全是 LF，而 `tests/test_11_cli_closure.py` 要求 CRLF：今天只靠本机全局 autocrlf |
| `scripts/mmd_oracle_collect.py` | `text eol=crlf` | 字节是采集器的**版本身份**（`collector_sha256` 记的是它在跑的那份副本；记录是历史值、不同步改） |
| `profiles/stable.json` | `text eol=crlf` | 它的 sha 进 `manifest.json` 的 `physics.profile_sha256` |
| `tools/saba_harness/**`（8 份配方） | `text eol=crlf` | 配方与部署副本要"逐字节相等"（`tools/verify_saba_harness.py`） |
| `assets/oracle/**` | `text eol=lf` | 取代原先的 `*.jsonl`/`*.json`/`*.md -text`；README/provenance/status 里的 sha 要能被读者 `sha256sum` 复算 |
| `licenses/**` | `text eol=lf` | 取代原先的 `* -text`；`THIRD_PARTY_NOTICES` 与 `licenses/README.md` 里记的是检出字节 |
| `assets/fixtures/{manifest.json,README.md}` | `text eol=lf` | 取代原先两条 `-text` |
| `third_party/{bullet-2.76,nanoem,alembic,imath}/**` | `-text`（保持） | blob 必须等于上游字节（bullet 的 blob 是 CRLF，要与官方 tarball 逐字节比） |
| 二进制（`*.pmx` / `*.vmd` 等） | `binary`（保持） | — |
| 其余源码/文档 | 不动 | 没有任何守护记它们的 sha |

## Consequences

* ★ **判"字节"的检查必须落在有确定行尾规则的路径上** ★（判据：`git check-attr text eol -- <path>` 里 `text` 不许 `unspecified`，
  且 `text` 为 `set` 时 `eol` 必须是 `lf`/`crlf`）。守卫与"被记账路径清单"在 `tools/check_recorded_bytes_eol.py`；
  清单是**手维护**的（新增一口 pin 不会自动进清单 —— 这一点在守卫的 docstring 里明写）。
* 改一个**被钉住字节**的文件之前先查它被什么钉着（部署配方 / 入库 provenance），改完把另一边跟上
  （`docs/agents/test-disciplines.md` 的既有条目）。
* **跨平台产物一致今天不做**：CRLF 口径是"确定但平台相关"，要"同一个 bake 在任何平台产出逐字节相同的 `manifest.json`"
  就得把被钉成 CRLF 的那些值**一次性重记**（`.scratch/eol-policy/issues/05-cross-platform-product-agreement.md`，本票不开工）。
* 本次落地是**零迁移**：只加/改规则文件，不动一个字节的 blob（证据见 `.scratch/eol-policy/issues/01-*.md` 的 Comments 与实现轮回报）。

## 已知边界（写清楚，别当没有）

* ★ 一条 git 工具坑（实测）★：`text eol=crlf` 的文件，index 里缓存的**尺寸**有时是 **blob 的字节数**（LF 那个数）；
  此时 `git status` 会把它报成 ` M`，而 `git diff --numstat` 是空的、`git hash-object --path=<path>` 与索引 blob 相同
  ⇒ 那是 **stat 缓存**的假象，**不是**内容改动。修法：`git add --renormalize -- <path>`（blob 不变，只刷新 stat；实测立刻转干净）。
  新检出（`core.autocrlf` 真/假都一样）不会出现它。
* 这条政策只管**文本对象**。二进制与 vendored 上游要么由 `binary`/`-text` 保护，要么由 git 自身的二进制探测（检出 == blob）保证。
* 现有的 `third_party/**` 规则**不动**：那 22 个 `i/crlf` 的 vendored 文件是上游字节，改规则会让 blob 与 tarball 对不上。
