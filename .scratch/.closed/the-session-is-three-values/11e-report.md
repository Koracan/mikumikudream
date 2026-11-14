# 11e 报告：最后一个 `__TO_REMOVE` 垫片——`src/eval` 不再从旧层拿东西

分支 `stageii/11e-the-last-shim-goes`，基线 `f03bdab2`。

| 提交 | 内容 |
| --- | --- |
| `1bdaf90d` | 借条三个型搬进 `src/core/operator_call_ticket.h`；垫片只剩旧层自己读的那一个拒绝串加一句 include |
| `9d053a9a` | eval 里"这一笔落下的编辑"是它自己的形状，于是它不再 include 算子层那个头 |

## 一、先量：六个名字各自的读者

`git grep -l` 的口径（一个文件算一次），`core` 那一栏是新家自己：

| 名字 | 改前定义在哪 | 读者（改前） | 三个旧目录**之外**的读者 |
| --- | --- | --- | --- |
| `ReadingContext` | 垫片 | 12 `operators` + 1 `render` + 1 `session` | **零** |
| `WritingContext` | 垫片 | 17 `operators` + 5 `session` + 3 `eval` | `eval/motion_edit.h`、`eval/motion_edit.cpp`、`eval/motion_curve_edit.cpp` |
| `LandTheEdit` | 垫片 | 3 `operators` + 1 `session` + 1 `eval` | `eval/motion_edit.h`（`TheEditsThisCall::land`） |
| `TheEdits` | `operators/operator_call.h` | 1 `operators`（它的定义） + 1 `eval` | `eval/motion_edit.h` |
| `TheEditThisCall` | `operators/operator_call.h` | 2 `operators` + 1 `eval` | `eval/motion_edit.h` |
| `missing_interface_layer_reason` | 垫片 | 2 `session` | **零** |

两条结论直接从这里出来：

1. 垫片里那三个型，`eval` 之外的活读者**全在三个旧目录里**；而 `eval` 只读它的 `read` 那一半
   （`git grep -n 'session::\|AppSession' -- src/eval` 改前改后都是 rc=1）。
2. `missing_interface_layer_reason` 只有旧会话那两处读者（`app_session.cpp:617`、
   `app_session_load.cpp:502`），`eval` 一个字都没读过它。

## 二、落法

### 1 三个借条型：搬 → `src/core/operator_call_ticket.h`

接口逐字不动，只换文件：新头第 14–70 行与旧垫片第 14–70 行逐字节相同。

```sh
git show f03bdab2:src/core/__TO_REMOVE_operator_call.h | sed -n '14,70p' > build/tmp/11e/old-block.txt
sed -n '14,70p' src/core/operator_call_ticket.h > build/tmp/11e/new-block.txt
cmp build/tmp/11e/old-block.txt build/tmp/11e/new-block.txt && echo block_identical=yes
```

```
block_identical=yes
```

三个型不能拆开搬：`WritingContext` 里有一格是 `ReadingContext`，`land()` 收的是 `LandTheEdit &`。

为什么住 `core` 而不是 `eval`（票面给的是"eval 或新层"）：这三张借条是**旧层与 eval 共用的同一份定义**——
旧层铺它（`session/session_borrow.cpp`），eval 读它（`ctx.read.*`）。它必须住在两者都能 include 的那一层，
而两者的唯一共同下层是 `core`：`core` 不链 `eval`，把新头放进 `eval` 会让 `mmdm_core` 的那个 TU
include 一个它不链接的层的头——那是分层上的一句假话。搬的只是位置：型仍是 `mmdm::ReadingContext` /
`mmdm::WritingContext` / `mmdm::LandTheEdit`，旧层一处调用都不用改（它从垫片那一句 include 拿到同一份定义）。

### 2 `missing_interface_layer_reason`：留（只有旧层读者）

读者只有 `src/session/app_session.cpp:617` 与 `src/session/app_session_load.cpp:502`，两处都在冻结目录里。
所以它跟着旧层的语言一起等 11c：垫片今天的全部内容就是**这一个声明**加一句指向新家的 include——
不是第二份，是"这块地只剩旧层自己的东西"。

### 3 `TheEdits` / `TheEditThisCall`：eval 不再命名它们（它们留在旧层，随 11c 走）

量出来的事实：这两个型是 eval 写回半支"交给答案"的接口（`TheEditsThisCall::take_all_into`），
定义却在 `src/operators/operator_call.h`——**三个冻结目录里的一个**。

- 不能"搬"：那个头里的两个定义还在，同一个 TU 里两份定义就是编译错；
- 不能"抄一份进 eval"：旧层的调用点是 `outcome.the_edit.take_all_into(result.the_edits)`，实参是
  `TheEdits`（`std::vector<TheEditThisCall>`）。抄一个新类型过去，实参就换不过去了——身份必须是一份；
- 唯一**带类型**的出路是动那个冻结头 9 行（删两个定义、换一句 `#include "core/edit_landing.h"`），
  那违反本票判据 5（旧三个目录 diff 为空）。

于是这条边改从 eval 这一侧松开：`TheEditsThisCall` 自己存"新值 + 这一笔的账"，交给答案的那一步按
**构造**认元素——收的那一方用同一份值与同一笔账造出它自己的元素：

```cpp
template <class Edit> void take_all_into(std::vector<Edit> &target) {
    for (std::pair<EditData, EditDelta> &one : edits)
        target.push_back(Edit{std::move(one.first), one.second});
    edits.clear();
}
```

