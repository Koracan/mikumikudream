# 03: 部位着色：一张按材质段染色的渲染帧

**What to build:** `render_frame` 多一个 `part_colours` 参数（关 / 按材质段）。开着的时候每个材质段一种颜色，同一份输入取到的色不变；答案多一栏对照表（组号、材质名、颜色）。cpu 上带它、以及没有 GPU 成员的版本上带它，都是具名拒绝。

**为什么它是真事：** 这是这一轮唯一看得见的东西。没有它，部位只是一堆数；有了它，图和数是同一份推导的两个读者，谁也没法单独走样。

**Blocked by:** 02, 04（见票尾“Pinned by the tech lead”）

**Status:** done

- [x] 用两材质样机渲同一帧两次：两块颜色不同、都与对照表一一对上；两次渲染逐字节相同。
- [x] cpu 上带这个参数是一次具名拒绝，名字说明这一格只有 GPU 认得；不带它时 cpu 照旧出灰模。
- [x] 对照表与图同源：换一个材质段的索引，颜色跟着走，不需要改第二处。
- [x] 反证：把对照表里一行改错，判据必须红并点名那一行。

读数都在下面「判据」一节；判据落在 `tests/test_171_the_part_colours_ride_with_the_picture.py`（7 个用例）。

## Pinned by the tech lead

**Blocked by** 改成 02 **与** 04。票面原来写“只被 02 挡、可与 04 并行”，但两者都要“顶点侧部位”这一个派生量；并行就会各造一份，违反“一处事实，一处来源”。这一票的树从 04 的提交上开，直接读 04 已经建好的那份派生量，不新造一份。

**颜色怎么取**：颜色按顶点侧部位的组下标取，同一份可执行文件、同一份输入取到的色不变（这就是断言“两次渲染逐字节相同”的根据）。颜色不要落在材质自己的 diffuse 上——那是资产自带的颜色，染色要能盖过它。GPU 侧的注入点是每材质段那一段 uniform（今天 28 个 float 用完，128 字节的块里还剩 4 个的空位），所以能加一个 `vec4` 而不动 stride；`model.frag` 是构建期烘焙的 `.qsb`，改了 GLSL 必须重建，否则运行期一点变化都没有。

**别让两个调用者互相踢缓存**：GPU 的核心同时被窗口与 `render_frame` 用。这类“按调用者不同”的一格如果不显式表示“这一次没有对照表”，两边会每一拍互相作废一次材质缓冲。窗口那一路要显式传“没有表”。

**表头与图同源**：对照表是（组号、材质名、颜色）逐行；材质名是资产里的数据、不是代码里的字面量，所以“换一个材质段的索引，颜色跟着走”这件事落在组号上，不落在名字上。

### 参数形状与颜色取值（钉死）

参数是 **`Switch`**（`values` 格就是 `true,false`），名字 `part_colours`，缺省关。开着 = 每个材质段一种颜色。不用二值文本：那不是开关，且 `Switch` 的闭集已经住在一处。

答案里那一栏的键名与形状（照 `write_rendered_frame_data` 的既有风格，一栏一行）：

    part_colours: [ { group: int, material: string, colour: { red: int, green: int, blue: int } } ]

- `group` 是顶点侧部位的组下标（材质段下标），`material` 是资产里那个材质的名字（**资产里的数据，不是代码里的字面量**），`colour` 是三个 0..255 的整数（PNG 是 RGB8，整数是它的原样）。
- 关着的时候这一栏**不存在**（不是空表）：`declares_data` 与答案走同一个 writer，所以声明里也就没有它；这是既有体例（`written` 那种「只在写成时才出现」的一格）。

颜色怎么来：算子层一张定长调色板（若干种视觉上互相分得开的三元组），按组下标取模循环。**不要**用哈希——哈希会撞色，而「换一个材质段的索引，颜色跟着走」要求的是下标到颜色的一个函数，不是散列。这条函数只有一处，图与对照表都读它。

