# 01: 逐路径的行尾政策（地基）

**What to build:** 给"被记了字节的文本文件"逐条加上**确定行尾**的 `.gitattributes` 规则（住在那棵树旁边、带理由注释），写 ADR 与 `CONTEXT.md` 词条，并用**零迁移三证**验收。**其余票全部依赖本票。**

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 规则表逐条落地（见 `.scratch/eol-policy/spec.md` 的 `### 规则表`）：`*.bat` / `scripts/mmd_oracle_collect.py` / `profiles/stable.json` 用 `text eol=crlf`；`assets/oracle/**` / `licenses/**` / `assets/fixtures/{manifest.json,README.md}` 用 `text eol=lf`；`tools/saba_harness/**` 用 `text eol=crlf`；`third_party/**` 与二进制保持原样
- [ ] 规则**不做仓库根通配**；每条规则旁边的注释写清"为什么是它"（照 `licenses/.gitattributes` 的写法）
- [ ] 验收一：相关路径的 `git status --porcelain` 为空（改属性不该动一个工作树字节）
- [ ] 验收二：`git add --renormalize .` 之后**仍为空**。★ 一旦产生 diff 就**停下重新测量**——那说明规则选错了，不是"顺手 renormalize 一下" ★
- [ ] 验收三：在**临时克隆**（不在工作树里反复 checkout）里 `git config core.autocrlf false` 再检出 ⇒ EOL 与规则表逐条一致
- [ ] 手套核对：`git check-attr text eol -- <每条路径>` 的原始输出与规则表逐条一致
- [ ] 反证 A：把 `scripts/mmd_oracle_collect.py` 的规则从 `text eol=crlf` 改成 `-text` ⇒ 工作树变 LF ⇒ `python -m unittest tests.test_58_real_mmd_attribution`（或整套）里 `COLLECTOR_SHA256` 那条**必须红**；改回 ⇒ 绿
- [ ] 反证 B：在带 `*.jsonl text eol=lf` 的临时克隆里，把 CRLF 写进一份 `assets/oracle/*/oracle.jsonl` 并 `git add` ⇒ `git cat-file blob :<path>` **不能含 CRLF**；把该行规则换成 `-text` 重做 ⇒ blob **必须含 CRLF**（这一条是 `eol=lf` 相对 `-text` 的**唯一**增量，必须被证明）
- [ ] 反证 C：删掉 `tools/saba_harness/` 的 `text eol=crlf` ⇒ 在 `autocrlf=false` 的临时克隆里 `verify_saba_harness.py` 的配方比较变红（证明这条规则是它在管）
- [ ] ADR：`docs/adr/0016-line-endings-are-part-of-the-interface.md`（0013–0015 已被便携打包那一轮用掉）：记机制表、逐路径政策、**为什么不用归一化哈希**、以及"判字节的检查必须落在有确定行尾规则的路径上"
- [ ] `CONTEXT.md` 加词条（行尾政策 / 被记账字节）
- [ ] `docs/agents/test-disciplines.md` 加一句：判**字节**的检查必须落在有确定行尾规则的路径上；判**内容**的检查要写清它判的是内容
- [ ] 不要提交（用户管理提交）；不要碰便携打包那批未提交改动

## Comments

**复现 lab 的命令（本票的机制表就是这样量出来的）**

`@
L=C:/Users/korac/AppData/Local/Temp/eol-lab
rm -rf "$L"; mkdir -p "$L"; cd "$L"
git init -q . && git config core.autocrlf true && git config user.email a@b && git config user.name a
printf 'noattr.txt text
neg.txt -text
neglf.txt -text
eolcrlf.txt text eol=crlf
eollf.txt text eol=lf
' > .gitattributes
printf 'one
two
' > noattr.txt
printf 'one
two
' > neg.txt
printf 'one
two
'       > neglf.txt
printf 'one
two
' > eolcrlf.txt
printf 'one
two
' > eollf.txt
git add -A && git commit -qm x
git ls-files --eol -- noattr.txt neg.txt neglf.txt eolcrlf.txt eollf.txt
# 清掉再取回 = "另一台机器会看到什么"
rm -f noattr.txt neg.txt neglf.txt eolcrlf.txt eollf.txt && git checkout -- .
git ls-files --eol -- noattr.txt neg.txt neglf.txt eolcrlf.txt eollf.txt
`@

