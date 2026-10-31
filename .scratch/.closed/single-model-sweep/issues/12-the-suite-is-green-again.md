# 12: 全绿

**What to build:** 一次跑齐四样：构建、全量判据、便携包两条验收、发布出去的算子面重钉。这就是这一批唯一承诺变绿的地方；跑绿之后把"判据大面积红"那句话从 `AGENTS.md` 里摘掉。

**Blocked by:** 00, 09, 10, 11

**Status:** resolved

- [x] 构建通过
- [x] 全量判据一次跑齐、全绿
- [x] 便携包两条验收绿
- [x] 发布出去的算子面重钉绿
- [x] `AGENTS.md` 里那句"判据大面积红"摘掉
- [ ] `editing-pool` 的欠账文件退场（不在本仓，留给那一边），第 0 张在那一边标为解决并指回这里

## 今天的样子

这一批是"先破坏、再修回"的，所以中途每一张都不承诺整片绿；承诺只在这里。中途的红必须是真的红——每一个还没接回来的入口按名拒绝并说清它没接回来。

## 判不了什么

不承诺"从此不再有单模型形状"。不重估被冻结的那一批（`preview-incremental` 的 11 张在全绿之后逐条重估）。

## Comments

落地：main `6537de82`（这一批最后一个功能提交）。四样一次跑齐，全绿。

    mise run build                                       绿（构建 → build/mmdm.exe + build/mmdm_gui.exe）
    mise run test --tier full -j 6                       counts: cases=2340 passed=2340 failed=0 errored=0 skipped=0 unknown=0 => green
    mise run test --no-build --tier self-test -j 6       counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green
    mise run lint                                        绿

全量那一趟里便携包的两条验收（`test_06_portable_package` 一族）与发布面那一格（`test_180`，schema `mmdm.api/19`）
都在里面且绿。`AGENTS.md` 里"此刻编译通过、判据大面积红（`single-model-sweep` 进行中）……"那句话已摘掉
（`test_71` 之前正是被它咬红的）。

### 这一趟之前剩下的红，逐条收在哪里

全量档从"红三格"走到全绿，中间每一格都是真的：

1. `test_62_viewport_timeline_binding`——窗口与 `viewport_dump` 装配出的相机不是同一台。原因不是插值：命令行那条
   入口（`--model --motion`）**两半都装**（动作 + 同一个文件的镜头轨），而探针走的是门（`add_model` + `open_motion`），
   只有动作那一半。判据自己走镜头门（`open_camera`）把镜头轨装上，两边比的就成了同一件事；顺带把这个模块里那几个
   写死的算子序号换成相对 `len(FIXTURE)`，它们量的是"脚本第几次调用"，不是产品的事实。
2. `test_69_strings_point_at_real_things`——装载日志里"这一份动作原样写不回去"之后的**那一段**（第二次说判词、
   以及 GUI 为什么不拒绝存盘）只在工程文件那一路说，动作那道门只说第一句。那一段现在只有一处实现
   （`carrier_stays_in_the_session_text()`），两条装载路都说它。
3. `test_110_first_press_shows_the_session`——一次按压之后窗口偶尔交出一批**0 份实例**的字节（`pose:0/edit:1/instances:0`），
   约十次里两次。手里那一批字节装的是装配当时的实例集合：追加一份模型之后没有人把它作废，世界就继续把那批
   0 份实例当成窗口自己的。`add_model` 落地之后现在一并 `forget_the_batch()`（与"拿走一份"那一处同一对调用），
   连跑 8 趟 8 绿。这一条是**真的产品缺陷**，不是判据抖动。

### 判据侧

这一批新增 4 个模块（`test_283` 17 臂、`test_284` 11 臂、`test_285` 5 臂、`test_286` 6 臂）与 `test_248` 的三臂；
改形 30 余个（票 09）。用例数 2119 → 2340（快档 2151 → 2162，自检 398）。

### 还欠着的一格（不在本仓）

票面最后一格是 `editing-pool` 那一边的欠账文件退场、第 0 张在那边标为解决并指回这里。那一边的文件不在这棵树里，
本批没有动它 —— 这一格留给那一边收尾。
