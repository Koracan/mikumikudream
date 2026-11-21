D:\Koracan\source\cpp\mikumikudream\.dsh\wt\glsl-integrate\.scratch\vulkan-glsl\issues\06-the-decision-and-the-readings-are-written-down.md
1	# 06: 决定与读数写下来，旧话术清干净
2	
3	**What to build:** 这次迁移在文档与代码里都不再有第二个来源：构建文档记住 qsb 与 Vulkan 头的来源，渲染那一份词汇表若加词只加一处，着色器文件在源码卫生 lint 里的射程写明，代码里"只在 D3D11 上成立"的注释与默认值消失或被改对。
4	
5	**Blocked by:** 05
6	
7	**Status:** resolved
8	
9	- [x] 构建文档记下 qsb 从哪来（Qt 的模块，构建期）、Vulkan 头从哪来（vendored，configure 期断言）—— 逐句对过代码，configure 红那次真跑过（§1）
10	- [x] 渲染词汇表若加词只加一处，不加就不加 —— 加的词是**后端**，只有 `docs/glossary/rendering.md` 一处；没有第二个词要加（§2）
11	- [x] 源码卫生 lint 对着色器文件的射程写明（纳入或明写不纳入的理由），不留"看起来扫过"的假象 —— 后缀表纳入 `.vert` / `.frag`，整树与提交口各一条反证（§3）
12	- [x] 代码里不再有点名 HLSL 或 D3DCompile 的拒绝文本与注释 —— 扫过一遍，`src/` 里剩下的 `HLSL` 字样只有烘制目标那一行命令与 Qt 的变体枚举，没有一处是文本或注释（§4）
13	- [x] 代码里不再有"可覆写缓冲只在 D3D11 上成立"这种以后端名当能力的判断（要么改成能力，要么写明为什么不是）—— 每拍缓冲按版本复用；剩下的一处按后端名分岔的是平台插件，理由在票 02（§4）
14	- [x] `mise run build` 与已有的快档判据在 Windows 上仍是绿的 —— build rc 0，快档 240/240（§5）
15	
16	## Comments
17	
18	这一票的读数都在 Windows / Intel Arc 130T、702×643、`.dsh/tda/miku.pmx` 第 0 帧上取。
19	下面每条都带那条命令或那个文件；值只在脚本与票面，不进产物。
20	
21	### 1. 构建文档的两处来源
22	
23	qsb 从哪来：`docs/build/qt-gui.md` §0 的 pin 表那一行说它是钉住的 Qt 的一个模块（`qtshadertools`）、只在构建期用；§3 说 `qt_add_shaders` 收 `src/gpu_render/shaders/*.vert|*.frag`，每个 stage 一份 `:/shaders/<文件>.qsb`，变体必须显式点名。
24	与代码对过：
25	
26	- 模块的唯一来源是 `tools/verify_qt.py` 的 `QT_MODULES = ["qtshadertools"]`（`QT_ARCHIVES` 里没有它——aqt 会把写进 archives 的模块静默丢掉）。
27	- `src/gui/CMakeLists.txt:38-48`：glob 出的六个 stage 文件、`PREFIX "/shaders"`、`NOGLSL NOMSL HLSL 50`。资源名在代码里就是 `:/shaders/wire.vert.qsb` 这一种写法（`src/gpu_render/wire_lines.h:20`）。
28	- 六份包各两个变体：`qsb -d build/src/gui/.qsb/*.qsb` 逐份答 `Has 2 shaders: SPIR-V 100 [Standard] / HLSL 50 [Standard]`。
29	- 缺 `Qt6::qsb` 是 configure 红那一条在 `cmake/mmdm_qt.cmake:59-64`（`FATAL_ERROR`），文档点的是这个文件。
30	
31	Vulkan 头从哪来：`docs/build/vendor-refs.md` §2 第一行说它是 vendored 进仓库的那一份、构建期接进 include 路径、configure 期断言它在。
32	与代码对过：`src/gui/CMakeLists.txt:59-67`（`MMDM_VULKAN_HEADERS` → `if(NOT EXISTS .../vulkan/vulkan.h)` → `FATAL_ERROR` → `target_include_directories`），注释里那句机制也对：Qt 的 rhi 头用 `__has_include(<vulkan/vulkan.h>)` 决定要不要声明 `QRhiVulkanInitParams`，所以这条路决定"这一版有没有 Vulkan"。
33	
34	configure 红真跑过一次（不是读代码推的）：把 `third_party/vulkan-headers/include/vulkan/vulkan.h` 临时改名，`MMDM_BUILD_DIR=build/cfgprobe mise run build` → `configure rc=2`，红在 `the vendored Vulkan headers are missing: …/vulkan/vulkan.h is not there, so this build would silently come out without Vulkan. Fetch them with \`mise run fetch_vendor_refs\`.`；文件放回（1620 字节，`git status` 干净）后 configure 就绿。
35	
36	### 2. 渲染词汇表
37	
38	只加了一个词：`docs/glossary/rendering.md` 的 **后端 (Backend)**（gpu 渲染器把这一帧的像素交给的那个图形 API：D3D11、Vulkan；它不是渲染器、不是渲染设备、也不是显卡/适配器/驱动）。它与代码一致：能画出图的那两条路是 `RhiBackend::Direct3D11` 与 `Vulkan`，`make_verified_rhi` 对其余的当场以 unavailable 拒绝（`src/gpu_render/viewport_rhi.cpp:390-392`）。
39	
40	没有第二个词要加：这次新长出来的东西要么已经有词（渲染帧、渲染设备、显示选项、材质段、灰模、渲染下限），要么是构建域的词（`.qsb`、qsb），要么是判据手法而不是产品语言（"两臂"）。`GLOSSARY-MAP.md` 的渲染那一行是"这一份装什么"的概括，不是词条索引（它本来也没逐条列全：材质段、灰模、渲染设备都不在那一行里），所以没动它——动它就是给一句话配一份要同步的清单。
41	
42	### 3. lint 的射程
43	
44	射程只有一处：`scripts/lint/source_hygiene.py` 的 `SOURCE_SUFFIXES = (".c", ".cpp", ".h", ".hpp", ".vert", ".frag")`。pre-commit 钩子不再自己筛文件（它只筛 clang-format 能碰的 C/C++），"这次提交里哪些文件要过这两条规则"由那张表决定（`scripts/githooks/pre-commit` 现在的注释与调用就是这一句）。
45	
46	两条反证都真跑过：
47	
48	- 整树：临时写 `src/gpu_render/shaders/_lintprobe.vert`，第二行是 `// 票 06 says this line must not be here` → `python scripts/lint/source_hygiene.py --all` rc 1，命中 `src/gpu_render/shaders/_lintprobe.vert:2: comment: 票 06`；删掉探针后同一条命令 rc 0。
49	- 提交口：同一个探针 `git add` 之后跑 `sh scripts/githooks/pre-commit` → rc 1，同一行命中，钩子拒绝这次提交；之后 `git reset` + 删文件，`git status` 干净。
50	
51	`mise run lint` rc 0（整树 + `src/gui/qml` 的 65 处 backend 调用）。
52	
53	### 4. 旧话术扫过一遍
54	
55	`grep -rn -i 'hlsl\|d3dcompile' src/` 只剩两处，都不是文本、也不是注释：
56	
57	- `src/gui/CMakeLists.txt:47` 的 `HLSL 50`：烘制目标本身。规格要求把它显式列出来（qsb 6.11 不点名就只出 SPIR-V），它没有第二种拼法。
58	- `src/gpu_render/shader_source.cpp:49` 的 `QShader::HlslShader`：Qt 的变体枚举，装载时用它判"包里有没有这一份"，两臂共用同一条检查。
59	
60	这一票之前那一版的 CMake 注释还把这个目标名当注解抄了一遍（"只出 SPIR-V 与 HLSL 50"），已改成"变体必须逐条点名：qsb 6.11 不点名就只出 SPIR-V，而两个后端各要一份（GLSL/ES 不在这次射程内）"——目标名就在下面那三行命令里，注释不必再抄。
61	`Direct3D 11` 还出现在装载失败的拒绝里（`shader_source.cpp:57`），那是规格要的具名拒绝：点名缺的是哪个后端的变体，不是把责任推给编译器。
62	另有六处注释点名 Direct3D 11，说的都是可以查的事实：包里有哪两个变体（`wire_lines.h:19`、`bone_overlay_layer.cpp:31`、`render_core.cpp:82`、`viewport_rhi.h:15`——`qsb -d` 逐份可查），以及绕序那次两臂都量过的读数（`render_core.cpp:77`、`clip_space.h:10`）。它们不是"只在它上面成立"的前提。
63	
64	后端名当能力用：扫过 `RhiBackend` 的每一处使用，只剩一处按后端名分岔，而且不是这一种错误：
65	
66	- `src/gui/script_entry.cpp:30` 把 `backend.backend == RhiBackend::Vulkan` 传给 `start_on_offscreen_platform_unless_one_was_named`。它选的是 Qt 的平台插件，而"这枚插件有没有 `createPlatformVulkanInstance`"只能问插件本身，插件又要先选出来才存在——这一步之前没有可以问的对象。所以这不是"把能力写成名字"，是"名字在能力存在之前"；票 02 的 Comments 已经记着它和它的后果（vulkan 跑先把机器自己的平台排在前面，offscreen 垫底）。
67	- 其余出现后端名的地方都是名字在干活：名字↔枚举两张表（`viewport_rhi.cpp:92-142`、`scene_graph_backend.cpp`）、每张后端各要一份 `*InitParams` 的 switch（Qt 的类型要求）、`viewport_rhi.h:17-25` 按平台给的默认值（规格要的"离屏默认按平台给"）。
68	- 裁剪空间读 `QRhi::isYUpInNDC()`（`clip_space.h:10-12`、`render_core.cpp:222`），每拍缓冲读资源自己的版本（`render_core.cpp:562-624`），形态偏移表的采样器是它自己那一枚（`texture_table.h:53`）——三处都是事实，不是名字。
69	
70	### 5. build 与快档
71	
72	`mise run build` rc 0；`mise run test --tier fast` → `cases=240 passed=240 failed=0 errored=0 skipped=0 unknown=0`（`20261121T143556Z-fast-j8`）；`mise run test --tier self-test` → 387/387（`20261121T143752Z-self-test-j8`）。
73	
74	### 6. 全量档那一趟（归档自己的判定）
75	
76	第一次跑不起来，红在打包前置（`pack_portable.py` 的 stage），一句话：
77	
78	    [FAIL] i18n/catalog.tsv has readme.walkthrough.note.build_controllers but the action listing does not (was that entry removed?)
79	
80	- 是什么：目录里还留着 `build_controllers` 这一条动作的六行文案（label、tip、readme 注各两种语言），而菜单表（`src/gui/action_table.cpp`，31 行）与程序自己报出来的动作清单里都没有这个动作了。那个动作由主干的"约束图搬出编辑数据"那次工作撤掉，文案没跟着走。
81	- 不是我的、也不是这次迁移的：分叉点 dc7ad227 上 `src/gui/action_table.cpp` 是 31 行、`i18n/catalog.tsv` 有 32 条 `action.` 键，歪在 `build_controllers` 这一格；`git diff dc7ad227..HEAD -- i18n/catalog.tsv src/gui/action_table.cpp` 为空（这次迁移一个字没碰这两份）。主干自己后来在 `623d2b62`（i18n: 删掉指向已退场算子的三条文案）删的正是这六行——本分支分叉早了一步。
82	- 处置：照抄主干那一份删除（把 `623d2b62` 对 `i18n/catalog.tsv` 的那份 diff 直接 `git apply` 到本树），六行删掉，动作与文案又是 31 对 31。理由不是"让判据变绿"，是主语已经不存在（AGENTS.md 的那一条），加上这一票要的是归档自己的判定真的跑完一次。
83	- 之后：`mise run test --tier full -j 14` → `cases=302 passed=302 failed=0 errored=0 skipped=0 unknown=0`，rc 0；提交之后在干净树上又跑一次，同一组数（`20261121T144218Z-full-j14`，dirty=no，EXE sha256 `9da029c0…`；那一趟跑的树与这次提交只差本票面末尾这一段文字，提交随后 amend 进来）。302 = 快档 240 + 只有全量档才跑的 62。没有失败，因此没有"我的 / 迁移的 / 分叉前就有"的分类要写；唯一红过的那一格是上面那条前置，分类是**分叉前就有、主干自己已修**。
84	- 打包模块读什么（它们就是"包内文件不变"的证据）：test_11 解包、读 `manifest.json`（每个文件的路径、大小、sha256）并与整棵包一一对上、判 zip 可复现；test_08 把包里每个 Qt 文件对 windeployqt 的候选名单对账；test_09 包里只许有一份 vcruntime；test_48 三份交付物的字节里没有测试注入；test_34 包内 Python API 文档与 `--api-json` 对账；test_37 包内 README 的端口那一节逐条对通知 id；test_16 包里窗口路径与退出码。它们的原料是 `common.walk_files()` 走出来的文件集合、`check_forbidden` 的禁入名（`d3dcompiler_47.dll`、`dxcompiler.dll`、sqldrivers 等）与 `dependency_closure` 逐份二进制读的导入表。
85	
86	### 7. 读数对照表
87	
88	基线是分叉点 dc7ad227 上记的那一份；"现在"这一列是这棵树上的读数。
89	
90	| 读数 | 分叉点 | 现在 | 谁动了它 |
91	|---|---|---|---|
92	| 快档 | 234 passed / 0 failed（integration 树 `20261121T100126Z-fast-j8`） | 240 passed / 0 failed | 主干自己的那 6 条用例 `test_101_the_graph_leaves_the_edit_data` 在迁移期间被合进集成分支（同一棵 integration 树在 `20261121T103838Z-fast-j8` 变 240，模块表只多这一条） |
93	| 自检档 | 387 passed | 387 passed | 没动 |
94	| D3D11 GPU 帧 | 1354969 字节 sha256 `f47adea578ab539806a828b4eb5d881f1aff95ea88edd1c669d47c4df20e2ede` | 同字节、同 sha256 | 没动：着色器换了源，这一臂的字节一个都没变 |
95	| Vulkan 臂 GPU 帧 | 分叉点上没有这一臂 | sha256 `513c037a02cccf0d400954fa523727c850b2715d18e6f834c962df1917dd9ca7`，与 D3D11 臂 365/451386 像素有差（363 个线、2 个差 1 个通道单位） | 这次迁移新长出来的那一臂：`.qsb` 装载、裁剪空间在矩阵层补、CW 正面两臂同数 |
96	| 算子表 | `mmdm.api/21` | `mmdm.api/23` | `/22` = window 的答案多一格 `backend`（`9f8e730f`）；`/23` = `render_frame` 多两格每拍读数（`f5d2e969`） |
97	| `mmdm_gui.exe` 导入表 | 21 项 | 21 项（Qt6×5、python314、WS2_32、KERNEL32、MSVCP140、VCRUNTIME140(_1)、9 枚 api-ms-win-crt-*） | 没动：qsb 只在构建期，包里没多一个 DLL（dumpbin 经 `tools/portable_common.py` 读） |
98	
99	两臂的取法同一条命令：`MMDM_RHI_BACKEND=d3d11|vulkan ./build/mmdm_gui.exe python - -- <arm>`，脚本就三句（`new_project` / `add_model(.dsh/tda/miku.pmx)` / `render_frame(device=gpu, 702, 643)`）。
100	D3D11 臂与迁移前那份基线 PNG（`pngdiff.py <baseline-d3d11.png> model-d3d11.png`）答 `"identical": true, "differing_pixels": 0`。
101	
102	### 8. spec 的 Out of Scope 逐条
103	
104	**Metal、D3D12、OpenGL/GLES 后端（含 GLSL 100 es 烘不出顶点阶段 texelFetch）。** 六个 stage 的包各只有两个变体：`qsb -d build/src/gui/.qsb/*.qsb` 对每一份都答 `Has 2 shaders: SPIR-V 100 [Standard] / HLSL 50 [Standard]`；`src/gui/CMakeLists.txt:41-48` 里只有 `NOGLSL NOMSL HLSL 50` 三行，没有 MSL、也没有 GLSL/ES 变体可烘。视口对 OpenGLES2 直接以 unavailable 拒绝（`viewport_rhi.cpp:390-392`）。形态偏移表仍是 RGBA32F 纹理 + texelFetch（`src/gpu_render/shaders/model.vert`），通路没换。
105	
106	**任何观感的改动。** D3D11 臂的 PNG 1354969 字节 sha256 `f47adea5…`，与迁移前那份基线 PNG 逐像素相同：`pngdiff.py` 答 `identical: true`、0/451386。Vulkan 臂的 365 个像素差全部有账：363 个落在网格/坐标轴的直线上（直线光栅化规则属于图形 API，票 02），2 个各差 1 个通道单位（生成的 HLSL 把 `normalize(vec3(0.35,0.80,-0.45))` 折叠一次，票 04）。模型与材质两臂逐像素相同，toon/球面/高光/环境色/轮廓一个字节没动。
107	
108	**CPU 渲染器。** `git diff dc7ad227..HEAD -- src/cpu_render` 只有一个 hunk（+4 行）：两个渲染器共用的答案形状（`RenderImage`）多了 `created_beat_buffers` 与 `uploaded_bone_matrix_bytes` 两格，默认 0。`src/cpu_render/{raster,skinning,vertex_format,texture_cache}.cpp` 与 `material_segment.h` 一个字节没动；那两格只有 gpu 那一侧写（`src/gpu_render/offscreen_frame.cpp:261-262`），cpu 那一侧一处也没有（`grep -rn 'created_beat_buffers' src/cpu_render` 只命中声明处的 `= 0`）。灰模那条路没碰。
109	
110	**便携包的白名单与依赖清单。** `git diff dc7ad227..HEAD -- tools/ mise-tasks/` 为空：白名单、打包脚本、依赖清单一个字没动。全量档的打包前置与包内判据真跑过这棵树（见 §6 末段的清单）。把这棵树打出来的包与迁移前那份包（主检出 `build/dist/stage`）逐条对：文件集合**完全相同**，305 对 305，双向都没有多一个少一个；包里 `.qsb` 零个。差字节的只有四份：两份 exe（构建）、两份由 `--api-json` 生成的 API 文档（答案多了那几格）；两份许可正文归一化行尾后逐字节相同（本工作树是 CRLF，迁移前那份包是 LF）。
111	
112	**性能优化。** 没有做。唯一的性能读数就是规格故事 16 要的那两格：`render_frame` 的答案多 `created_beat_buffers` 与 `uploaded_bone_matrix_bytes`（`src/operators/picture.cpp:248-249`；`--api-json` 里两处都在，schema `mmdm.api/23`），而每拍缓冲的判断是一条按版本复用的规则（`render_core.cpp:562-624`），不是后端名。`git diff dc7ad227..HEAD -- benchmarks/ mise.toml tools/bench.py` 为空。票 05 的两拍读数仍是它唯一的性能账：第 2 拍两臂都新建 0 条、各传 13248 字节。
113	
114	### 9. 还开着的（不在这一票射程里，也没有被这一票关掉）
115	
116	- Vulkan 验证层没跑过：这台机器上没有 Khronos 验证层，票 05 的第三条因此仍开。这一票没有把它变成绿的，也没有拿别的读数冒充它。
117	- 半透明那一档在出货代码上测不出来（没有形态的实例会被跳过，而这批资产里凡半透明材质都没有形态）：既有缺陷，票 05 的第二条记着；按"只搬不算"没有顺手改。
118	- 平台插件那一处按后端名分岔：留着，理由在 §4 与票 02 的 Comments。
(End of file - total 118 lines)

