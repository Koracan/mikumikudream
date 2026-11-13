# 11f 报告：删除之后留下的四笔小账

分支 `stageii/11f-the-four-small-debts`，基线 `9a1801a9`，代码终态 `246e9532`（这份报告是它之后的一条 scratch 提交，HEAD）。

| 提交 | 内容 | 体量 |
| --- | --- | --- |
| `246e9532` | 第 1 条：那一条产品拒绝理由不再点一份死文件 | 1 file, +1/−2 |
| 本报告 | `.scratch/` 下这一份 `.md` | 1 file |

## 零、四笔账的结论

| # | 账 | 结论 | 动代码 |
| --- | --- | --- | --- |
| 1 | 一行活代码印着死路径 | 改了那一句（只说这件事由 `document_is_finite()` 判，不点文件） | 1 file, +1/−2 |
| 2 | `take_all_into` 的模板换回具体类型 | **不需要动**：11c 把容器 `TheEditsThisCall` 与这个模板一起删了，"具体类型"这句话已经无处可落 | 0 |
| 3 | grep 射程从 `-- src` 扩到五片目录 | 四处扫法全空；**不写成判据**（理由见第三节，spec 已裁决过） | 0 |
| 4 | `text_spelling` 不是唯一一份 | 8 处逐处判完，**一处都不删**：6 处本地实现里 4 处是"同一件事的第二份但字节不同"、1 处依赖方向反了、1 处是另一件产物 | 0 |

第 2、3、4 条没有代码提交，不是漏了，是判据"不制造第三样东西"的另一面：这三笔的结论都是"不改"，硬造三条空提交只会把"改了什么"这句唯一可读的信息抹掉。逐条证据在第二、三、四节，判据读数在第五节。

## 一、第 1 条：那一句拒绝理由（单独一条提交）

### 改了什么

`src/operators_next/project_file_json.cpp:274` 的 `finite_or_fail` 把两个字符串字面量合成一个，句子从"点文件"变成"点这件事"：

```diff
             " silently turn it into 0 (the domain is every floating point field that document_is_finite()"
-            " in src/session/project_file_json.cpp checks)";
+            " silently turn it into 0 (the domain is every floating point field that document_is_finite() checks)";
```

为什么这样改而不是换成新路径：那句指针要回答的是"哪些字段在这一条上"，而回答它的**是同一份文件里第 340 行的 `document_is_finite()`**。名字能 grep 到，路径只会再烂一次——11c 这一轮烂的正是"路径"。所以句子里留函数名、不留路径。

### 改前那一句（原文）

复现：一个脚本把 `viewport.camera_aspect` 写成非有限值（`open_session camera_aspect=1e400` 走 `param_number` → `strtod` 溢出成 Inf，这条路没有有限性闸门），再 `save_project`：

```python
import mmdm
mmdm.invoke_operator('open_session', camera_aspect='1e400')
mmdm.invoke_operator('save_project', path='build/tmp/11f/out.mmdproj')
```

```
[FAIL] saving project 'build/tmp/11f/out.mmdproj' failed:[FAIL] project: writing the project file failed:the field 'viewport.camera_aspect' is not a finite float (NaN/Inf): JSON cannot hold it, so the project file would rather not write it than silently turn it into 0 (the domain is every floating point field that document_is_finite() in src/session/project_file_json.cpp checks) (nothing at all was touched before the write: the project file is written in one go)
```

### 改后那一句（原文）

```
[FAIL] saving project 'build/tmp/11f/out.mmdproj' failed:[FAIL] project: writing the project file failed:the field 'viewport.camera_aspect' is not a finite float (NaN/Inf): JSON cannot hold it, so the project file would rather not write it than silently turn it into 0 (the domain is every floating point field that document_is_finite() checks) (nothing at all was touched before the write: the project file is written in one go)
```

差的是 ` in src/session/project_file_json.cpp` 这 37 个字节，句子的其余部分逐字相同。

### 这条死路径在全树只有这一处

```
git grep -nE 'src/(session|operators|render)/' -- . ':!.scratch'
```

改前只有这一行（`src/operators_next/project_file_json.cpp:282`），改后空。`scripts/lint/source_hygiene.py:49` 的 `NEXT_LAYERS` 命中的是 `src/session_next/` 这类新家，不是死路径。

## 二、第 2 条：模板换回具体类型——已经无处可换

