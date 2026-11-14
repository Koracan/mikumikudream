# 10h 报告：`EditData` 上浮到 `session`

分支 `stageii/10h-edit-data-goes-up`，基线 `9e30ddb5`。

| 提交 | 内容 | 体量 |
| --- | --- | --- |
| `10e77ea5` | 五个文件从 `src/core/` 搬进 `src/session/`：纯 `git mv`，只改它们自己那一行 include | 5 files, +5/−5 |
| `04f583f7` | 46 处 include 点跟着走：43 行改名、3 行删掉（`src/eval/motion_edit.*` 一个名字都不用） | 40 files, +43/−46 |
| `e7d0cf24` | 构建图那条探针把 `src/core/edit_data.h` 钉到它今天在的地方 | 1 file, +1/−1 |
| 本报告 | `.scratch/` 下这一份 `.md` | 1 file |

## 零、六条读数

| # | 判据 | 读数 |
| --- | --- | --- |
| 1 | `git grep -n 'core/edit_data' -- src tests` | **空**（rc=1） |
| 2 | `git grep -ln 'EditData' -- src/core` | **空**（rc=1）；`git grep -n '#include "session/' -- src/core` 也空（rc=1） |
| 3 | `--api-json` 72 / 111 与改前逐字节相同 | **相同**：cli 65719 字节 `2cb8beaa…`、gui 83285 字节 `d275ccc9…`，两份 `cmp` 无输出（第八节的表） |
| 4 | 器械 / fast / self-test / full / pack | 器械 `instrument done steps=483 failures=0`；fast **134** 绿（`20261114T024245Z-fast-j8`）；self-test **383** 绿（`20261114T022516Z-self-test-j8`）；full **196** 绿（`20261114T023953Z-full-j8`，先 `mise run portable-build`）；`mise run pack` 绿（zip `db7889ac…`） |
| 5 | 同一枚 exe、同一输入两次逐字节相同 | **相同**：cli 与 gui 各 `--api-json` 两次，两份 `cmp` 无输出 |
| 6 | `mise run build` / `mise run lint` | 两条都 exit 0；把这一票碰过的 42 个源文件全 touch 一遍重建（100 个 TU），编译输出里 5 条 warning 全都是既有的那一条 `core/persistent_key_map.h:91`（`edit_values.h` 带出来的，11a 的读数里也是它） |

## 一、开工前的量：票面的前提只对了一半

票面的第一条件是"core 自己不用它"，量的方式是名字：

```sh
git grep -ln 'EditData' -- src/core
```

```
src/core/edit_data.cpp
src/core/edit_data.h
src/core/edit_data_write.cpp
src/core/edit_data_write.h
```

与技负量的一样。但**按名字量只回答了"谁写这三个字母"，没回答"谁伸手拿它的东西"**。core 里还有第五个文件伸进 edit_data.h：

```
src/core/edit_delta.h:3    #include "core/edit_data.h"
src/core/edit_delta.h:120      std::optional<ModelValue> model;
```

`ModelAppendDelta` 与 `ModelRemoveDelta` 各带一份 `ModelValue`，而 `ModelValue` 只在 edit_data.h 里 —— 是完整类型，`std::optional` 不许前置声明。所以把四个文件搬走之后，core 里会剩一个**既编不过、又只能靠 include 会话层的头才编得过**的文件。后者是把层序说谎反过来演一遍，比今天更糟。

三条出路，与票主确认后取第二条：

1. `core/edit_delta.h` 改 include `session/edit_data.h` —— 判据 2 字面能过（core 里没有 `EditData` 这个拼写），但 core→session 的依赖成了新的谎言。否。
2. `edit_delta.h` 跟着搬进 `src/session/`。理由不是顺手：见第三节。
3. 把 `ModelValue` / `ModelRecord` 留在 core、只把 `EditData` 那个类切出去 —— 要拆头拆实现，"任何一行实现都不许动"当场破，而且 `core/edit_data.h` 会变成一个没有 `EditData` 的 edit_data.h。否。

## 二、五个文件（票面写四个）

`edit_delta` 只有头，没有 .cpp：`git ls-files | grep edit_delta` 只有 `src/core/edit_delta.h`，`git grep -n 'EditDelta::' -- src` 也空（没有类外定义；`edit_delta_text` 的实现本来就在 `src/session/undo.cpp`，它没搬家）。