具名拒绝：cpu 上带 `part_colours=true` 是一次**具名拒绝**，名字里要说出这一格与渲染器的关系（大意：这一格只有 GPU 那个渲染器认得，cpu 只画中性灰），照 `picture.cpp` 里既有拒绝的体例（前缀 + 点名 + 「nothing was drawn」那半句）。其余拒绝照旧，顺序不变：`device` 表里没有那个名字仍然是先发生的那个拒绝——所以没有 GPU 成员的版本里带 `device=gpu` 是「表里没有那一格」，不是「有，但染色失败了」。

### 一处会咬人的缓存

GPU 核心的 `material_buffer_` 只在「材质段数 / 资产几何身份 / 每拍缓冲重建 / 品红标记」变了时才重写。一个按调用者不同的一格如果不进这个判据，**同一次运行里第二次调用会拿到第一次的颜色**。把「这一次有没有对照表、表的身份是什么」写进那个判据，并且让窗口那一路显式表示「没有表」。

素材余量：材质 uniform 是 128 字节的块、现在用了 28 个 float（112 字节），还剩 4 个 float；`kMaterialUniformStride = 256` 且有一个 `static_assert` 要求它能整除。所以能加一个 `vec4` 而不动 stride；再加第五个字段就得连 stride 与 `model.frag` 的 `Material` 块一起动。`model.frag` 是构建期烘焙的 `.qsb`（`qt6_add_shaders`），**改了 GLSL 必须重建**，否则运行期一点变化都没有。

## Report

### 一句话

`render_frame` 多一格 `part_colours`（`Switch`，缺省关）。开着时每一段材质画成**它自己那个组号的颜色**，颜色从
`cpu_render/part_colours.h` 那唯一一张定长调色板按组号取模取到；答案多一栏
`part_colours: [{group, material, colour:{red,green,blue}}]`，只在开着的时候出现。cpu 上带它是一次具名拒绝；
没有 GPU 成员的那一版里 `device=gpu` 仍然是既有的「表里没有那一格」。

### 改了什么（逐文件）

- `src/cpu_render/part_colours.h`（新，34 行）：调色板 `kPartColours`（12 个三元组）、`kPartColourCount`、
  以及**唯一那一处**从组号到颜色的函数 `part_colour_of(group)`（取模循环）。放在 cpu_render 而不是算子层：
  颜色是画的事，而"画"这一层两个渲染器与算子层都够得到（`picture.cpp` 与 `render_core.cpp` 各 include 一次），
  于是图和表读的是同一个函数，没有第二份。
- `src/cpu_render/renderer.h`：`RenderRequest::part_colours`（默认 false）与 `Renderer::draws_part_colours`
  （默认 false；gpu 那一格在下面置 true）。前者是"这一次要不要染色"，后者是"这个渲染器认不认这一格"。
- `src/gpu_render/interface_layer_renderers.cpp`：`gpu.draws_part_colours = true;` 一行。
- `src/gpu_render/render_core.h`：`RenderCoreFrame::part_colours`（这一批的输入）与 `part_colours_in_last_batch_`
  （材质 uniform 那一族的缓存身份里的一格）。
- `src/gpu_render/render_core.cpp`：材质 uniform 写 `uniform[28..31]`（rgb + w = 1 表示这一帧染色；关着时四格全 0）；
  `materials_hit` 多一个 `part_colours_in_last_batch_ == frame.part_colours`；`draw()` 里染色那一帧每一段都按
  不透明画（`translucent = !frame.part_colours && diffuse[3] < 1.0f`）；`draw()` 的跳过条件里去掉了
  `resident.morph_hits_texture == nullptr`（见下面「一处必须交代的修复」）；顶上那段材质 uniform 的注释按新布局改写。
