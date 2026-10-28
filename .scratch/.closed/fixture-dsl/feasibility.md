# 样机描述语言：可行性研究（按「不再重现那 41 份」修正后重写）

状态：研究结论，未立项。基线是写作时的 `src/fixtures`（21 个文件 5688 行）与 71 条已提交产物。

前提：那 41 份样机的字节已经在 git 历史里，不再需要任何生成器把它们找回来。生成逻辑仍然留在源码里的唯一原因是「删掉它没有收益」——这个理由被这次重构撤掉了。

## 结论

前提一改，我上一版的重点全错了：我把「字节一致」当成了需求，于是把整份研究做成了迁移计划。真实情况是

- 不需要迁移那 41 份。它们从「产物」变成「已经发生过的字节」，配方可以整体退场；
- 于是「一门声明式的样机描述语言」的可行区间反而变宽了：可以有表达式、可以有扫描，因为不再有 float 序列与键序的约束；
- 但同一个修正也把它的主要工作量与主要收益一起拿走了。剩下的问题不是「怎么把 3000 行搬进文本」，而是两个更小的问题：

  1. 生成器还要不要存在？
  2. 要存在的话，新样机用什么写？

我的答案是：要存在（理由见「需求形状」），而且要从零开始——day one 的规格集是 0 到 2 份，不是 41 份。

## 前提修正到底取消了什么

| 原约束 | 现在的状态 |
|---|---|
| `test_02::test_committed_assets_match_the_current_code`（提交 == 生成） | 作废。这条判据的全部意义就是「有人能重造」，重造退场它就没有主语 |
| `cmake/mmdm_common.cmake` 关掉 FMA 收缩以保住逐字节相同 | 退化成 io 写侧的自洽（同一份源码同一次运行稳定），不再约束样机 |
| 9 份 pollution 冻结锚 + `kFrozenAnchors` 注册表 | 随配方一起退场。这 9 份今后只是「历史负例的字节」，没有第二个候选值需要对齐 |
| malformed 5 份的字节手术（`fixtures[3]` / `fixtures[6]`、`layout.bones + 20`、偏移 13 / 50） | 随配方退场。它们是已经提交的文件，不是要长期重现的 |
| manifest 的 `sha256`/`generator`/`pollution` 三件套 | 从「产物」改成「登记册」：记的是已提交字节的事实，由一个判据对着字节核 |

留下的硬约束只有一条，而且它比原来更强、更简单：**那 8 份被真值 provenance 消费过的文件不许重造**（single-leg-ik.pmx、sdef-skin.pmx/.vmd、append-translate.pmx/.vmd、two-key-attribution.vmd、ik-toggle-on/off-nocam.vmd）。今天的禁令是「生成器不许改变它们的字节」，明天的禁令是「谁也不许用同名文件覆盖它们」——判据仍然是 `test_28` 与 `test_c3` 的那几条字面量。

## 需求形状：新样机长什么样

按 `serves`（票号）看 41 份的来源，最近那一批非常整齐：

```
票 149  two-material-faces / two-material-shared-vertex    方块 + 材质事实
票 162  material-facts                                     8 种材质字段组合
票 165  two-facing-quads                                   绕序与法线
票 167  blend-back-to-front / blend-front-to-back          同一几何，材质顺序不同
票 168  toon-ramps                                         7 块，法线是半程向量
票 169  sphere-maps                                        6 块，转角现算
票 171  shading-facts                                      2 块，环境色与 ramp
```

8 份、全部是「几块方块 + 一组材质/法线事实」，全部是纯字面量，而每一份都各抄了一份 `quad_corner`/`add_block`。这就是需求的真实形状：**重复的数据型样机**，不是物理实验，不是长期演化的复杂模型。

物理那一批（票 05/06/C3/C5/72/76）与 IK 扫描那一批（票 43/43b）也各有形状，但它们的数字是调出来的、算出来的，写死在 C++ 里是对的。

## 三个方案（按新前提重估）

| 方案 | 形态 | 工作量 | 风险 |
|---|---|---|---|
| E1 关掉生成器 | 删掉配方 + 算子 + 整套重造机制，样机从此只有已提交的字节 | 约 1 天 | 将来要新样机时没有器械，只能临时手搓；`test_24` 的写侧判据失去输入 |
| E2 生成器改造为 DSL，day one 0-2 份规格（推荐） | 同一提交里删 41 份配方 + 落最小 DSL + 一份 DSL 写的样机当正控 | 3-5 天（解析器 600-900 行） | 中：新东西要一次立住，但没有旧字节包袱 |
| 上一版的迁移计划 | 把 41 份搬进文本 | 作废 | 已被前提修正取消 |