| 旧路径 | 新路径 | 行 | 字节（旧 → 新） | 改了几行 |
| --- | --- | --- | --- | --- |
| `src/core/edit_data.h` | `src/session/edit_data.h` | 107 | 4128 → 4128 | 0 |
| `src/core/edit_data.cpp` | `src/session/edit_data.cpp` | 118 | 4650 → 4653 | 1（自己那一行 include） |
| `src/core/edit_data_write.h` | `src/session/edit_data_write.h` | 129 | 5201 → 5207 | 2（两行 include） |
| `src/core/edit_data_write.cpp` | `src/session/edit_data_write.cpp` | 510 | 23381 → 23384 | 1（自己那一行 include） |
| `src/core/edit_delta.h` | `src/session/edit_delta.h` | 162 | 4446 → 4449 | 1（自己那一行 include） |

命名空间一个都没动：这批类型从头到尾住扁平的 `mmdm`，`core` 只是目录名。所以这一票没有"换命名空间"那一半，只有"换目录"。

## 三、为什么 `edit_delta` 必须一起走

- `EditDelta` **就是 `EditStack` 那一格里的账**：`src/session/undo.h` 存 `std::vector<EditDelta>`，`EditStack::note_the_delta_of_this_scope` 收的就是它，`unclaimed_deltas()` 交出来的也是它。会话的三份值是 `EditData` / `View` / `EditStack`；账记在那个值里，却住在最底层 —— 与 `EditData` 住在那里是同一笔账。
- 搬之前 core 里读 `edit_delta.h` 的**只有一个**文件：`core/edit_data_write.h`，它自己也搬。
- 搬完 `git grep -ln 'edit_delta' -- src/core` 为空。**core 零读者**这件事是"搬得对"的证据（不是"搬得动"的副产品）：它说明 `EditDelta` 在 core 里从来没被谁需要过，只是被 `EditData` 的位置连带着留在了那里。
- 方向也对：`edit_delta.h` 的其余读者全在 session 之上 —— `operators/answer.h`、`session/row_model.h`、`session/undo.h`、`operators/write_gates.h`。

## 四、纯搬家：可复算的证明

把今天的五个文件里 `session/` 那几处 include 路径改回 `core/`，与基线那一份 `git show 9e30ddb5:<旧路径>` 比字节：

```sh
python - <<'EOF'
import subprocess
pairs = [
 ("src/core/edit_data.h","src/session/edit_data.h"),
 ("src/core/edit_data.cpp","src/session/edit_data.cpp"),
 ("src/core/edit_data_write.h","src/session/edit_data_write.h"),
 ("src/core/edit_data_write.cpp","src/session/edit_data_write.cpp"),
 ("src/core/edit_delta.h","src/session/edit_delta.h"),
]
for o, n in pairs:
    a = subprocess.run(["git","show","9e30ddb5:"+o],capture_output=True).stdout
    b = open(n,"rb").read()
    for h in (b"edit_data.h", b"edit_data_write.h", b"edit_delta.h"):
        b = b.replace(b'#include "session/'+h, b'#include "core/'+h)
    print(n, len(a), len(b), "same" if a == b else "DIFFERENT")
EOF
```

```
src/session/edit_data.h 4128 4128 same
src/session/edit_data.cpp 4650 4650 same
src/session/edit_data_write.h 5201 5201 same
src/session/edit_data_write.cpp 23381 23381 same
src/session/edit_delta.h 4446 4446 same
```

五份全部逐字节相同。搬过去只多了五行 include 路径，一个实现行、一个类体、一句注释都没动。

## 五、include 点清单

改前 `git grep -n -e '#include "core/edit_data' -e '#include "core/edit_delta' -- src tests` = **51 行 / 44 文件**。按头分：`edit_data.h` 31 行、`edit_data_write.h` 15 行、`edit_delta.h` 5 行。

其中 5 行在五个文件自己身上（随搬家那条提交改），**46 行 / 40 文件在外**（第二条提交）：43 行改名，3 行删掉。

