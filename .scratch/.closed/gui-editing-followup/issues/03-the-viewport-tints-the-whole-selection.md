# 03: 视口里整组选中的骨都变色，主选中另带手柄

**What to build:** 骨骼叠加层现在只把**主选中**那一根画不一样（票 11：选中的那一根更大）。要改成：整组选中的骨都换一处颜色（例如红），主选中再格外一格（手柄画在它身上，标记本身仍是"选中"那一档、只是更大或另有一处可见差别）。挑哪一格喂给它的是会话那份集合，不是主选中一格。

**Status:** resolved

- [x] 叠加层把整组选中的骨都标成"选中"那一档颜色；不是的不标
- [x] 主选中那一根另有一处可见差别（更大，或另一档颜色），并且它能从读数里点出来是哪一根
- [x] 读数里能数出"标成选中的骨头数"与"其中哪一根是主选中"；两者之和与"画出来的骨数"自洽
- [x] 顶点上限与超上限的整层拒绝照旧（票 11 的判据一条都不许按别的理由改红）
- [x] 一次只选一根时，那一根既是"选中"又是"主选中"
- [x] 词汇表的骨骼叠加层那一条跟着改，ADR-0055 加一段修订，索引摘要一句

## Comments

claimed → resolved（2026-10-25）。分支 `gui-follow/03-overlay-tint`，基线 main `c5cc5105`，一个提交 `d2433fd4`。

### 形状

- 叠加层收的不再是一格：`cpu_render::BoneOverlayRequest` 收「整组（这一层里的号）」与「其中哪一个是主选中」；装配 `fill_the_bone_overlay` 收会话那份 `selected_bone_indices()`（整组）与 `selected_bone_index()`（主选中）。被三条规则滤出这一层的骨不进组，于是它也不带标记。
- 整组每一根都按"选中"那一档颜色（`kBoneSelectedColour`）重画一个标记，半径 0.6（普通标记 0.4；同一个半径上两条线会重合，所以是大一圈而不是同半径换色）；主选中同一档颜色、半径 1.0，于是整组里认得出是哪一根。
- 顶点上限与超上限的整层拒绝照旧：组与主选中多出来的标记照旧进那本顶点账（4 根骨、3 根选中 → `line vertices 192`，上限 16384）。
- 账上两处各多两格：装配那句读数尾巴从 `selected bone K` 换成 `selected N, main bone K`；上传账多 `bone_overlay_selected_bones` 与 `bone_overlay_selected_bone`（后者 -1 = 没有）。两处读的是同一件事的两个出口：装配那一半数的，与控件那一拍的账。
- 词汇表「骨骼叠加层」那一句、ADR-0055 的修订（2026-10-27）、索引摘要各一句。ADR-0041 里那份 api 文档（`mmdm.api`）按批次规矩没动，批末统一升。

### 先红 → 再绿

窄跑命令（产品还没改时先跑一遍）：`mise run test --pattern 'test_231_*.py' --no-build -j 3`

先红（旧产品，`exe-sha256=bcedaf35…`）：`passed 2, failed 8`，红里点名的两句：

- `the run with three bones selected: the run printed no line naming its bones / drawn / filtered / circles / squares / line vertices / budget / selected / main bone`
- `the picture of three selected bones: the selected family is cut into 1 mark(s) and 3 bone(s) are selected: every selected bone wears one, and no other bone wears one`

（那两条绿的是"叠加层这一跑开着"与"会话状态跟着点击顺序"——它们在旧产品上也该绿，留着当这一次真跑起来的正控。）

`mise run build` 绿（`[OK] …\build\mmdm.exe`）之后，同一条窄跑：`passed 10, failed 0`。读数：

```
[T231-account] {'bones': 4, 'drawn': 4, 'filtered': 0, 'circles': 4, 'squares': 0, 'vertices': 192, 'budget': 16384, 'selected': 3, 'main': 3}
[T231-state]   selected_bones=['first', 'second', 'main'] selected_bone=3
[T231-picture] joint marks [((188, 214), (361, 388), 28), ((387, 413), (494, 521), 28), ((387, 413), (627, 653), 27), ((519, 546), (759, 786), 28)]
               selected marks [((380, 420), (487, 527), 41), ((380, 420), (620, 660), 41), ((500, 566), (740, 806), 67)]
[T231-one]     {'bones': 4, 'drawn': 4, 'filtered': 0, 'circles': 4, 'squares': 0, 'vertices': 144, 'budget': 16384, 'selected': 1, 'main': 3}
```

