# 18: 读 C++ 见证里的几何阈值（test_160 / test_194）

**What to build:** `audit-03-remaining.md` §11 说 test_160 / test_194 的几何阈值藏在 `tests/*.cpp` 见证里。读那两份见证，判断阈值是不是"今天实现量出来的"；是就改成同跑两臂之差或规范界，并在 Python 侧能红；不是就写清为什么是产品目标。

**Status:** done
**Type:** research + fix
**Worktree:** `.dsh/wt/tc18`（branch `test-cleanup/18-witness-thresholds`）
**Files:** `tests/test_160*`、`tests/test_194*` 及它们用的 `tests/*.cpp` 见证。其它文件禁止改。
**Depends on:** 无

- 只碰这两个模块与它们的见证；不动别的 C++ 见证。
- 若阈值是实测值：改成规范 / 相对关系；跑对应模块并给产品级反证。
- 若阈值是规范或产品目标：在票里写清依据，不改。

## 结论

一句话：这两个模块没有 `tests/*.cpp` 见证 —— §11 的定位错了。两份模块的几何全部来自产品自报的读数（`pixel_of` 的像素、`time_view` 的 `px_per_frame` / `x` / `line_x`），唯一抄了今天实现里那个数的是 `test_194` 的 `DEFAULT_ZOOM = 8`。它已改成同一次跑内"第一份会话自己的默认 vs 第二份会话"的两臂之差；`test_160` 一处几何也没抄，判据不改（只把它 `pixel()` docstring 里那句过头的话改对，见 §2b）。

## 0. 前提纠正：这两份模块没有 `tests/*.cpp` 见证

- `tests/*.cpp` 一共 10 份，逐份的读者：`test_12` / `test_32` / `test_122` / `test_123` / `test_142` / `test_176` 的同名模块、`window_entries_report.cpp`（`test_87` / `test_88` / `test_89` / `test_141`）、三份 `witness_*.cpp`（`test_144` / `test_148`）。
- 这两份模块里没有一处提到上面任何一份文件、或它们编出来的 exe；它们 import 的 `test_13_gui_shell`（`gui_environment` / `text_of`）与 `tmp_root` 都是纯 Python。
- 它们真正走到的 C++ 是产品自己的窗口探针：`mmdm_gui.exe python --script` 打 `[PIXEL-OF]` / `[GIZMO]` / `[STEP]` 行（`src/gui/window_probe.cpp`），`test_194` 读 `time_view` 算子的答案。几何常量住在 `src/`：`src/session/gizmo.h` L96-97（手柄 90 px、命中容差 8 px）、`src/gui/time_view.h` L141（默认缩放 8 px/帧）。`src/` 不在本票 Files 里。

## 1. 逐值裁决