票面写"那个模板现在是按构造认元素（11e 的退让），该换回具体类型"。11c 的 `84825389` 把容器与模板**一起**删了，原因在 11c 报告第一节第 4 条：`TheEditsThisCall` 的读者只剩旧层两个文件。

```
$ git show 84825389 -- src/eval/motion_edit.h | grep -E '^-.*(take_all_into|TheEditsThisCall|struct TheEdits)'
-struct TheEditsThisCall {
-    template <class Edit> void take_all_into(std::vector<Edit> &target) {
-    TheEditsThisCall the_edit;
-    TheEditsThisCall the_edit;
-    TheEditsThisCall the_edit;
```

```
$ git grep -n 'take_all_into\|TheEditsThisCall\|TheEditThisCall' 9a1801a9 -- src ; echo rc=$?
rc=1
$ git grep -n 'take_all_into\|TheEditsThisCall\|TheEditThisCall' -- src ; echo rc=$?
rc=1
```

两行说明：`9a1801a9` 是本票的基线，那里 `src/` 里已经一个都不剩（只在本票之前的 `.scratch` 报告里被引用），`src/eval/motion_edit.h` 今天 141 行、是**读**的那一半。

"合同写进类型"这条要求在这一笔上是用更强的形式满足的：不是把一个模板换成具体类型，而是**那个类型连它的唯一读者一起不存在了**——没有任何地方还能传错一个元素型。若硬要"换回具体类型"，唯一做得到的事是把它连同 `TheEdits` 一起复活，那是反向行使本票。所以第 2 条**没有提交**。

## 三、第 3 条：宽射程的 grep 跑了一遍，四处全空；不写成判据

票面给的命令（射程 `src tests tools scripts benchmarks`），以及我顺手加宽的三条：

```
$ git grep -n '#include "session/\|#include "operators/\|#include "render/' -- src tests tools scripts benchmarks ; echo rc=$?
rc=1
$ git grep -nE '#include [<"](session|operators|render)/' -- . ':!.scratch' ; echo rc=$?
rc=1
$ git grep -nE 'src/(session|operators|render)/' -- . ':!.scratch' ; echo rc=$?
rc=1
$ git grep -n 'mmdm_operators\b\|mmdm_session\b\|mmdm_render\b' -- '*/CMakeLists.txt' CMakeLists.txt cmake ; echo rc=$?
rc=1
```

四条扫法在改动前的那棵树（`9a1801a9`）上也重跑过：只有第三条命中一行，正是第一笔里那一句；另外三条改前改后都是空。

```
$ git grep -nE 'src/(session|operators|render)/' 9a1801a9 -- . ':!.scratch'
9a1801a9:src/operators_next/project_file_json.cpp:282:            " in src/session/project_file_json.cpp checks)";
```

（`tests/probes/probe.h` 那一行已被 11c 的 `3973157f` 删掉，所以四条扫法今天都不再看得见它；这正是 11c 判据 2 当初漏掉它的原因——射程没照到 `tests/`。）

### 要不要写成一条判据：不写

三条理由，前两条是 spec 已经裁决过的，不是我现编：

1. `spec.md:85`「这一轮不新增判据」。
2. `spec.md:80`「判据不读源码文本」。这条 grep 读的正是源码文本——它自己就违反了这一条。
3. 更根本的一条：`#include "session/frame_cells.h"` 这种边**编译器本来就会抓**，而且抓得更硬——11c 就是 `mise run build` 当场红在 `probe_the_fold.cpp` 上抓到的。grep 只能提前一个构建的时间，抓不到编译器抓不到的东西（比如一行也没人 include 的死头）。把它升级成判据，等于用一个更弱的检查替换一个更强的检查，还多一处要维护的源码文本模式。

所以这条 grep 的归宿是**这条读数**与这一段命令本身：下一次收尾的人复制这四行就能重跑，不需要一条会漂的规则。

## 四、第 4 条：`text_spelling` 的 8 处，逐处判

判据的口径（票面）：**同一件事的第二份** → 删掉、用 `io/text_spelling`；**不同产物的不同拼法** → 留、写清为什么不同。硬约束补了一句：不许为了统一去改产品文本。

`io/text_spelling` 这一份是：数是 `%.9g`，向量是 `a, b, c`（逗号带空格、**不带**括号），名字带单引号。

