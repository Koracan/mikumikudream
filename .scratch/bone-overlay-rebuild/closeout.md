# 骨骼叠加层：推倒重做 —— 收尾

这一批四张票全部落地：cpu 渲染器忘掉这一层（01）、GPU 那一半住进自己的文件夹（02）、在 GPU 里按参考图重画（03）、判据改成从 GPU 像素取（04）。

## 决定落在哪一份文档

- [ADR-0023](../../docs/adr/0023-render-and-assembly.md)：**RHI 绘制那一半住进 `src/gpu_render/`**（不注册成模块、不做成链 Qt 的静态库、源文件按显式清单进 `mmdm_gui`）；**渲染下限冻结**（新的观感只往 GPU 那一侧加，cpu 读到只有 GPU 认得的那一格是具名拒绝）。
- 词条：`骨骼叠加层` 整条重写，新增 `标记` 与 `骨线`（界面那一份），`可操作` / `IK 骨` / `IK 目标` / `IK 链上的骨` 四条（场景那一份），`显示选项` 与 `渲染下限` 各改一句（渲染那一份）。
- 号：`mmdm.api` `/15` → `/16`（提交 `api: /15 -> /16 for a bone overlay that left the cpu renderer`）。`mmdm.control` 停在 `/7`：这一批没有新算子、没有新参数。

## 这一批的提交流

```
e549e5aa render: drop the bone overlay out of the cpu renderer          (票 01)
7151b3c8 merge: ticket 01
98e946b0 Move the RHI drawing half of src/gui into src/gpu_render        (票 02)
b855cd6e merge: ticket 02
ef9bb0e1 draw the bone overlay in the gpu renderer                      (票 03)
63868262 merge: ticket 03
471d6097 criteria: the bone overlay is judged on the gpu renderer's pixels (票 04)
afbdf664 merge: ticket 04
2df7b3ea api: /15 -> /16
```

## 读数对照

| | 基线 | 这一批 |
|---|---|---|
| 读数文件 | `20261025T173301Z-full-j12.txt` | `20261026T062720Z-full-j14.txt` |
| 提交 | `2156f011` | `2df7b3ea` |
| 用例 | 1888：passed 1888，failed 0 | 1856：passed 1856，failed 0 |
| header | `dirty=yes`（上一轮遗留的未提交改动） | `dirty=yes`：跑的那一刻树上只有本文件（收尾这份草稿）未提交，代码与 `2df7b3ea` 逐字相同 |
| 核数 | 12 | 14 |

`readings compare` 的结论：

- `counts: a[passed=1888] -> b[passed=1856]`，两边 failed / errored / skipped 都是 0。
- **只有 a 有 44 例**：全是被票 01 删掉的四张旧模块（`test_189_the_bone_overlay_of_the_selected_model` 的八例、
  `test_220_the_joint_markers_face_the_camera`、`test_221_the_pick_hits_the_marker_that_is_drawn`、
  `test_231_the_viewport_tints_the_whole_selection` 的其余各例）。
- **只有 b 有 12 例**：`test_189_the_bone_line_is_a_cone_between_two_markers`（2）、
  `test_220_the_marker_measures_what_it_picks`（4）、`test_221_the_marker_is_a_circle_or_a_square`（2）、
  `test_231_the_marker_wears_the_colours_of_its_bone`（3），外加 `test_17` 那条改了名的一例。
- 模块记录：四张旧模块的 record 从 present 变成 none，四张新模块从 none 变成 present；其余 1844 例逐条相同。

## 逐条核 spec 的"不做什么"

| spec 里的说法 | 现状 |
|---|---|
| 不动网格、坐标轴、手柄那三层 | 成立。这几张票只碰了那一层所在的文件（搬家时改 include）与它自己的骨线族；网格/坐标轴那一条世界线、手柄那一条像素线一句没改。 |
| 不动菜单、C 键、`render_display` 的四个参数 | 成立。`bones` 仍是 `render_display` 的参数（`test_154` 绿）、菜单那一行与 `c` 键仍指向同一个动作（`test_196` 绿），答案里仍有 `bones=on\|off`。 |
| 不打手柄的配色常量搬家 | 成立（记作债）：`kAxisXColour` / `kHandleViewColour` / `kHandleTipPixels` 仍住在 `cpu_render/display_options.h` 而画在 GPU。 |
| 不经 `--tier full` 迭代 | 成立：四张票都只窄跑，全量档只在收尾跑了一次。 |

## 这一批留下的债

1. **`mmdm::gui` 这个名字还在 `src/gpu_render/`**：文件夹搬了、命名空间没搬（改它会让 `gpu_frame.cpp` / `render_core.cpp` 每行都动，正是搬家那一票要避免的事）。
2. **`RhiRequest::api` 改名成 `backend`**：面层改名，读数里的后端名字没变。
3. **手柄的配色常量错位**（见上）：按 0023 的"声明跟着画它的人走"它该搬进 `gpu_render`，那一动会牵连窗口与判据，留给下一批。
4. **事实的交接是一个可变槽**：`hand_the_bone_overlay_facts` / `the_handed_bone_overlay_facts` 是会话侧的一格，写一帧、读一帧、同一条线程。如果将来有第二个宿主并发地画两张帧，它必须变成参数而不是槽。
5. **荒唐值上界没有判据**：65536 根骨那条拒绝要跑约 52 秒一个臂（求值占绝大部分），进不了快档，需要单独一张票或放进全量档。
6. **窗口那条路的 dpr 没有判据**：离屏那条路按 dpr = 1 画，所以这一批所有像素判据都是设备像素；真窗口的 `grab()` 会被重采样成逻辑尺寸，"逻辑 px × dpr"这条规则今天没有直接可判的现场。
7. **主选中没有像素判据**：同组的两个被选中的标记在像素上完全一样（这正是用户要的），"哪一根是主选中"只由手柄那一层说，归手柄的判据。
8. **一处未复现的观察**：`test_196` 的 C 键臂在一次并行 pattern 跑里出现过"答案说 `bones=on`、而同一跑的帧与菜单勾选说 off"，之后 7 次 pattern 跑与 32 份并发单臂都没复现，判据里没有加重试，观察记在票 04 里；若再出现，按"开关翻了但画面与菜单没跟上"这一侧的 bug 查。

## 判据做了什么（票 04）

| 模块 | 判什么 | 窗口启动 |
|---|---|---|
| `test_220` | 尺寸 15 = 2/2/7/2/2（圆与方、未选中、选中、转过相机之后）；拾取在量到的质心命中、外径外 10.5 px 落空；被滤掉的三根一根像素都不画也点不中 | 1 |
| `test_221` | 形状：方的直角 12/16 与对角 10.50，圆的 4–6/16 与 7.75；把"能平移"那一位挪到另一根骨，形状跟着字节走 | 1 |
| `test_231` | 四族颜色逐层精确：选中的描边与实心 `(237,20,91)`、选中骨的骨线 `(255,50,50)`、IK 骨的空隙 `(255,155,0)`、邻骨不被传染、宿主赢过链 | 1 |
| `test_189` | 锥：两条 1 px 线、口宽 14.57（应付 14.49）与 14.22（应付 13.97）、收拢点在子标记中心、没有子骨时 23.90 px | 1 |
| `test_196` | 菜单那一行与 `c` 键，四个状态各起一次窗口 | 4 |

每一张都有正控与产品级反证（拾取注入、形状换了字节、IK 挪了骨、锥的尾巴指向另一根子骨），每一条反证都先见红再恢复绿。