- `src/gpu_render/shaders/model.frag`：`Material` 块尾部加 `vec4 part_colour;`（第 8 个 vec4，块正好 128 字节），
  `main()` 头上一句：`part_colour.a > 0.5` 时直接交出不透明的 `part_colour.rgb`——不采贴图、不过 alpha test、
  不打光。于是图上的每一块颜色只可能来自答案里那张表。GLSL 改了要重建（`qt6_add_shaders` 烘 `.qsb`），
  这一次 `model.frag.qsb` 确实重烘过（mtime 与 `qrc_mmdm_gui_shaders.cpp.obj` 都在 `model.frag` 之后），
  且新 qsb 逐字节嵌在 `build/mmdm_gui.exe` 里（`exe.count(qsb) == 1`）。
- `src/gpu_render/offscreen_frame.cpp`：`frame.part_colours = request.part_colours;` 一行。
- `src/gui/viewport.cpp`：窗口那一路 `frame.part_colours = false;`（显式，见下面那节）。
- `src/operators/picture.cpp`：参数格 `part_colours`（`Switch`、`kSwitchValues`）、它的 help、summary 加一句；
  具名拒绝；`request.part_colours = coloured`；对照表的形状 `PartColourRow` 与 `part_colours_of(scene)`
  （一批里逐实例、逐段一行，`group` = 段下标，`material` = 资产自己的材质名）；`write_rendered_frame_data`
  多收一个 `const std::vector<PartColourRow> *`（`nullptr` = 关着 = 这一栏不写）。`render_frame` 仍然是纯函数：
  `static_assert(writes_of_implementation<...>.empty())` 与 `!touches_state_of_implementation<...>` 两条都还在。
- `tests/test_171_the_part_colours_ride_with_the_picture.py`（新，7 个用例）：窗口那一臂走控制端口（一份脚本渲两次
  + 关着一次 + cpu 两次 + 明写 gpu 一次），无窗口那一臂走 `PortOnAHostWithNoWindow`（三条拒绝）。PNG 由本文件自己解
  （`zlib` + 逐行去滤波），不 import 产品的任何东西。
- `tests/window_ledger.py`：这一格模块占一条窗口冷启预算（1 次）与一条 `[window-run]` 的理由——开窗口的模块必须
  在这两张表里各有一行，不然 runner 当场判"注册表坏了"。

没有动 `CMakeLists.txt` 的 `MMDM_API_VERSION`（仍是 46）；没有动 `assets/` 里任何一个字节；没有动票面那张"钉死"的表。

### 调色板：12 色，怎么选的不撞色

```
{230, 25, 75}   {60, 180, 75}  {0, 130, 200}  {245, 130, 48}  {145, 30, 180}  {0, 200, 200}
{210, 245, 60}  {128, 0, 0}    {170, 110, 40} {0, 0, 128}     {128, 128, 0}   {250, 190, 190}
```

选法：一张"20 种互相分得开的颜色"清单里挑 12 个，逐个避开三样东西——

1. **背景灰 (63,63,63)**：没有一格接近它（最近的一格 `{60,180,75}` 在绿通道上差 117）；
2. **品红标记 (255,0,255)**：那是贴图解不开时的替代色，撞上就分不清"这一段是这一组"和"这一段的贴图坏了"，
   所以清单里最像品红的那一格（240,50,230）被换成了 `{0,0,128}`；
3. **相邻组号**（取模会循环，所以 11 与 0 也算相邻）：每一对相邻的颜色在至少两个通道上差 100 以上，
   于是"换一个段号颜色跟着走"这件事在画上看得出来。

不用哈希：哈希会撞色，而"换一个材质段的索引，颜色跟着走"要求的是下标到颜色的一个**函数**。
取模循环是这条函数的全部；越界不另立规则。

### GPU 那条缓存判据，具体加了什么

材质 uniform 那一族今天只在四件事变了时重写：材质段数、每一份实例的资产几何身份、这一拍有没有新建每拍缓冲、
上一拍有没有画过品红。染色是**按调用者不同**的一格，不进这条判据的话，同一次运行里第二次调用会拿到第一次的
uniform——它已经在设备上了。所以加了两处：