期望（实测）：`noattr` 工作树 CRLF／blob LF；`neg.txt` 两边都 CRLF（`-text` 保 blob）；`neglf.txt` 两边都 LF；`eolcrlf` 工作树 CRLF／blob LF；`eollf` 两边都 LF（CRLF 输入被归一化）。把 `core.autocrlf` 设成 `false` 后重做"清掉再取回"，`eol=crlf`/`eol=lf` 两组**不变**，`noattr` 变 LF——这就是"平台相关"与"确定"的差别。

**零迁移的实测（同一台机器上把本仓今天的四种真实组合照搬）**：`collector.py`（`i/lf w/crlf`）、`oracle.jsonl`（`i/lf w/lf -text`）、`bullet.cpp`（`i/crlf w/crlf -text`）、`prof.json`（`i/lf w/crlf`）；换成新属性后 `git status --porcelain` 空、`git add --renormalize .` 后仍空、四种文件的工作树 EOL 与 blob 都没变；`core.autocrlf=false` 的检出结果一模一样。

**为什么本票是地基**：票 02 退休 `normalized_sha256` 需要 `tools/saba_harness/` 的规则先落地；票 03 要判的正是这张规则表；票 04 标注历史值时要用"政策要求"当理由。

## 实现轮回报（2026-09-30，tech lead 之外的那一轮）

**落地**：逐路径规则表进 git（「tools/.gitattributes」、「scripts/.gitattributes」、「profiles/.gitattributes」三份新增；
「assets/oracle/.gitattributes」、「licenses/.gitattributes」、「assets/fixtures/.gitattributes」三份改写）+ ADR-0016
+ 「CONTEXT.md」两条词条（被记账字节 / 确定行尾）+ 「docs/agents/test-disciplines.md」一条（判字节的检查要落在有规则的
路径上 + 一条 git 工具坑）。

**零迁移三证（本机实测，改前 → 改后）**

① 改属性之后「git status --porcelain」（原始输出）：只有三个**规则文件自己**被改（assets/oracle / assets/fixtures /
   licenses 的 .gitattributes）与三个新增规则文件（??），**没有一个被规则管辖的数据文件**出现改动。

② 「git add --renormalize」之后「git diff --cached --numstat」（原始输出）：

       4	2	assets/fixtures/.gitattributes
       8	5	assets/oracle/.gitattributes
       6	3	licenses/.gitattributes

   —— 只有规则文件自己；规则管辖的那些路径一个字节都没变。「git reset」之后索引与 HEAD 树逐条相同
   （1282 条索引条目 / 1282 条树条目，mode+blob 全同）。

③ 临时克隆里（core.autocrlf 真/假各检出一次）逐文件比「git ls-files --eol」：1282 个受控文件中 837 个工作树行尾相同、
   **448 个不同，全部是没有属性规则的那些**；规则表逐条核对（bat 13 / 采集器 1 / profile 1 / 配方 8 恒 CRLF，
   oracle 54 / licenses 4 / fixtures 两份文本恒 LF）全部符合。

**反证（三条，逐条红→绿）**

A **采集器那条规则承重**：把「scripts/.gitattributes」的规则临时换成「-text」并**按索引强制取回**那一份
   （= 模拟一台 core.autocrlf=false 的机器）⇒ 工作树变 LF、COLLECTOR_SHA256 那条用例**红**
   （014f35ed… vs 674749c8…，点名"入库的 collector_sha256 必须就是仓库里那份采集器"）；改回「text eol=crlf」
   ⇒ 同一用例**绿**。（★ 教训：checkout-index 对"git 认为还最新"的文件**不重写**，必须先删掉再取回 ★）

B **「text eol=lf」相对「-text」的唯一增量**（临时克隆、assets/oracle/*/oracle.jsonl）：eol=lf 下把 CRLF 写进工作树
   再「git add」⇒ blob 里 CRLF **0** 个、「git status」干净；把规则换成 -text 做同一步 ⇒ blob 里 **427** 个 CRLF、
   「git status」报改动。

C **配方那条规则承重**（拿掉 saba_harness/** text eol=crlf、提交、只删那 8 份配方再取回）：core.autocrlf=false
   的检出里配方变 LF ⇒ 「tools/verify_saba_harness.py」的**逐字节**比较**红**（点名 7 份；build.bat 因为「*.bat」
   那条规则仍是 CRLF，所以没红 —— 顺带证明了 .bat 那条规则也在承重）；规则放回 ⇒ **绿**。
   ★ 两个坑（都在这一轮踩过）★：把规则拿掉之后**不许**「git add -A」（那会把工作树的 CRLF 重新写进 blob，
   于是"规则没了但检出还是 CRLF"，反证变成空转）；这份 clone 必须同步**当前**的 tools/（旧版
   verify_saba_harness.py 走归一化比较，天然是绿的）。