八处（`git grep -n 'vec3_text\|float_text\|number_text\|vec4_text\|bool_text' -- src`，按 11c 报告的口径）与结论：

| # | 位置 | 是什么 | 结论 |
| --- | --- | --- | --- |
| 1 | `src/io/text_spelling.h:11-13` | 本尊的声明 | 不是副本 |
| 2 | `src/io/text_spelling.cpp:8,14,18` | 本尊的定义 | 不是副本 |
| 3 | `src/core/instance_transform.cpp:27,33` | `number_text`=`%g`、`vec3_text`=`(a, b, c)` | 留：依赖方向反了 |
| 4 | `src/operators_next/camera_family.cpp:29` | `vec3_text`=`a,b,c`（`json::number`） | 留：同一件事的第二份，字节不同 |
| 5 | `src/session_next/gizmo.cpp:19` | `float_text`=`json::number` 的一行别名 | 留：同一件事的第二份，只在非有限值上不同 |
| 6 | `src/session_next/gizmo.cpp:83` | `vec3_text`=`(a, b, c)` | 留：括号在这一份里头 |
| 7 | `src/session_next/selection.cpp:20` | `float_text`=`json::number` 的一行别名 | 留：同一件事的第二份，非有限值可达且已实测 |
| 8 | `src/session_next/undo.cpp:13,15,19,45` | `number_text`/`vec3_text`/`vec4_text`/`bool_text` | 留：另一件产物（撤销那一格的记录语法） |

### 3 `core/instance_transform.cpp`：留，因为 io 在它上面

```
$ grep target_link_libraries src/io/CMakeLists.txt
target_link_libraries(mmdm_io PUBLIC mmdm_core nanoem)
```

`mmdm_io` 链 `mmdm_core`（PUBLIC），`mmdm_core` 没有链接行。core include `io/text_spelling.h` 就是把依赖边倒过来，`mmdm_core` 会依赖一个依赖它的库。所以"删掉它、用 `io/text_spelling`"这条路在**这一层根本不存在**——这不是判断口味，是构建图的形状。

顺带记一笔，免得下一个人把它当成"还有人在读"：这一份的 `vec3_text` 今天只剩一个活读者 `scale_refusal`，而 `scale_refusal` 只被 `instance_transform_parse` 调，`instance_transform_parse` 全仓零调用（`--instance_transform` 那族命令行文本随旧层一起没了）。`instance_transform_text` 同样零读者。也就是说这一节的两份拼法今天**一句话都不进产品**；要不要删这一族属于"死格"那一类票，不属于本票。

拼法本身也不同：`%g`（6 位有效数字）对 `%.9g`。`0.85f` 在这一份里印 `0.85`，在 io 那一份里印 `0.850000024`；`1234567` 在这印 `1.23457e+06`、在那印 `1234567`。括号也在里侧，io 那一份不带括号。

### 4 `operators_next/camera_family.cpp`：留，换了就是改产品句子

这是"同一件事的第二份"没错——它拼的也是给人看的向量——但字节不同：这一份用 `json::number` 以 `,` 相连、**不带空格**，而句子的括号由调用点自己写。

实测（同一枚 exe，改动前）：

```
[OK] camera_set_key: frame 0 added one camera key (look_at (0,1,0), angle (0,0,0), distance 10, field of view 30 whole degree(s), perspective on); ...
```

换成 `io::vec3_text` 之后这一句会是 `look_at (0, 1, 0), angle (0, 0, 0)`——同一句产品话，两个字节不同的版本。按本票的硬约束（不许为了统一改产品文本），留。

### 5、6 `session_next/gizmo.cpp`：留，括号与"0"

- `vec3_text`（第 83 行）把括号写在**自己里头**：调用点是 `"the handle axis " + vec3_text(axis)`。`io::vec3_text` 不带括号，换过去每一句都得在外面补一个——那就不是"用同一份"，而是"用同一份再各补各的括号"。
- `float_text`（第 19 行）就是 `json::number` 的一行别名。同一份文件的产品面本身就是 JSON（`gizmo_hit_json` 里 `json::number(hit.px)`……），那一份拼法是 `%.9g` 加一条 json 的规矩：`src/io/json_writer.h:10` 写着"JSON 不允许 nan/inf：非有限值写 0"。对有限值，它和 `io::number_text` 逐字节相同；对非有限值，它答 `0`、io 答 `nan`/`inf`。要把这两个名字消掉，得先裁一件事：手柄机那几句拒绝里，非有限值应该印什么。那不是拼法问题。