代价写在明处：这个函数从"同一型"退成"同一形状"——编译器仍按 `Edit{EditData, EditDelta}` 逐个实例化检查，
但两边的元素型不再由同一个名字说。换来的是：改完之后 `TheEdits` 全仓**一个读者都不剩**（只剩定义），
`TheEditThisCall` 只剩旧层两个文件（`ik_takeover_operator.cpp`、`registry.cpp`）；
这两个名字与这个模板一起在 11c 走掉。若技术负责宁可要那 9 行也不接受这个退让，替换点只有这一个函数与
`edits` 那一个成员。

谁接替了它们：新层不需要接替——新层的答案是 `AnswerWith<Written>`，账面是 `WriteAccount`
（`std::vector<EditDelta>`），没有"一次调用的编辑串"这个型。

## 三、判据

| 判据 | 读数 |
| --- | --- |
| 1 三个旧目录之外零 include | `git grep -l '#include "session/\|"operators/\|"render/' -- src \| grep -v 三个旧目录` **空**（rc=1；改前命中 `src/eval/motion_edit.h` 第 5、8 两行） |
| 2 垫片 | **还在**，11 行：一句 `#include "core/operator_call_ticket.h"` 加 `missing_interface_layer_reason` 的声明。谁在读它：8 个旧层文件（`operators/reading_operators.cpp`、`operators/registry.h`、`operators/session_operator_list.cpp`、`session/app_session.h`、`session/app_session.cpp`、`session/app_session_load.cpp`、`session/session_borrow.h`、`session/timeline.h`）与它自己的 .cpp。那 8 处都在冻结的三个目录里，所以它随 11c 删（纯删除） |
| 3 `--api-json` | 命令 72 条 `c4305f51eff7f9335943e271cd27fc4b43b1895c19eaa07ec8fb1ad7a86a58f6`（65724 字节）、界面 111 条 `a99f81aff12fd057f6b65a340d1142a6246f0301dff5a44a588c823b857c4f92`（83290 字节），与改前 `cmp` 逐字节相同。更强的一条：两枚 exe 与改前**逐字节相同**（`mmdm.exe` `28987589c9386c5aac65a3cd133d889a15b8fefdeb3932b4d8d1767dad56e869`、`mmdm_gui.exe` `b9f40a57fc6a00085a8e4f3aa5bd128d96968695e5959d1a1dc67980412d01a6`） |
| 4 器械与三档 | 器械 `instrument done steps=483 failures=0`；fast 134/134（`20261113T215818Z-fast-j10`，`@9d053a9a`，dirty=no，stale=no）；self-test 383/383（`20261113T220047Z-self-test-j10`）；full 196/196（`20261113T221008Z-full-j10`，先 `portable-build`）；`mise run pack` 绿：77 entries，29467503 bytes，sha256 `dbfc5606275e8f6f22a058b6ad0abe163d7652cae071bf2ec5bb23c5132e7681` |
| 5 旧三个目录 | `git diff --stat f03bdab2..HEAD -- src/session src/operators src/render` **空**（退出码 0，无输出） |
| 6 构建与卫生 | `mise run build` exit 0（两个提交的中间态各建过一次，最终态再建一次），改动 TU 零 warning；`mise run lint` exit 0 |

"改前"那一份是基线 `f03bdab2` 上 `mise run build` 打出来的两枚 exe 自己答的（`build/baseline-api-*.json`）。
这一次两枚 exe 连字节都没变：本票的改动是两个头（垫片瘦成一句 include、新家是旧内容的搬运）与
`eval/motion_edit.cpp` 里一处成员取法，产品走的代码路径一个字节都没动。

## 四、与票面不同的三处，连同为什么

1. **新家是 `src/core`，不是 `eval` 或新三层**：见第二节第 1 条（`core` 是 eval 与旧层唯一共同的下层；
   放进 `eval` 会让 `mmdm_core` include 一个它不链接的层的头）。内容逐字节未改。
2. **垫片还在**：判据 2 的第二支。8 个旧层文件点它的路径，而那三个目录本票不许动；它今天的全部内容
   是旧层自己读的那一个函数加一句 include。
3. **`take_all_into` 成了模板**：见第二节第 3 条（`TheEdits`/`TheEditThisCall` 的定义在冻结头里）。

## 五、11c 顺带该删的三样（本票不碰）

旧三层删掉之后，这三样各自只剩"旧层写过、eval 收着"的死定义，全部是删除：

1. `src/core/__TO_REMOVE_operator_call.{h,cpp}`——它的 8 个读者都在旧三层里；
2. `src/core/operator_call_ticket.h`——读者只剩 `eval/motion_edit.h` 的写回半支；
3. `eval/motion_edit.{h,cpp}` 的写回半支（`TheEditsThisCall`、三个 `*EditOutcome`、六个写回入口：
   `apply_bone_key_edit`、`apply_bone_key_restore`、`apply_morph_key_edit`、`apply_morph_key_restore`、
   `apply_bone_key_curve`、`set_controller_value`、`set_ik_switch`）——调用点全在旧三层里。

## 六、卫生

- 改动 `src/` 的四个文件：`1bdaf90d` `+73/−64`、`9d053a9a` `+13/−13`；新文件 72 行；
  最长改动文件 `motion_edit.cpp` 1262 行（<1500）。
- 新增字符串字面量零条；新增注释两行，是"这里为什么只认构造"的那一句。
- 没有 TODO；没有 `git stash`；没有 `cp` / `git mv` 把旧文件搬回来（旧文件都在原地等 11c）。
- 没有行为变化：两枚产品 exe 与改前逐字节相同，`--api-json` 两份逐字节相同，器械 483/0。