### 收口之后又追了一次主干（分支尖端 604d8dba）

上表的读数取自 `e2f4308a` 那一棵。之后把主干再一次合进本分支（`180740c8`，主干多了六个提交：时间视图优化、实时预览跳帧、拖拽判据、i18n 三条文案、算子表整理收尾），两臂的画面一字节没动（d3d11 f47adea5…、vulkan 513c037a…），并在合并后的树上重跑：

| 读数 | 合并前 | 合并后（604d8dba） |
|---|---|---|
| 全量档 | 302 / 0 | **307 / 0**（主干那六个提交多了 5 条全量档用例） |
| 自检档 | 387 / 0 | **387 / 0** |
| 快档（全量档里那一族） | 240 / 0 | 240 条全绿 |
| 两臂 D3D11 / Vulkan | f47adea5 / 513c037a | 同左，逐字节未动 |

合并带进来两处**主干自己红着**的地方，都按"主语已不在"的口径处置，各自单独一个提交：

- `6e632178`：主干加了菜单项 `edit_start_frame`，却没给它 `readme.walkthrough.note.edit_start_frame` 那两句，打包前置因此拒绝出判（整趟一条用例都没跑）。补上 en / zh 两句。
- `604d8dba`：主干新加的 `tests/test_102_a_drag_follows_the_pointer.py` 自己算了一次 `hashlib.sha256`，自检档里那条"sha256 只有一份实现"的守卫因此红。改成走 `tools/hashing.py`，判据语义不变。

这两处都不是这次迁移造成的（`git log --oneline -- <那两份文件>` 指的都是主干的提交），记在这里是因为它们挡在"这棵树能不能给出判"的路上。