### 7 `session_next/selection.cpp`：留，非有限值这条路是通的，而且我跑通了

`float_text` 也是 `json::number` 的别名。它的两个调用点都在拒绝句子里，其中 `pick` 那条的入参直接来自脚本：

```
$ ./build/mmdm.exe python ...   # mmdm.invoke_operator('pick', model='#1', x='nan', y='0')
[OK] pick: pixel (0, 0) of a 1280x800 viewport on frame 0 of model 0 (identity #1, ...)
```

`--x nan` 经 `param_number`（`strtod`）进来，没有有限性闸门，于是这一句拒绝把 NaN 印成 `0`——换成 `io::number_text` 会印 `pixel (nan, 0)`。这是产品文本变了，而且变的正是"输入到底是什么"这句最该说实话的地方。留，并把这件事记成下面第六节的一块牌子。

### 8 `session_next/undo.cpp`：留，它是另一件产物

这一份拼的是**撤销那一格的记录**，不是答案句子：

```
entry[label='one',deltas=1,delta[kind=bone_key,model=0,bone='...',frame=0,track_created=1,had_key=1,has_key=1,
  before={frame=0,tr=(0.85,0,0),rot=(0,0,0,1),ix=(20,20,107,107),...},after={...}]]
```

逗号不带空格、值在括号/花括号里、布尔写 `1`/`0`、曲线写成四个无符号整数——它是一份可以按位置读回去的记录语法。`io/text_spelling` 那一份是句子：`a, b, c`、名字带单引号。拿句子语法去拼记录，第一个牺牲的就是"哪一格在哪"。

再记一笔事实：这份记录文本今天在 `src/` 里**零打印者**——`UndoEntry::serialized()` 与 `EditStack::top_serialized()` 只有定义与声明，没有读者。所以改它既不改善也不破坏产品；它属于"死格"账。

### 这一节的总结

- 8 处里 2 处是本尊，1 处（core）够不着 io，1 处（undo）是另一件产物，4 处是"同一件事的第二份、但字节不同"。
- **一处都没删**。要统一那 4 处，先得有人裁一句"产品句子该长哪个样"；这一票的硬约束把那条路封了，我照办了，并把清单留在这一节。
- 顺带一条必须上报的事实：`src/io/text_spelling.h:10` 那句注释说"这一处是全树唯一的拼法"——**它不是**，本票之前不是（11c 已量出 8 处），本票之后仍不是。注释要不要改、还是那 4 处该收进来，是一道裁决题，不是清理题，所以我没有动它。

## 五、判据读数

| 判据 | 读数 |
| --- | --- |
| 1 四笔各一条提交 | **两条**：`246e9532`（第 1 条）+ 本报告。第 2、3、4 条判成"不动"，理由在第一、二、三节（技术负责在同一轮确认：票面第 2 条已过时，没有东西可换；两条提交就是完整交代） |
| 2 `--api-json` 72 / 111 | `mmdm.exe` 72 条 `c4305f51eff7f9335943e271cd27fc4b43b1895c19eaa07ec8fb1ad7a86a58f6`（65724 B）、`mmdm_gui.exe` 111 条 `a99f81aff12fd057f6b65a340d1142a6246f0301dff5a44a588c823b857c4f92`（83290 B）；改前在 `build/tmp/11f/before/`、改后在 `build/tmp/11f/after/`，两份 `cmp` **逐字节相同** |
| 3 器械 | `./build/shadow_tree_runs.exe` → `instrument done steps=483 failures=0`，exit 0（上一行 `probe=batch done steps=16 failures=0`） |
| 3 fast | 134/134（`20261113T231841Z-fast-j14`，@`246e9532`，dirty=no，stale=no，exe-sha256 `49f3035ad07205ee…`） |
| 3 self-test | **383/383**（`20261113T232053Z-self-test-j14`，@`246e9532`，dirty=no，stale=no，同一枚 exe） |
| 3 full | 196/196（`20261113T233327Z-full-j14`，@`246e9532`，dirty=no，stale=no；先 `mise run portable-build`，绿） |
| 3 `mise run pack` | 绿（92.67s）：77 entries，29467222 bytes，sha256 `205748239460c189dada54c42211cdb082eafe82974d0fbd31f8ac309c4e208b` |
| 4 同一枚 exe、同一输入、两次 | 四份产物逐字节相同：`project.mmdproj` 2305 B `5302f53a7883151b…`、`baked.vmd` 3182 B `8cbff99b2ff93717…`、`camera.vmd` 135 B `2c04c6d8447a1954…`、整段 stdout 4466 B `417a1c37618d1ade…` |
| 5 `mise run build` | exit 0，改动的 TU 零 warning（ccache 1 request：0 hit / 1 miss） |
| 5 `mise run lint` | exit 0 |