| # | 位置 | 值 | 来源 | 动作 |
|---|---|---|---|---|
| 1 | `test_160` L47-48 | `MODEL` / `BONE = 1` | 资产（`assets/fixtures/single-joint-pendulum.pmx`，骨 #1） | 留 |
| 2 | `test_160` L49 | `EMPTY_PIXEL = (20.0, 20.0)` | 输入 + 前提。本次读数：pivot 像素 `(349, 474.15036)`、视口 698x543，两点相距 560.8 px；手柄线段最长 90 px，所以这个点离任何手柄至少 470.8 px，远在 8 px 容差之外 —— 它是"空处"，不是边界实测值 | 留（重钉法见未决 2） |
| 3 | `test_160` L50 | `DRAG_PIXELS = 20.0` | 输入幅值，只用来"移动过"，不与任何容差比 | 留 |
| 4 | `test_160` L144-155 / L172-189 | 按下点 = `pixel_of` 的像素 | 产品自报的读数。手柄线段起点就是 pivot 的像素（`src/session/gizmo.cpp` L640 `candidate.screen_a = out.pivot_screen`），按下的点就是 pivot（未吸附时距离 0、吸附后 0.0496 px），8 px 容差没参与判定。产品换一种同样正确的选点实现，这一臂仍绿（它按的是产品自己说的那个像素） | 留 |
| 5 | `test_160` L75-78 | `pixel()` 的 0.1 吸附 | 捕获侧取整，不是阈值。探针印 `%.9g`（实测 `pixel=(349,474.15036)`），它 docstring 原来说的"那一格一直是一位小数 / 落在几何判定的边界上"今天不成立；吸附只把按下点挪 0.0496 px（到 pivot 0.0496 px），仍远在 8 px 内 | 留（判据不动，只把 docstring 改对；见 §2b） |
| 6 | `test_194`（改前 L165-166） | `DEFAULT_ZOOM = 8` | 今天实现量出来的：等于 `src/gui/time_view.h` L141 的 `kDefaultPxPerFrame`（`time_view.cpp` L519 / L596 在换会话 / 摘会话时写回它）。`docs/`（含 glossary / ADR）只说缩放是窗口私有的状态、不给数；算子声明（`src/gui/interface_input_operators.cpp` L1226-1234）只承诺 "a new session puts them back to their defaults"，`zoom` 那一格写 "pixels per whole frame, a whole number above zero"、没有默认值；不来自夹具资产 | 改（见 §2） |
| 7 | `test_194` L617-623 | "靠左约四分之一"的带 `offset > 0 && offset <= columns // 2` | 规范界：产品按 `frame - max(1, columns/4)` 落点（`src/gui/time_view.cpp` L954），带比产品规则宽（columns/3、columns/5 也在带内），只判"落在左半边、且不是最左一格" | 留 |
| 8 | `test_194` | 列几何：同行两格 x 差 == 帧差 × `px_per_frame`；游标竖线 == 同帧菱形的 x；纵向夹紧 == `rows - rows_on_screen`；两条滚动条与格子那几格对账 | 同一次跑内两份产品读数之间的关系，或"一个整帧一列"的定义；没有"今天量出来"的数 | 留 |
| 9 | `test_194` | 脚本里的 8→48 走查、`scroll=10`、`shift == 3`、`text="12"`、`text="9999"`、"the range is [0..30]" | 输入；`0..30` 是动作 `structure-groups.vmd` 的帧域（资产事实，只在拒绝文案里点名） | 留 |

## 2. 改了什么（`tests/test_194_the_time_view.py` 的判据；另加 `test_160` 的一句 docstring，见 §2b）

改前那条断言连红都红不了：脚本在 `new_project` 之前先 `time_display(zoom=8, scroll=0, filter="selected")` 把缩放拨回默认，于是"换会话"两侧都是 8 —— 产品保不保留旧缩放都绿。所以一并做三件事：

1. `SAID back` 只把行过滤拨回默认那一档（`filter="selected"`），缩放 31 / 滚动 2 留在 `private` 那一份上，重置那一臂这才有一侧非默认。
2. 断言改成同一次跑内两臂之差：`second.px_per_frame == VIEW default.px_per_frame`（第一份会话自己的默认），并加一条前提 `back.px_per_frame != default`：两侧相等时先喊"这一跑判不了 kept 还是 reset"，免得以后又悄悄退化。产品自己的算子声明就写着 "a new session puts them back to their defaults"（`src/gui/interface_input_operators.cpp` L1231-1232）—— 改完判的正是这句话。
3. 删掉 `DEFAULT_ZOOM` 常量。

删掉的那一面覆盖：`test_194` 不再钉"默认缩放恰好是 8 px/帧"这个数。重新立的条件：默认缩放进产品承诺（`--help` / 端口声明 / `docs/`）之后，按那条声明立；在那之前它是这扇窗口自己的默认，"换会话回默认"判"回到同一个默认"就够。

反证（捕获读数改一份副本、不动产品源码；本票 Files 不许碰 `src/`，打不出产品级反证，与 `test_132` / `test_113` 那一族的反证同形）：

做法：在一份驱动脚本里 `import test_194_the_time_view as m`，把 `m.view` 换成下面这份改过的捕获，再跑同一条用例（`TheWindowPrivateCellsTest.test_a_new_session_puts_them_back_to_their_defaults`）：