```cpp
// src/gpu_render/render_core.h
bool part_colours_in_last_batch_ = false;

// src/gpu_render/render_core.cpp（materials_hit）
const bool materials_hit = material_buffer_ != nullptr && material_resources_.size() == segments &&
                           asset_geometry_ids_ == current_asset_geometry_ids && !a_beat_buffer_was_created &&
                           !last_batch_drew_a_marker &&
                           part_colours_in_last_batch_ == frame.part_colours;
...
part_colours_in_last_batch_ = frame.part_colours;   // 与 markers_in_last_batch_ 同一行
```

为什么这一格就够、不需要"表的身份"：uniform 的内容 = 每段的颜色 = `part_colour_of(段号)`，而段号来自资产几何
（它的身份已经在上面那个 `asset_geometry_ids_` 里）、调色板是这一份可执行文件里钉死的一张表。所以"这一次有没有表"
加上已经在那条判据里的资产几何身份，就是整份 uniform 的全部输入。这一句写进了 `part_colours_in_last_batch_`
旁边的注释——它是"为什么这里只有一格"的理由，不写下来，后来的人会以为漏了一格。

### 窗口那一路怎么表示"没有表"

`src/gui/viewport.cpp` 的 `Viewport::frame_of` 每一拍明写：

```cpp
//   窗口这一路没有那张对照表：染色是 render_frame 这一次调用的参数，这里明写"没有"，而不是把这一格留给
//   上一次调用留下的值（那一格进每段材质 uniform 的身份，含糊一次，两个调用方就互相作废一次缓冲）。
frame.part_colours = false;
```

不是"不写就是 false"：这一格进缓存身份，两个调用方必须**各自说出自己那一格**，否则凡是共用一台核心的两条路
就会每一拍互相作废一次材质缓冲（一次重写 = 逐段重建 uniform + 逐段建着色资源 + 重新问一遍贴图）。

### 一处必须交代的修复（不在票面清单里）

`leg-through-skirt` 在 gpu 上一开始**一个像素都不画**。查到 `RenderCore::draw` 的跳过条件里有
`resident.morph_hits_texture == nullptr`：形态偏移表是随资产走的，**没有形态偏移的资产就没有那张贴图**，
于是整个实例被跳过——这份样机没有形态，所以在 gpu 上永远不出现（miku 那种有形态的模型照旧画得出来，
所以这个缺陷在别处看不见）。逐段的着色资源本来就有占位那张（`placeholder_morph_hit_texture_`），
而这种资产的每个顶点那一段是 0 条、着色器一次也不取它。所以把那一项从跳过条件里去掉，并写一句理由。
**这是这一票唯一一处产品行为改动超出票面清单的地方**：没有它，这一票的"看得见的那一半"在这份样机上根本不可判。
它同时也解释了为什么先前"plain（关着染色）"的图里也没有模型——那与染色无关。

### 判据

工具：`build/mmdm_gui.exe python`（有界面层那一版，gpu 走离屏 D3D11：`Intel(R) Arc(TM) 130T GPU`）与
`build/mmdm.exe`（无 GPU 成员）。一次性脚本住在 `.tmp/part-colours/`（不进仓库）。

驱动（窗口那一版）：开空工程、`switch_physics(on=False)`、装 `leg-through-skirt.pmx` 与它的动作、站到第 0 帧、
`render_display(grid=False, axes=False, overlay=False, gizmo=False)`（把叠加层关掉，画上就只剩模型与背景）、
相机 `camera_set_key(frame=0, look_at=(0,8,0), rotation=(0,1,0,0), distance=-6, fov=30)`——法线是 (0,0,-1)，
所以相机站在**法线的另一侧**（z = +6），从那边看腿面（z = 0.25）挡在裙面（z = 0）之前，两块面同时在画上；
从法线那一侧看则是裙面挡住腿面。

#### 判据一：同一帧渲两次、两块颜色不同、与对照表逐像素对上