三根选中的各一个标记（41 像素宽），主选中那个 67 像素宽（1.63 倍），没被选中那一根（最上一排，y 188..214）一个"选中"像素都没有；把组缩回一根时那一根既是"选中"又是"主选中"（`selected 1, main bone 3`，顶点 144 = 4 个普通 + 1 个选中 + 1 个主选中）。

期望值的来源：模型是判据自己写下去的四根骨（`tests/fixture_bytes.py` 读回来的 flags 决定 drawn / filtered / circles / squares），点的是 `bone:1/2/3`（最后点的是 3）；账上那两格与它比。图里"哪一根骨是没被选中的那一根、哪一根是主选中"靠"哪一排骨站了两根"（资产说只有两根同高）与"另外两个单根离它多远"（资产说 6 : 4）从产品自己的像素里点出来，判据不自己算一次投影。

### 成对（正控 + 产品级反证）

正控是上面那一跑。反证四条，在同模块的 `TheCriteriaCanGoRedTest`，每一条都先要正控是绿的：

- 改答案里的值：`selected 3` → `selected 2`；`main bone 3` → `main bone 0`（一根没点过的骨）；`selected` 改成比 `drawn` 还大 —— 账那条判据每次都红。
- 改盘上那张图的字节：给没被选中那一根画一圈"选中"那一档的颜色 → 红；把主选中那个标记的外圈擦回背景色（缩到与同组一样大）→ 红；把其中一根选中的标记整片擦掉 → 红。

### 会让既有判据按设计变红的一处（就地改新期望）

- `tests/test_62_viewport_timeline_binding.py` 的 `CELLS` 正则：上传账中间多了两格。改之前跑一次（把旧正则放回去、产品不动）：`test_177_*.py|test_62_*.py` 是 `passed 14, failed 1, errored 5`，红里那句是 `the upload ledger's answer carries none of the cells that say what this beat rebuilt (…)`。新正则只是在新两格的位置上多两个具名组（在 `bone_overlay_filtered_bones` 之后、`uploaded_vertex_bytes` 之前；`identity` 那一段 `.*?` 不受影响）：它判的还是同一批格，不是放宽 —— 把洞留在中间，`ledger_cells_of` 会整条返回 None，那几条读数就各自红。
- `tests/test_189_the_bone_overlay_of_the_selected_model.py` 的上传账那条加了「只选中一根时 `bone_overlay_selected_bones=1` 且 `bone_overlay_selected_bone=2`」与「叠加层关掉时两格是 `0` / `-1`」。这是加紧：把**旧的** test_189 原样放在新产品上跑仍然 `passed 11, failed 0` —— 票 11 的判据（圆圈与方框、两格过滤、顶点上限、超上限整层拒绝）一条都没按别的理由变红，票 10 的那两条同理（同一模块）。

### 窄跑（-j 3）

```
mise run test --pattern 'test_231_*.py|test_189_*.py|test_220_*.py|test_62_*.py|test_196_*.py|test_156_*.py|test_177_*.py|test_178_*.py|test_185_*.py|test_192_*.py|test_197_*.py|test_126_*.py|test_148_*.py|test_152_*.py|test_88_*.py|test_14_*.py|test_202_*.py|test_203_*.py|test_153_*.py|test_154_*.py|test_181_*.py|test_28_*.py|test_71_*.py|test_157_*.py|test_159_*.py' --no-build -j 3
→ passed 218, failed 0, errored 0, skipped 0, unknown 0 … green （tier=pattern jobs=3 … elapsed=107.4s perf=0）
```

选这一拨的理由：读叠加层读数与像素的（189 / 196 / 220 / 231）、读上传账那几格的（62 / 126 / 148 / 177 / 178 / 185 / 192 / 197）、读整窗或整帧像素的（14 / 28 / 88 / 152 / 153 / 154 / 156 / 181）、管评论与格式的（71 / 157 / 159），以及选择那两票（202 / 203）。

### 判不了什么

- 真窗口那一份的像素：判的是同一批装配结果在一张离屏帧上的样子（`render_frame` 的会话那一路，`mmdm.exe`，不占窗口冷启预算）。窗口那一份由 test_189 读，它这次仍绿，但它只判"选中那一族落在主选中那根骨上"，不判"整组都在"。
- gpu 渲染器那一份（test_170 那一族比 cpu 与 gpu 的同一帧）：这次只改线段列表与半径，两个渲染器吃同一份线段；那一族我没有跑。
- 标记的精确 RGB：判据按色相分族（与 test_189 同一个形状），不钉逐字节；"整组那一档是不是红"在这里是"与关节、IK 目标两族不同的那一档"，颜色本身仍由显示声明一处决定。
- 拾取那一边（点标记选骨）没有动，是下一票（04）。