票面写的"28 处 include 点"数的是其中一份：外部的 `core/edit_data.h` 那一行正好 **28 行 / 28 文件**。全量是 46 行 —— `edit_data_write.h` 还有 14 行，`edit_delta.h` 还有 4 行。

| 文件 | 改前 | 改后 |
| --- | --- | --- |
| `src/cli/script_entry.cpp` | `core/edit_data.h` | `session/edit_data.h` |
| `src/cli/session_gesture.cpp` | `core/edit_data.h` | `session/edit_data.h` |
| `src/eval/motion_edit.cpp` | `core/edit_data_write.h` | 删（一个名字都不用） |
| `src/eval/motion_edit.h` | `core/edit_data.h`、`core/edit_delta.h` | 删（一个名字都不用） |
| `src/gui/interface_viewport.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/answer.h` | `core/edit_data.h`、`core/edit_delta.h` | `session/edit_data.h`、`session/edit_delta.h` |
| `src/operators/camera_family.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/edit_writes.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/edit_writes_internal.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/export_family.cpp` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/gizmo_collapse.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/gizmo_machine.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/gizmo_machine_detail.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/gizmo_takeover.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/history_family.cpp` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/key_writes.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/loaders_family.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/model_files.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/model_graphs.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/picture.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/record_writes.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/rig_family.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/row_model.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/scene_family.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/value_writes.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/values.cpp` | `core/edit_data_write.h` | `session/edit_data_write.h` |
| `src/operators/values.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/viewport_scene.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/world.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/world_key.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/operators/write_gates.h` | `core/edit_data.h`、`core/edit_data_write.h` | `session/edit_data.h`、`session/edit_data_write.h` |
| `src/operators/writing_family.cpp` | `core/edit_data.h` | `session/edit_data.h` |
| `src/session/asset_cache.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/session/model_assets.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/session/row_model.h` | `core/edit_data.h`、`core/edit_delta.h` | `session/edit_data.h`、`session/edit_delta.h` |
| `src/session/session.h` | `core/edit_data.h` | `session/edit_data.h` |
| `src/session/undo.h` | `core/edit_data.h`、`core/edit_delta.h` | `session/edit_data.h`、`session/edit_delta.h` |
| `tests/probes/probe.h` | `core/edit_data.h` | `session/edit_data.h` |
| `tests/probes/probe_the_edit_writes.cpp` | `core/edit_data.h` | `session/edit_data.h` |
| `tests/probes/probe_the_gesture_writes.cpp` | `core/edit_data.h`、`core/edit_data_write.h` | `session/edit_data.h`、`session/edit_data_write.h` |

include 的**次序一处没动**：`.clang-format` 的 `SortIncludes: Never` 与它那句"次序在这个仓库里有话要说"管着这条，改名只改那一行的字。

### `src/session/asset_cache.h` 那一行：改指了，但它也是死的

按名字量，`session/asset_cache.h` 从 edit_data.h 里一个名字都不用 —— 它和 eval 那两处一样是历史遗留。它没删的理由只有一个：它自己就在 session 层，改指是合法的，删不删是另一件事（隔壁 `eval` 那两处没有这个选项，见下节）。这一行是"改指"里唯一一行改完仍然没人用的。

## 六、`eval` 那三行是删，不是改指

`src/eval/motion_edit.{h,cpp}` 今天 include 的这两个头里，**一个名字都没用到**：

```
EditData / ModelValue / ModelRecord / EditDelta / 13 个写门函数 / 10 个 Write 结构  —— 全部零命中
```

它们用的 `MotionValue`、`ControllerKeyframe`、`IkKeyframe` 由它们已经 include 的 `core/model_asset.h` 提供（那份头 include `core/key_types.h` 与 `core/edit_values.h`）。

而 eval 在 session **下面**（`src/eval/CMakeLists.txt`：`target_link_libraries(mmdm_eval PUBLIC mmdm_core mmdm_io mmdm_physics mmdm_cpu_render)`，`mmdm_session` 反过来链 `mmdm_eval`），所以这两处**不能**改指 —— 改指就是 eval→session 的反向依赖。**一个不用的 include 在层序上仍然是一条依赖**，那就删掉。这是全票唯一三行"删"而不是"改名"的地方。

## 七、构建图那条探针钉的路径

