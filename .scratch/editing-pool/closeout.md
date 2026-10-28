# 池：可以有几份模型 —— 收尾

手交的 14 张票全部落地，另外两张是这一批途中被用户当场戳出来的（15、16），再加一次判据重整（17）：票 04 把"程序一起来没有会话"改成"一起来就是一份空工程"，有 15 条判据还钉着旧的事序。

## 这一批落地了什么

- **一份工程可以有几份模型**：追加（池发号）、拿出一份（可撤销，能删到 0 份）、重排/交换（顺序是编辑数据）。每份实例各持自己的号、动作、约束图、形态权重与变换。
- **0 份模型是一份合法的工程**：会话还在，存得下、读得回，当前模型那两格缺席。
- **工程文件写到版本 3**：每段模型带 `identity` 与自己那一张约束图；旧版本按名拒绝且说清楚没有升级路径。
- **窗口的"导入 PMX"是往池里加一份**（票 15，用户报的 bug：过去它会换掉整个场景）。
- **导入动作落在当前模型那一份上**（票 16）：过去它按"模型路径 + 动作路径"把会话重开一遍，两份模型的场景会塌成一份、编辑过的动作一起没。
- **编辑面另外三处**：插值曲线可以写（撤销按整条键回位）、固定轴的骨数值输入一律投影到自己那一根轴（答案报出丢掉的 swing）、属性面板每格只读这一门手势成不成立。

## 决定落在哪一份文档

- [ADR-0034](../../docs/adr/0034-the-pool-and-its-identity.md)：号由池发且不回收，动作跟着实例，顺序是编辑数据，0 份模型是一份工程，装一份模型走进出口。
- 词条（`docs/glossary/scene-editing.md`）：新增**模型池**、**模型身份**、**当前模型**、**插值曲线**；`模型实例` 与 `动作` 各补一句（每份实例各持一份）。
- 号：`mmdm.api/16` → `/17`（`15972cce`）。`mmdm.control` 停 `/7`：这一批没有改端口的线格式，只多了算子与读数格。

## 这一批的提交流

```
1df7a050 merge: the read-only bench item records its slopes and judges none          (01)
ee881fbe test: the cross criterion says why its sample radii are safe               (12 的判据)
0897c5f6 merge: the project file carries a model identity and one constraint graph per model (02)
9de26532 feat(session): the model pool hands out a monotonic identity                (03)
1455c8d4 merge: a keyframe's interpolation curve can be written                     (07)
41e25f6a merge: a typed rotation on a fixed-axis bone is projected onto its axis     (08)
7a258487 merge: an empty scene is a project                                        (04)
8ad8b802 merge: the window import appends a model                                   (15, 用户报的 bug)
1a9ede90 merge: a model can be taken out of the scene                              (05)
6da87013 merge: the models can be reordered                                        (06)
705d0d37 merge: a motion lands on the current model                                 (16, 用户点出的缺陷)
15972cce api: /16 -> /17 for a pool that holds several models
```

（09、10、11、13、14 各自那一条合并在上表之外，见 `git log --merges dc20f60f..HEAD`。）

## 读数对照

| | 基线 | 这一批 |
|---|---|---|
| 读数文件 | `20261028T100453Z-fast-j14.txt` | `20261028T170929Z-fast-j8.txt` |
| 提交 | `dc20f60f` | `a2f5f1d`（合并 p19 之后） |
| 用例 | 1988：passed 1988 | 2119：passed 2119 |
| 核数 | 14 | 8 |

`readings compare` 的结论：`cases 1988 -> 2119`、`passed 1988 -> 2119`，两边 failed / errored 都是 0；153 个模块从 `record: none` 变成 `present`（这一批新写的判据模块与几个改名后的用例）；`present -> none` 的用例逐一对应到改名（`test_64` / `test_141` / `test_261` 那几例），没有模块被删。

这一批唯一一次整档全量档（`--tier full -j 8`）：`cases=2297 passed=2291 failed=3 errored=3`，**六条红全在 `test_61_the_structure_view_and_properties`**，见下面那条未了的事。自检档：`cases=398 passed=397`，唯一那条红（本模块的 sha256 守卫）当场修掉之后 398 全绿。

