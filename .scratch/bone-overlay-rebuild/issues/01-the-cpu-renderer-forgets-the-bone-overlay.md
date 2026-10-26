# 01: CPU 渲染器忘掉骨骼叠加层

**What to build:** 把写在 `cpu_render` 里的整套骨骼叠加层删干净，连"这一层存在"这件事一起从 CPU 渲染器里拿走。删完之后无界面的那一版一根骨都不画，也不是"读了但忽略"——它读到那格开关是具名拒绝。

**Why:** 用户原话："已经写在 cpu_render 里的整个骨骼叠加层全部删除，它质量很差，而且和 gpu 渲染器用的完全是两种语言，没有移植意义"；以及 [ADR-0063](../../../docs/adr/0063-a-new-rendering-feature-stays-out-of-the-cpu-renderer.md) 的第一条：渲染下限冻结。

**Status:** open

- [ ] `src/cpu_render/bone_marker.h`、`src/cpu_render/bone_overlay.{h,cpp}` 删除
- [ ] `src/cpu_render/display_options.h` 里那一组标记常量（半径 / 描边 / 实心 / 空隙 / 三族颜色 / 顶点上限 / `bones` 开关）不再存在
- [ ] `RenderRequest` 不再有 `bones` 与 `bones_budget`；`OverlaySegment` 删除；`raster.cpp` 里"第三条线层最后画"那一圈删除
- [ ] `fill_the_bone_overlay()` 删除；`ViewportScene` 与 `UploadFacts` 里 `bone_overlay_*` 那些格子删除；`viewport_ledger` 的 JSON 与它那一行文本同步删
- [ ] `gpu_frame.cpp` 里 `request.bones` 的转换、`render_core` 那条骨线管线与它的顶点账删除
- [ ] 开关搬进会话：`render_display --bones` 仍写它、菜单那一行与 C 键仍翻它、`on|off` 仍出现在答案里
- [ ] `render_frame --device cpu --bones on` 是**具名拒绝**（这个渲染器不画骨骼叠加层）；会话那一路本来就已经拒 `--bones`，两处说同一句话
- [ ] 拾取不再 include `cpu_render/bone_marker.h`：标记的尺寸搬进会话侧的那一份声明（`src/session/` 下一个 Qt-free 的头），`pick_bone` 读它；`gizmo.dump` 里 `marker_radius` 仍是 7.5 逻辑 px、`reach` 与命中规则一个字不变
- [ ] 三处陈旧文案改对：`render_display` 的 `bones` 说明、`capability_table` 那一行、i18n 的 `action_tip.view_bones`（它们还在描述"每个关节一个十字"）
- [ ] 按旧形状写的那四张判据模块（`test_189` / `test_220` / `test_221` / `test_231`）退场，由票 04 换上新的；`test_154`、`test_195`、`test_196`、`test_59` 仍然绿（开关本身还在）
- [ ] 用 `mise run test --pattern` 窄跑覆盖这几处；提交前看一眼 `git status`，仓库根上那个别人的未跟踪脚本不提交

## 评论

删的顺序是先 `renderer.h` / `display_options.h` 这两处声明，再顺着编译错误一路往下删——反过来先删实现会让"哪些格子只为它存在"变成猜。拾取那一格必须同一步搬走，否则中间会有一个提交点不中任何骨。