`tests/test_run_all_stale_guard.py` 的 `test_the_real_graph_attributes_sources_and_headers_per_binary` 钉着一份头文件路径，用来证明"头是从 `-t deps` 填进来的，不是 `-t inputs` 里捡的"。它钉的是 `src/core/edit_data.h` —— 文件搬走之后那条断言红了（`cases=383 passed=382 failed=1`）。

它红的是**路径**，不是产品。那一条改成 `src/session/edit_data.h`，判据本身一个字没改（任何一份真头都能证明同一件事，改完 15/15 绿）。这不是"删掉一条红了的测试"：它抓的东西今天仍然成立，只是它点名的那个文件换了房子。

## 八、判据 3：`--api-json` 逐字节

改前那一份是同一棵树在 `9e30ddb5` 上 `mise run build` 打出来的两枚 exe 自己答的（`build/baseline-10h/`，两枚 exe 也在那里）；改后是这一版的同两枚拿同一份输入答的。

| 命令 | 改前 | 改后 | `cmp` |
| --- | --- | --- | --- |
| `./build/mmdm.exe --api-json` | 72 条，65719 字节，`2cb8beaaf754cc5197bc071f71ed0cf82947be26e10bf8bd1c7940934cfa4fc4` | 同左 | 无输出 |
| `./build/mmdm_gui.exe --api-json` | 111 条，83285 字节，`d275ccc9a663028ff891becedbb2dc78771269d268ebefbf2894e3b12b4b1ae5` | 同左 | 无输出 |

（gui 那一条要把 `.dsh/qt/6.11.2/msvc2022_64/bin` 放进 `PATH`，否则进程起不来，退出码 127 —— 那是 Qt 的事，不是这一票的事。）

同一枚 exe 同输入两次：cli 与 gui 各跑第二遍，两份 `cmp` 无输出。三档测试的 `exe-sha256` 与两次 `--api-json` 的那枚是同一枚（`b116cad8ca12b7be51e12c79b9579b2cd44e685ce77124a7a3421aa10ed1421b`），报告这条读数是这一点上的自洽：换的是源码位置，不是二进制。

## 九、没动的东西

- 命名空间：仍是扁平的 `mmdm`，一个 `namespace` 行都没改。
- `core/edit_values.h`、`core/key_types.h`、`core/merkle.h`、`core/project_value.h`、`core/persistent_{key_map,vector}.h`：一行没动（它们本来就在该在的地方）。
- 两张 `CMakeLists.txt`：没动。两边的源文件都是 `file(GLOB ... CONFIGURE_DEPENDS "*.cpp")`，文件换目录就自动跟着走。
- `.clang-format`、`scripts/lint/source_hygiene.py`：没动。
- 主检出：只读，一个字节没写；`git stash` 一次没用过。
(End of file - total 201 lines)
## 十、读数的出处

- fast：`build/test-results/20261114T024245Z-fast-j8.txt` —— `cases=134 passed=134 failed=0 errored=0 skipped=0 unknown=0 => green`，`@e7d0cf24`，`dirty=yes`（唯一未提交的是本报告），`exe-sha256=b116cad8…`。
- self-test：`build/test-results/20261114T022516Z-self-test-j8.txt` —— 383 / 383，同一个 `@e7d0cf24` 与同一枚 exe。
- full：`build/test-results/20261114T023953Z-full-j8.txt` —— 196 / 196，同上。
- 器械：`./build/shadow_tree_runs.exe`，最后一行 `instrument done steps=483 failures=0`，退出码 0。
- pack：`build/dist/MikuMikuDream-0.1.0-win64-portable.zip`，77 entries，29472848 字节，`db7889acf7fee9e5c50ff46330d2d4c8fc0ebf6452cd54f0ba7be252ce0933ee`。
- `--api-json` 两份对照片：改前 `build/baseline-10h/{cli,gui}.json`（连同两枚基线 exe），改后 `build/after-10h/{cli,gui}.json`。

一条中途红过又变绿的：`--tier self-test` 第一次跑（`20261114T021729Z`，`@04f583f7`）是 382/383，红的是第 7 节那条钉路径的探针；改完那条路径跑 `--pattern test_run_all_stale_guard.py` 15/15 绿，再跑整档 383/383。