```python
def view(proc, name):
    reading = dict(m.view(proc, name))
    if name == "second":
        reading["px_per_frame"] = 31          # kept 臂；换成 name == "back" -> 8 就是前提臂
    return reading
```

- kept 臂（`second` 喂成 31）：
  `AssertionError: 31 != 8 : a new session kept the old zoom (31 px per frame) instead of this window's own default (8): {...}`
- 前提臂（`back` 喂成与默认相同的 8）：
  `AssertionError: 8 == 8 : the window was back at its own default zoom before the new session, so this reading cannot tell 'kept' from 'reset': {...}`

## 2b. 补记：`test_160` 的 `pixel()` docstring（只改注释，判据不动）

那个 0.1 吸附不是阈值，判据不动，但它的 docstring 把话说过头了（"那一格一直是一位小数 / 落在几何判定的边界上"）。今天探针印的是 9 位有效数字（实测 `pixel=(349,474.15036)`），取整只把按下的点挪不到 0.05 px，而按下的点就是 pivot 自己（`candidate.screen_a = out.pivot_screen`）。docstring 改成这句事实；`pixel()` 的调用点与每一条断言一个字节没动。`python -m py_compile` 过，`--pattern 'test_160*.py' -j 2` 5 passed / 0 failed（`20261026T154643Z-pattern-j2.txt`）。

## Readings

工作树 `tc18`，branch `test-cleanup/18-witness-thresholds`，主检出只读、没碰。`test_160` 与 `test_194` 各自一趟 `--pattern`（`-j 2`）：

| 什么时候 | 命令 | 读数 |
|---|---|---|
| 改前基线（head `c01c5f83`，dirty=no） | `mise run build`；`mise run test --no-build --pattern 'test_160*.py' -j 2` | 5 passed / 0 failed，`build/test-results/20261026T153807Z-pattern-j2.txt` |
| 改前基线 | `mise run test --no-build --pattern 'test_194*.py' -j 2` | 29 passed / 0 failed，`20261026T153832Z-pattern-j2.txt` |
| 改后（`mise run build` 无重编：这一刀只动 Python） | `--pattern 'test_160*.py' -j 2` | 5 passed / 0 failed，`20261026T154227Z-pattern-j2.txt` |
| 改后，隔离跑三趟 | `--pattern 'test_194*.py' -j 2` ×3 | 29 passed / 0 failed 三趟都一样，`20261026T154056Z-pattern-j2.txt` / `20261026T154438Z-pattern-j2.txt` / `20261026T154452Z-pattern-j2.txt` |
| 改后（§2b，只改 docstring） | `python -m py_compile tests/test_160*.py`；`--pattern 'test_160*.py' -j 2` | py_compile OK；5 passed / 0 failed，`20261026T154643Z-pattern-j2.txt` |

一次不算读数的跑：两条 `--pattern` 同时起，第二条撞上 `build/test-tmp/run-all.lock`，被 runner 拒跑（exit 3，"ran not one module"）—— 之后全部顺序跑。

## 未决 / 判不了

1. `test_160` 的 `pixel()`：0.1 吸附不是阈值，调用点与判据留着不动（§2b 只把 docstring 里那句过头的话改成了事实：探针印 9 位有效数字，按下的点又正好是手柄线段起点）。把整个 helper 删掉也是捕获侧的无风险清理，但那是下一刀的事。
2. `EMPTY_PIXEL` 换不了一个更可证的落点：产品没有"这个像素下面是哪一件"的读数，从 `pixel_of` 推（镜向、角落）都不比 `(20,20)` 稳。重新钉的条件：默认取景合法变化到让某条手柄落进它的 8 px 内时，B 那一臂会红并点名 "a press on empty pixels reached the write-back"；那时才挪这个点，挪过两次就向产品要一格读数。
3. 默认缩放的数字不再由判据钉住（见 §2 的"重新立"）。

## Acceptance

- [x] 结论与证据写进票；改了就 `mise run build` 后对应 pattern 绿，并有反证。
- [x] 只改上述文件；提交并回报 branch + sha。