```
first  sha256 630241f0329257c1285244c9907c342b818203872eeb4eee147e517a73ecec22
second sha256 630241f0329257c1285244c9907c342b818203872eeb4eee147e517a73ecec22
two renders byte identical: True
answer table: [{"group": 0, "material": "スカート地", "colour": {"red": 230, "green": 25, "blue": 75}}, {"group": 1, "material": "脚", "colour": {"red": 60, "green": 180, "blue": 75}}]
png (320, 240) background pixels 5280
  pixel (60, 180, 75) count 12168 -> row (1, '脚')
  pixel (230, 25, 75) count 59352 -> row (0, 'スカート地')
centre pixel (60, 180, 75) -> row 1
corner pixel (63, 63, 63)
inner patch 12168 px against the other 59352 px
PROBLEMS: []
```

画上一共只有两种"画上的"颜色，一种一行；每一行都在画上（"rows with no pixel" 空）；居中的那一块是**腿**（组 1，
12168 px），四周是**裙**（组 0，59352 px）——这正是"腿面整个落在裙面里、并且在这一侧挡在它前面"的几何。
`material` 是资产自己的名字（`脚` / `スカート地`），不是代码里的字面量。

#### 判据二：cpu 上带它是一次具名拒绝，不带它时 cpu 照旧出图

```
refused_cpu: {"ok": false, "error": "operator 'render_frame' failed: render_frame: refusing: this renderer ('cpu')
draws no part colours: --part_colours is one cell only the gpu renderer reads, while the cpu raster paints every
material in one neutral grey, so a picture drawn here would show no group at all; nothing was drawn", "data": {}}
cpu_plain: ok=True renderer='cpu' part_colours_key=False
gpu plain (no parameter): part_colours_key=False
```

「关着的时候这一栏不存在（不是空表）」也在这两条里：不带参数的 gpu 那一张与 cpu 那一张，答案里都没有
`part_colours` 这个键。

#### 判据三：无界面层那一版带 device=gpu 仍是既有的拒绝，且在染色那一格之前

```
device=gpu, part_colours=True : {"ok": false, "error": "operator 'render_frame' failed: render_frame cannot draw with
'gpu': this build of the program has no renderer named 'gpu' (it draws frames with cpu): which renderers a build
carries is decided when it is linked; nothing was done"}
device=gpu, part_colours=False: {"ok": false, "error": "…同上，逐字相同…"}
device=cpu, part_colours=True : {"ok": false, "error": "…this renderer ('cpu') draws no part colours: --part_colours
is one cell only the gpu renderer reads…"}
```

带不带 `part_colours` 都是同一句「表里没有那一格」：顺序在前，所以它不是"有，但染色失败了"。

#### 判据四：反证——把对照表里一行改错

一次性脚本把**组 1（脚）那一行**的颜色改成组 0 的颜色（只改读回来的 JSON，不动产品）：

```
CORRUPTED row 1 (脚): its colour becomes the colour of row 0 (スカート地)
  pixel (60, 180, 75) count 12168 -> row None
PROBLEMS: ['a painted colour (60, 180, 75) names no row of the table',
           "row group 0 (スカート地) and row group 1 (脚) carry one colour {'red': 230, 'green': 25, 'blue': 75}:
            no pixel can say which group it belongs to",
           'the patch the centre pixel holds names no row']
exit=1
```

红了、点名那一行（组 1 / 脚）、退出码 1。这一条也进了 `test_171`（`test_a_wrong_row_is_named`），同一个读法跑两遍：
真表零个 problem，改错的表必须点名那一行。

#### 判据五：`mise run test --tier fast -j 5`

```
[INFO] tier=fast jobs=5 pattern=test_*.py elapsed=53.4s perf=0
[RESULT] passed 683, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full
tier 69 cases …
counts: cases=683 passed=683 failed=0 errored=0 skipped=0 unknown=0 => green
```

683 = 原来的 676 + 这一票的 7 个用例。

#### 第二份样机（`shared-corner-across-parts`）

