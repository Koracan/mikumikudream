# 01: 先落决定记录与词汇，再动代码

**What to build:** 一条决定记录，说清装配交出的是身份 + 共享的资产几何 + 自有的顶点流，而不是整份字节；并把两份词汇表里"那一批字节"改成这个意思；决定记录的索引加一行。这一票不改变任何产物。

**为什么它是真事：** 后面九张票都要引用"这一批字节"这个词。词不先定，每张票会各造一个说法，而这个词正好是身份与摘要分工的落脚点（身份回答"是不是同一份"，摘要只在被点名时算）。

**Blocked by:** 无（可以立刻开始）

**Status:** done

- [x] 决定记录写完：为什么不再是整份字节、代价（生命周期与失效要靠身份显式管）与它换来的东西，三者都在。
- [x] 词汇表两处改义：渲染那一份里"以这一批字节的身份"那句话，验证那一份里"要上传的那批字节"那一条；改完仓库里再没有"装配交出一整份字节"的说法。
- [x] 决定记录的索引加一行，一句话讲中心思想。
- [x] 反证：把两份词汇表里新写的那句话删掉，判据或人工核对必须能发现"这个词现在没有出处"（写清你是怎么发现的，别只说"我看见了"）。

## Report

### 改了什么（逐个文件）

- `docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md`（新）：决定记录。一条里三样都有——「为什么不再是整份字节」一节（a）、「代价」一节（b：生命周期与失效从此靠身份显式管，不再靠"记得别改它"这条约定）、「换来的东西」一节（c：一拍只为变了的东西付钱）。它点名自己取代的两处旧说法：ADR-0044 里"那一批字节"指整份字节那一句、ADR-0017 第 5 条"要上传的那批字节"那一句。
- `docs/adr/summary.md`：索引加一行（0047），一句话，无粗体。
- `docs/glossary/rendering.md`：新一节「装配与那一批字节」，三条词条——**那一批字节**（定义住在这里）、**顶点流**、**资产几何**；渲染器那一条里"那一批字节"改指新的那一条；材质段那一条的"装配为每个实例产出一份"改成"装配把它放进**资产几何**"（留着就会与"资产几何每个资产版本一份、实例共享"自相矛盾）。
- `docs/glossary/verification.md`：摘要算子那一条加一句"视口那一批就是**那一批字节**（在渲染那一份的那一条）"。按"一个词只住在一份里"，这一份按名字引用，不复述定义。
- 本票：状态、四条勾选、这一节。

### 反证（人工交叉核对，不是一条用例）

判据不许读 docs/ 的文本（ADR-0018），所以这一条是手动核对。核对问的是一件事：**这个词现在有没有出处**——它的定义在不在、每一处用到它的地方解不解得到它。命令（一条，正控 / 反证 / 修好各跑一次）：

```
d=$(git grep -n -F '**那一批字节 (Batch Bytes)**:' -- docs/glossary/ | wc -l); m=$(git grep -n -F '这一批自有的**顶点流**，加上它指向的**资产几何**' -- docs | wc -l); u=$(git grep -n -F '那一批字节' -- docs | wc -l); if [ "$d" -eq 1 ] && [ "$m" -eq 1 ] && [ "$u" -ge 1 ]; then echo "GREEN 定义 $d 处 / 新含义 $m 处 / docs 里出现 $u 处"; else echo "RED 那个词现在没有出处（定义 $d 处 / 新含义 $m 处 / docs 里出现 $u 处）"; fi
```

红——把两份词汇表里新写的那两句删掉之后（渲染那一份的定义句、验证那一份的指路句）：

```
RED 那个词现在没有出处（定义 1 处 / 新含义 0 处 / docs 里出现 8 处）
```

修好——从快照把那两句原样还原（还原后工作区与暂存区逐字相同）：

```
GREEN 定义 1 处 / 新含义 1 处 / docs 里出现 9 处
```

我是怎么发现的：不是"我看见了"，是三步。① `git grep -n -F '那一批字节' -- docs` 把这个词在 docs 上的每一处列出来（9 处）；② 对每一处问"它解得到哪一条定义"——docs/glossary/rendering.md 第 7 行那一条是唯一的定义，验证那一份明确写了"在渲染那一份的那一条"，其余各处用的都是同一个词；③ 把定义句删掉再跑同一条命令，"新含义"从 1 变 0，而出现处还有 8 处 ⇒ 这个词没有出处，命令点着这件事说。

docs 上每一处出现（grep 原始输出）：

```
docs/adr/0044-renderers-one-display-declaration-two-members.md:21:- **两个渲染器都不碰视口控件**：不上传、不改上传账本、不改那一批字节的身份。
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:9:这一条取代的旧说法有两处：ADR-0044 里"那一批字节"指装配交出的一整份字节（"不改那一批字节的身份"那一句），以及 ADR-0017 第 5 条"要上传的那批字节"那一句的旧解。词的新解住在词汇表渲染那一份的那一条。
docs/agents/test-disciplines.md:25:- **现场**：先问「它读的是哪一份现场」；……这条要落到判据的形状上：判据必须显式声明它读的是哪一份现场（哪一份预览、哪一次运行的那一批字节），缺省值不参与判据。
docs/glossary/operator-layer.md:15:它**不再**独吞"把会话状态翻译成可显示"这件事：视口那一批字节的装配住会话库，把一帧画成像素住**渲染器**（两个成员，见那一条）——那一半**不是会话的一部分**，也不是界面层的私产。
docs/glossary/rendering.md:3:把一帧已装配好的几何画成像素的那一族，装配交给视口的那一批字节，以及「这一帧该用哪台相机」的两种答案。
docs/glossary/rendering.md:5:## 装配与那一批字节
docs/glossary/rendering.md:7:**那一批字节 (Batch Bytes)**:
docs/glossary/rendering.md:24:两者读同一份**显示选项**、交同一个 PNG 编码，并且都**不碰视口控件**（不上传、不改**那一批字节**的身份：那一份由两个渲染器共读，谁也不写它）。
docs/glossary/verification.md:69:视口那一批就是**那一批字节**（在渲染那一份的那一条）。
```