第 4 条那段输入（两次只差输出目录；stdout 里的目录名归一化成 `OUT` 之后再比）：

```python
import mmdm
mmdm.invoke_operator('open_session')
mmdm.invoke_operator('add_model', path='assets/fixtures/append-chain.pmx')
mmdm.invoke_operator('select_bone', index='0', model='#1')
BONE = '\u5168\u3066\u306e\u89aa'  # bone #0 of the fixture (select_bone prints it)
mmdm.invoke_operator('motion_set_key', bone=BONE, frame='0', translation='0.85,0,0', rotation='0,0,0,1')
mmdm.invoke_operator('motion_set_key', bone=BONE, frame='12', translation='1.5,0.25,0', rotation='0,0,0,1')
mmdm.invoke_operator('camera_set_key', frame='0', look_at='0,1,0', angle='0,0,0', distance='10', fov='30')
mmdm.invoke_operator('save_project', path=out + '/project.mmdproj')
mmdm.invoke_operator('export_baked_vmd', model='#1', path=out + '/baked.vmd')
mmdm.invoke_operator('export_camera', path=out + '/camera.vmd')
mmdm.invoke_operator('content_digest', scope='scene')
mmdm.invoke_operator('state')
```

full 那一档跑过两次：第一次（`20261113T232822Z-full-j14`）也是 `196/196`，但 header 里 `dirty=yes`——那一刻工作树里唯一未跟踪的文件就是这份报告自己。把它挪出树再跑一次（`20261113T233327Z-full-j14`）就是 `dirty=no`，同一枚 exe、同一份读数；表里引的是第二次。

## 六、与票面不同的地方，连同为什么

1. **第 2 条没有提交，因为没有东西可改**：11c 的 `84825389` 已把 `TheEditsThisCall` 与 `take_all_into` 一起删掉（第二节）。票面写这一条时的前提（"模板还在、那两个类型没了"）在 11c 合并之后已经不成立。
2. **第 3 条不写成判据**：spec 已裁决"这一轮不新增判据"与"判据不读源码文本"（第三节）；而且编译器本来就抓得到这条边，抓得更硬。
3. **第 4 条一处都没删**：8 处里能被"删掉、用 `io/text_spelling`"处理的只有那 4 处"同一件事的第二份"，而它们的字节与 io 那一份不同——删就是改产品文本，硬约束不许。

技术负责在提交这一轮之后裁决：上面三条的判断成立，**两条提交就是"改了什么"的完整交代**，不要为了凑"四笔各一条"去造空提交。

交给下一张票的四件事（本票只报不改）：

1. `src/io/text_spelling.h:10` 的注释声称独一份，事实是 8 处；要统一得先裁产品句子，或者把这句注释改成"算子答案的拼法"并逐条列出例外。
2. `json::number` 被借进拒绝句子里之后，非有限值印成 `0`：`pick x=nan` 那一句是活的证据（第四节第 7 条）。拒绝句子里印 `0` 是在替输入撒谎。
3. `src/core/instance_transform.cpp` 的文本半支（`number_text`/`vec3_text`/`instance_transform_text`/`instance_transform_parse`）今天零产品读者——一节要删的死格，但删它得连 `--instance_transform` 那族解析一起裁。
4. `src/session_next/undo.cpp` 的记录文本（`UndoEntry::serialized()`、`EditStack::top_serialized()`）在 `src/` 里零打印者，同属死格。

## 七、卫生

- 本票动 `src/` 的提交只有一条，1 file、+1/−2：一行字符串字面量的合并。没有新增字面量、没有新增注释、没有 TODO、没有 `git stash`。
- `mise run build` exit 0，改动的 TU 零 warning；`mise run lint` exit 0。
- 没有为了取证而写进仓库的脚本：本轮所有复现脚本、两份 `--api-json` 与两次同输入的产物都在 `build/tmp/11f/`（`build/` 不入库）。