同一件事在跨材质共用顶点那份样机上再判一次（第 10 帧，方片抬起 1；相机斜着看两块面，`rotation=(0.9239,0,0,0.3827)`）：

```
part_colours: group 0 = 受け材質 (230,25,75)、group 1 = 共有材質 (60,180,75)
画上: (230,25,75) 22080 px、(60,180,75) 12774 px、背景 (63,63,63) 41946 px
```

两行两色，一行一块面。

### 一处说清楚的口径：图上染的是"画它的那一段"，表里的组号就是段号

一个顶点被两个材质的三角形共用时，**部位**（判定读的那一格）归资产顺序里第一个引用它的材质；而**画面**上那个
三角形是被后一个材质段画出来的，所以它拿的是后一段的颜色。两者不矛盾：一个像素归哪一组，问的只能是
"是谁画的"，而部位问的是"这个顶点归谁"。共用顶点那份样机的三角（下标 0、2、3）就落在这一条上：它由
`共有材質` 那一段画出来，所以是 (60,180,75)，而判定把这三个顶点记在 `受け材質` 名下——这两件事各有各的读者。

### 每处新注释的理由（都是"不写下来会看出来像漏了一格/写错"的那种）

1. `src/cpu_render/renderer.h` `RenderRequest::part_colours`：这一格是**调用的参数**、不是显示声明那一格，
   并且窗口那一路每一位都明写 false——不写，后来的人会把它当成又一个显示开关，顺手从 view 里读。
2. `src/cpu_render/renderer.h` `Renderer::draws_part_colours`：为什么问表里的这一格而不是问名字——
   否则加第三个渲染器时这句判断会悄悄撒谎。
3. `src/gpu_render/interface_layer_renderers.cpp`：为什么只有这一格能置 true（cpu 光栅一个材质字段都不读）。
4. `src/gpu_render/render_core.h` `RenderCoreFrame::part_colours`：它是这一批的输入、两个调用方都明写。
5. `src/gpu_render/render_core.h` `part_colours_in_last_batch_`：**为什么这一格就够**（调色板钉死、组号来自
   已在判据里的资产几何），以及少这一格会发生什么（第二次调用拿到第一次的颜色）。
6. `src/gpu_render/render_core.cpp` 改成 `materials_hit` 前那一句：颜色就装在这一族 uniform 里，两种写法是两份字节。
7. `src/gpu_render/render_core.cpp` 写 `uniform[28..31]` 那一句：128 字节块已经放满、关着时四格全 0 所以缓冲不能混用。
8. `src/gpu_render/render_core.cpp` 顶上的材质 uniform 布局注释：块里现在放满了，加第五个字段要连 stride 与
   `model.frag` 的 `Material` 块一起动——这是下一个改这里的人必须知道的那一条。
9. `src/gpu_render/render_core.cpp` `translucent` 那一句：染色那一帧每段都按不透明画（否则混合会把颜色改成
   与表里那一行对不上的数）。
10. `src/gpu_render/render_core.cpp` 跳过条件那三行：形态偏移表**不在**单子里，以及"没有形态的资产没有那张贴图、
    它的每个顶点那一段是 0 条"——不写，下一个人会把它加回去。
11. `src/gpu_render/shaders/model.frag` `part_colour` 与 `main()` 头上那一段：这一条早退让图上每一块颜色只可能
    来自答案那张表（不采贴图、不过 alpha test、不打光），这是"图与表同源"的实现理由。
12. `src/gui/viewport.cpp`：窗口这一路明写"没有表"，以及含糊一次的代价（每拍互相作废一次缓冲）。
13. `src/operators/picture.cpp` `declares_data` 前那一句：声明为什么带着一行。
14. `src/operators/picture.cpp` 拒绝那一段：为什么问渲染器表而不是问名字。
15. `src/operators/picture.cpp` `PartColourRow` / `part_colours_of`：一行是什么、颜色从哪一份来（一处）。