一处一处怎么解得到：

- docs/glossary/rendering.md:7 是定义；同文件 3 / 5 / 24 是它自己那一条的引用。
- docs/glossary/verification.md:69 明确指路到渲染那一份的那一条。
- docs/glossary/operator-layer.md:15 说的是"视口那一批字节的装配住会话库"——装配仍然住在会话库，装配交出的仍然是视口那一批；这句在新解下仍然成立。
- docs/adr/0044:21 是历史记录，不改；它那句"不改那一批字节的身份"在新解下照样成立（两个渲染器只读那一批）。
- docs/adr/0047:9 点名它取代的旧说法，并把新解指回词汇表。
- docs/agents/test-disciplines.md:25 是"哪一次运行的那一批字节"这样的泛说，不是这个词条（那一行在本票的边界之外，不改）。

### "装配交出一整份字节"这句话没了

grep（`git grep -n -E '整份字节|一整份字节|整份几何|整份装配' -- . ':!src'`，扫全仓但排除 src/：判据不许读源码文本，ADR-0045）在 docs 上的每一处命中：

```
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:5:装配此前交出的是一整份字节：索引流、材质段与顶点流打包成一件东西交给视口，每拍一份……
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:7:这一版把装配的产物拆成三样：身份、共享的资产几何、自有的顶点流。装配交出的不再是整份字节。
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:9:这一条取代的旧说法有两处：ADR-0044 里"那一批字节"指装配交出的一整份字节……
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:13:- **装配交出三样，不是一整份字节。** ……
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:19:## 为什么不再是整份字节
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:21:装配交出一整份字节，是因为它的产物只有一种形状：……
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:28:- **一处字节分成两个去处。** ……"整份字节"那套抄法不再成立。
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:30:- **"装配交出一整份字节"这句话从此是错的**，不是过时。
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:36:- **交接不再复制整份几何。** ……
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:41:- **装配仍交出一整份字节**（只把顶点流原地覆写）：……（被否决的那一条）
docs/adr/0047-the-assembly-hands-over-identity-and-shared-asset-geometry.md:44:- **给视口一份可写的共享几何**：……"谁都能改的一整份字节"……
docs/adr/summary.md:51:- [0047 装配交出的是身份、共享的资产几何与自有的顶点流](……)：装配交出的不再是整份字节，……
docs/glossary/rendering.md:9:……装配交出的不再是整份字节（见 ADR-0047）。
docs/glossary/rendering.md:10:_Avoid_: 装配产物、几何副本（那是"一整份字节"的说法，已废）
```

每一处都是"不再是"或者历史 / 被否决的说法；没有一处还在断言装配交出一整份字节。仓里其余命中在过程记录目录（规格、本票面、几张已关的票）下，那里的"整份字节"另有它意（"旧号在整份字节里一个都不许出现"那一族，讲的是 api-json 那一整份文本），不是发布的词汇面。

### 验收

- `git diff --name-only main...HEAD`：只有 `docs/adr/0047-*.md`、`docs/adr/summary.md`、`docs/glossary/rendering.md`、`docs/glossary/verification.md` 与本票。
- 三样（a / b / c）都在 ADR-0047 里：见上面「改了什么」一节点名的三节。
- 索引只加一行，一句话，无粗体，与既有 46 行同一写法。
- 反证在上面（红 → 修好 → 绿，三次原始输出都在）。
- 没跑整档：这一票不碰任何产物，而判据不许读 docs/ 的文本（ADR-0018），没有一条判据能判它；`mise run test` 在 `--no-build` 下仍然先要 `build/mmdm.exe`（本树里没有），跑它就得先建一份产品。整档留给合并后的集成检查。

### 我够不着的文件 / 想改的（没有动）

- `GLOSSARY-MAP.md`：渲染那一行现在写"渲染器与显示声明、渲染帧，以及两台相机"，渲染那一份多了一节装配与那一批字节。这张表我不在边界内，没有改；那一行可以加半句"以及装配交给视口的那一批字节"（或者把新词条挪进场景那一份，这要 tech lead 拍板：渲染那一份现在同时住着"装配交出什么"和"怎么画"两件事）。
- `docs/glossary/operator-layer.md:15`：仍然成立（装配还是住在会话库），不必改。
- `docs/glossary/format-distribution.md:51` 与 `docs/adr/0017.md:19`：那句"要上传的那批字节"按名字解得到新的那一条，仍然成立；但**字节口径变了**——现在这一批是顶点流加资产几何两半，那一处 sha256 覆盖哪两半，是 03 那张票要定的事。
- `benchmarks/in_process_command_cost.py:73` 的注释写着"装配整批字节 + 两遍哈希"：在新解下这句已经不准确（装配不再交出一整批），那是产品侧文件，本票没有动；请 03 那张票连同它一起改。
- `docs/adr/0044` 与 `docs/adr/0017`：历史记录，不重写；新 ADR 点名自己取代的是哪一句。