E1 之所以不是默认答案，是因为它把「多写一份样机」的成本推回给人手：这个仓是 agent-first 的（ADR 0017），一份新样机的典型需求是「再加一块方块，换一组材质字段」——用文本加 20 行、跑一次命令就完事，比改 C++ 再 `mise run build` 快两个数量级。至于「新样机很少」，8 份落在票 149-171 这段里，这个频率一点也不低。

## DSL 现在可以长成什么样（比上一版简单得多）

负例机制退场之后，语言只需要覆盖「正常样机」：

```
fixture shading-facts  serves=171
  model shading-facts
    bone root  parent=-1  pos=(0,0,0)  klass=kMmdBoneAllParent
    texture tex/shading-facts/grey.tga
    quad   block  at=(-5,16)  half_side=1.5  normal=(0,0,-1)  winding=reverse
    material ambient-half  diffuse=1,1,1  ambient=0.5,0.5,0.5  toon=1
  vmd still root
```

要有、但都不难的东西：

- 字面量、符号名（CJK 一律经 `src/mmd/names.h`）、`vec` 字面量；
- 原语：`quad`（绕序可写）、`tube`（今天 `make_tube` 的等价物）、`still_motion`、`root_frame`；
- 表达式：票 168/169 那两份的法线是算出来的，没有算式就要回到「没有来历的常数」——这一条在旧前提下是禁区，现在不是；
- 顺序：顶点/材质/键的写出顺序就是声明顺序，不需要额外机制，但也意味着格式文档（或错误信息）要说清楚；
- 变体：票 167 那种「同一几何、材质顺序不同」可以用 `variant of` 或就用两次声明——先不设计，等第二份需求来。

不需要的（随配方一起退场）：pollution 登记、冻结锚、非规范插值块、`raw_name_field`、模型动作里的相机段、malformed 的字节手术、README 模板缝表格。

## 退役那一半必须一起收尾（否则是半拉子）

1. `src/fixtures` 删 12 个 spec `.cpp`、`fixture_specs_makers.h`、`fixture_specs_builders.*` 的绝大部分、`fixtures_operator.cpp` 的重造部分，约 3500-4000 行；
2. `probe.cpp` 要留：它有两个与样机生成无关的消费者——`src/io/selftest/pmx_selftest.cpp` 与将来的 DSL 写后复核（`compare_*` 那两半没有 spec 就没人用，只留 `validate_*`）；
3. 4 处用例要改指向已提交的字节：`test_02`（判据重写）、`test_07_export_abc`（改用 `assets/fixtures`）、`test_fixture_channel_discipline`（去掉「新鲜生成是干净的」那一半，保留对已提交 manifest 的核对 + 它自带的反证）、`mise-tasks/blender_abc_check.py`；`test_24` 需要一份**由我们的写侧写出来的**带相机键的 VMD，所以 DSL 的第一份规格就挑它；
4. `assets/fixtures/manifest.json` 从产物改成登记册：改 `generator`/`note` 的措辞；31 个测试文件读它，不要动形状；
5. `assets/fixtures/README.md` 与 `README.template.md`、`src/fixtures/CMakeLists.txt` 里那条拷贝自定义命令：README 现在是 manifest 的副本，按一处事实的口径可以整份删掉（它的散文与表格都是副本），删掉顺手去掉一个部署面；
6. `test_143` 的表格里 `mmdm_fixtures.lib` 那一行（「generate_fixtures 的声明」）随算子入口一起改。

## 判据（怎么知道这次改造没歪）

- 那 8 份被真值消费的样机字节不变（`test_28` / `test_c3` 绿），9 份历史负例的字节不变；
- `probe` 对全部已提交的 pmx/vmd 仍然绿（独立的读侧复核，与生成器无关）；
- 正控：一份 DSL 写的样机从零到落盘一条命令完成，写后复核绿；反证：把它的材质色改一个数，写后复核必须红；
- `generate_fixtures` 不再产出那 41 份的行为是可观察的：命令只写它认识的规格，已提交的字节不接受覆盖。

## 要说实话的三点

- 删掉的配方不可回：将来某份样机要改（比如遮罩多一块方块），只能按今天的意图重写。用 DSL 重写成本低，但「原来的数为什么是那个数」只在 git 的旧代码里，删之前值得确认没有哪一份还在被实验依赖。
- DSL 仍然只是一座只服务一个开发期工具的解析器。它的正当性现在完全落在「新样机的频率」上：8/41 落在最近那一段，这个数字支持它；如果接下来半年一份新样机都没有，它就是个多余的器械。
- 最大的收益不是行数，是「新样机不用重编译」与「41 份的配方不再是维护面」。行数从 5688 降到大概 2000-2500（留下 probe 的 `validate_*`、原语、解析器与一条细算子）。