### 新写的英文串（逐条）

- 拒绝（原文）：
  `render_frame: refusing: this renderer ('cpu') draws no part colours: --part_colours is one cell only the gpu renderer reads, while the cpu raster paints every material in one neutral grey, so a picture drawn here would show no group at all; nothing was drawn`
- 参数 help：
  `true = paint every material segment in the colour of its vertex-side group (the material whose triangles own that surface), and answer the table of group, material name and colour the picture was drawn in - the same colour also stands in every run of this build. Only the gpu renderer draws it: the cpu raster draws one neutral grey and refuses this cell by name`
- summary 里加的那一句：
  `With part_colours on, every material segment is painted in the colour of the group its surface belongs to and the answer carries the table that colour came from; the cpu raster is refused by name for that cell.`（并把调用形状改成 `render_frame(output, width, height, device, part_colours)`）
- C++ 与着色器里新加的注释都是英文（上面第 1–15 条）；新增的中文只在测试与票面里（`tests/` 与 `.scratch/`）。
- 日志/拒绝里没有新增任何 CJK 字面量，`src/mmd/names.h` 没动。

### 答案的形状（与票面钉死的那一段逐字对齐）

```
part_colours: [ { group: int, material: string, colour: { red: int, green: int, blue: int } } ]
```

`--api-json` 里就是这一棵（`render_frame.data.fields` 里 `part_colours` 是 list，里面 group/int、
material/string、colour/object{red,green,blue}/int），参数是 `part_colours switch ["true","false"]`、非必填。
包内文档由同一份声明渲染，`api_doc_problems` 那条 data-drift 因此仍然绿（fast 档里有它）。

### 做偏的地方（都要交代）

1. **声明那一栏带着一行**。票尾写「关着的时候这一栏不存在……所以声明里也就没有它」，但 `declares_data` 的签名
   不收参数（`reader(io::DataSink &)`），声明没法随调用变。要让这一栏进文档，声明就得带着一行（与 `try_poses`
   声明 `worst` / `skipped_part_pairs` 是同一条体例）。答案那一侧仍然照票面：关着就没有这一栏。若 tech lead 要
   "声明里也没有"，那条路是给 `declares_data` 加参数，那是另一件事。
2. **多了一格 `Renderer::draws_part_colours`**。票面只要求"cpu 上带它是一次具名拒绝"，我把它放在渲染器表里
   （表答"这一版这个渲染器认不认这一格"），而不是在 `picture.cpp` 里比名字。
3. **取消了 gpu 的"没有形态偏移就不画"那条跳过条件**（见「一处必须交代的修复」）。它不在票面的清单上，
   但没有它这份样机在 gpu 上一个像素都不出。
4. **调色板住在 `cpu_render/`**，不是票面说的"算子层"。理由：两个读者一在算子层（写答案）、一在 gpu 渲染层
   （写 uniform），把它放在任一侧都要另一侧反向依赖；`cpu_render` 是两层都够得到的那一层。
5. **对照表按"一批里的每一段"逐行给**（逐实例、按绘制顺序）。场景里有两份模型时组号会重复出现（票面钉死的
   键名里没有模型那一格）。这一轮的两个样机都只有一份模型，所以判据看不到这一处；若要区分，得给行加一格模型号
   ——那是形状改动，我没有动。
6. **`MMDM_API_VERSION` 没有加**（仍是 46，照票面「这一轮只加这一次号」）。
7. 本机的 gpu 是 `Intel(R) Arc(TM) 130T GPU`，离屏走 D3D11。Vulkan 那条路也跑了一遍
   （`MMDM_RHI_BACKEND=vulkan`，同一份脚本）：`backend: Vulkan`，答案的表逐字相同，画上的像素统计也相同
   （(230,25,75) 59352 px / (60,180,75) 12168 px / 背景 5280 px），所以这一条不是某个后端专有的。
   没有伪造任何读数：两次渲染的字节、答案的表、像素统计都是从产物直接读出来的。