## 一件未了的事：`test_61` 在这一批之后红了

- 基线 `dc20f60f` 的一个干净工作树里跑 `test_61_*`：`cases=12 passed=12` **全绿**。
- 这一批之后的干净工作树（`.dsh/wt/p19`，代码与 main 相同）里跑同一套：`cases=12 passed=6 failed=3 errored=3`，理由两条——`[WARN] fell back to the MMDM_PYTHON_HOME` 与 `[FAIL] gui window probe: one of the ones named above did not hold (rc=2)`，三例 ERROR 是 `KeyError`。
- 所以它不是"老环境红"，是这一批带出来的，而且**没有修**。最可能的根因是同一个窗口进程在退出时崩（`.scratch/editing-pool/issues/20-a-window-that-wrote-a-key-dies-at-exit.md` 里那条：写过一条键的窗口在退出时 `0xC0000005`，四分之一到三分之一的概率），`test_61` 的脚本刚好足够长、也真的落过笔。这条留给下一个人：先按 issue 20 的最小脚本把崩治掉，再看 `test_61` 是不是自己就绿了。

## 逐条核 spec 的"不做什么"

| spec 里的说法 | 现状 |
|---|---|
| 编辑面第一批不做可拖的曲线控件，相机键那六条曲线不在这一批 | 成立：只有 `set_key_curve(bone, frame, channel, curve)`，通道只认位置三格与旋转；相机键没有写入口。 |
| 属性面板关掉的格子不发 `change number …`，会话侧那条拒绝留着 | 成立（09）：窗口那句话整个删掉，会话侧按名拒绝仍在，是无头驱动的答案。 |
| 固定轴投影只写一处，预览与落笔共用 | 成立（08）：`project_onto_the_fixed_axis` 一处，预览、落笔、答案、读数都读它。 |
| 不许为"扩跨度"另立算子，末尾仍是派生量 | 成立（10）：`kTheAbsurdFrameBound` 是唯一的上界，末尾由会话按键重算。 |
| 手柄读数报"画了几族"，判据读读数不读像素 | 成立（11）：八格 `[GIZMO]` 读数，注入 `MMDM_GIZMO_DRAW_ALL_HANDLES=1` 做反证。 |
| 标记四档来自参考图的那组数，颜色不变 | 成立（12）：外径 15、描边 2、空隙 2、叉宽 2、叉到 5.5、中心无实心、色 (100,100,230)。 |
| 三处读数契约的改名一次性切换，不保留双读 | 成立（14）：批身份 `/pose:`、帧身份 `/open:`、工程证据那个单数格删除。 |
| 上一批记的"给固定轴的骨一个转轴键"按不做处理 | 成立：没有新增键行，08 修的是数值输入那一路。 |

## 这一批留下的债

1. **`open_model` 这个算子还在**（`debt.md`）：它把"开一份会话"和"装一份模型"绑在一起。删它要动 122 个判据模块、12 个工具与 bench 模块、便携包两条验收与 api.json，且要先定"换模型时动作算谁的"。估过：约 134 个文件，另立一批。
2. **导入动作不进撤销栈**：今天按"装载"处理（重置存点、不记一笔）。要改得先定"导入动作算不算一次编辑"。
3. **不报"每份模型几个刚体"**：删除与重排的物理那一半只能判"世界按新顺序重建 + 每份带进世界的刚体数不变"，"世界里的第一批刚体属于谁"读不出来。
4. **窗口没有上移/下移/拖拽排序**：票 06 只有算子（spec 也是这么定的）。
5. **被删那一段工程里的未知 JSON 成员不回**：`ProjectModel.unknown` 不进撤销记录，已知字段逐字节回来。
6. **`test_61` 在无 `build/python` 的树上红**：它是全量档专属，窗口探针落到 CPU 渲染器与 `KeyError`，与本批无关（本批没有碰它判的那条路）。
