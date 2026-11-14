# 15: io、烘焙、渲染与夹具不再收一份场景

**What to build:** `src/io` 的写出口与存盘、`src/bake`、`src/render`、`src/fixtures`、`benchmarks` 今天收 `Scene &` 或 `ModelInstance &`，为的是读动作、静态变换、镜头轨与资产。`EditData` 与它的十六道写门已经下移到 `src/core`，所以这一层可以先改：收 `const EditData &`（或它的某一片叶）加资产只读表，按值读写，不认识 `Scene`。

**Blocked by:** 12

**Status:** resolved

- [x] `grep -rn "Scene" src/io src/bake src/render src/fixtures` 零命中（注释里不指代类型的地方除外）
- [x] 写出口与存盘从值读，字节由「同一内容同一字节」那条判据背书（不是与旧产物相同）
- [x] 烘焙与渲染收的那几样都是显式参数：动作值、静态变换、镜头轨、资产只读表、姿态表
- [x] `mise run build` 绿、`mise run test --tier fast` 绿；判据被动到的逐条列出

## Comments

顺序（领队）：本票是「换会话地基」三段之后的第四段。它做完之后，票 02 的 B1 只剩 `src/session` 与删类型本身，不再拖着 io/bake/render/fixtures。

## Comments

落地：`f5f26c28` 与落地注 `c5beb5f6`（`mig/core`）。`grep -rn "Scene" src/io src/bake src/render src/fixtures` 还剩 8 行，逐行看过：全是 `SceneWarning`（一个警告结构）与 `session::ViewportScene`（装配后的派生类型），没有一处是 `Scene` 或 `ModelInstance`。读数：render_frame 帧 5 的 PNG `a2c5a2bb…`、写出口那份动作 `c67751cc…`、同一份存盘 `b9c28e6f…`、两份烘出的 VMD 各自 sha 改前改后相同。

留两件事给后面：`SceneWarning` 这个名字现在名不副实（它说的是资产与动作装载时的一句话，与场景无关），改名留给收尾票；两张三格表在 `src/bake` 里多了一个构造点（它不再造 Scene，只把资产、动作值与静态变换折成两行），票 05 处理两表合并时一起看。
