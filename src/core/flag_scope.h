// 算子的 flag 适用域表（票 23 建表，票 29 按同一形状扩到别的算子，票 06 搬到 mmdm_core）。
//
// 背景（实测事故，不是理论）：`mmdm report --verify <manifest> --h1-mode replay` 曾经 rc=0，
// 而且输出里**根本没有 H1 段** —— `--h1-mode` 被接受但静默丢弃，rc=0 只是"清单摘要校验通过"。
// 人工验收把这条绿色读成了"H1 stability PASS"。
//
// 纪律：凡是操作子无法履行的 flag，不许静默忽略。要么履行，要么拒绝 + 一行信息点名那个 flag
// 并说清它需要什么才能生效。**rc 的语义是判定结果，不是"跑完了"**。
// 唯一例外是 physics_selftest 的 --profile（见下面那条函数的证据）：仓库内既有测试就是这么传的，
// 所以退成**点名**的 WARN —— 泛泛的 WARN 不算，必须是"点名 flag + 说清为什么"。
//
// 票 06：本文件是这张表的**唯一一份实现**，放在 `mmdm_core` —— mmdm_core 是所有人的依赖（无环），
// 所以 report / bake / eval / physics / operators 取到的是**同一份**判定，不存在第二条会漂的清单，
// 也不需要"谁反向依赖谁"的绕行。
//
// 票 06 把守卫**下沉到算子层**：
//   * 算子在**注册时声明**自己接受哪些 flag —— 贴在 `Operator::flag_scope_error`（见 operators/registry.h），
//     因为"我接受哪些 flag"是算子自己的事实；
//   * 校验只有**一个入口**：`mmdm::run_operator(name, params, out)`，顺序是
//     validate_params -> op.flag_scope_error（非空 ⇒ ok=false + 一行 [FAIL]）-> op.execute；
//   * CLI（src/cli/main.cpp）、Python（src/cli/embedded_python.cpp）与将来的 GUI 调的是**同一个入口**，
//     所以同一个参数组合在每条路上得到同一段点名文本（CLI rc=2；Python 的等价表达见 embedded_python.cpp）。
//   * **绕过 run_operator 就是绕过守卫，别这么做**：直接调 Operator::execute 或自己拼一段
//     "validate_params + 声明 + execute" 都会让这条纪律失效（本仓只有 main.cpp 与 embedded_python.cpp
//     两处调算子，两处都走 run_operator）。同理，**新算子必须在这个入口里声明**自己的适用域。
//
// 票 23/29 时代的两条历史约束，票 06 之后不再需要；留在这里免得有人把它们当成还活着的借口：
//   * "mmdm_report -> mmdm_eval，所以 dump_bones 不能反向依赖 mmdm_report、守卫只能放在 CLI" ——
//     那是因为表当时住在 mmdm_report 里。表搬进 mmdm_core 之后，dump_bones（mmdm_eval）与
//     physics_selftest（mmdm_operators）都直接声明自己的适用域，CLI 不再按算子名字 if/else。
//   * "physics_selftest 的 WARN 文本只能 inline 在头里，否则 mmdm_operators 要反向依赖 mmdm_report" ——
//     现在 mmdm_operators 公开链接 mmdm_core，那个绕行也一并去掉（函数是普通的 .cpp 定义）。
#pragma once

#include "operators/registry.h"

#include <string>

namespace mmdm {

// 空串 = 这个参数组合里没有会被静默忽略的 flag；否则返回**一行**人读信息：
// 逐个点名被忽略的 flag + 说清它在哪个入口才会生效。
// report 只在「恰好选中一个参数模式」时判定：0 个/多个模式是算子自己报的错（"exactly one of ..."），
// 本函数不抢那条信息。
std::string report_flag_scope_error(const Params& params);

// ---- 票 29：票 23 审计表里留给 owner 的越界项，同一形状（空串 = 没问题）----
//
//   bake          --output 与 --output-dir 同时给（旧行为：静默用 --output-dir，--output 的目录连建都不建）；
//                 --substeps 与 --physics off 同时给（旧行为：一步都不走，只改记账）。
//   dump_bones    --substeps 不给 --profile（旧行为：没有 stepper，子步一步不走；dump 出来的 JSONL/CSV
//                 与不给 --substeps 逐位相同——票 29 用 cmp 复测过）。
//   physics_probe --synthetic 与 --model/--model2/--model2_offset 同时给（旧行为：PMX 被静默丢弃）；
//                 --instances 不给 --synthetic（旧行为：结果逐位相同）。
std::string bake_flag_scope_error(const Params& params);
std::string dump_bones_flag_scope_error(const Params& params);
std::string physics_probe_flag_scope_error(const Params& params);

// physics_selftest 的 --profile 是**唯一**一条按"点名的 WARN"处理的（票 29 的决定 + 证据）：
//   * 该算子永远跑编译期写死的 builtin-mmd 配方，从不加载 profile 文件；--profile 任何值都不改变结果
//     （实测 --profile stable 与不给：输出逐行相同，且**连 WARN 都没有** -> 这正是要修的静默）。
//   * 但不能升成 rc=2：仓库内既有调用方就是这么传的 —— tests/test_01_cli.py:116（--profile
//     does-not-exist-yet）、:126（--profile builtin）、:175（python execute_operator profile="builtin"），
//     三处都断言 rc=0。改坏了既有脚本比静默忽略更糟（票 29 口径）。
// 返回空串 = 没给 --profile。
//
// 它不是"拒绝"：physics_selftest **不**声明 flag_scope_error（声明非空就会被入口拦成 rc=2），
// 这条 WARN 由算子自己在 execute 里发（src/operators/physics_selftest_operator.cpp）。
std::string physics_selftest_profile_warning(const Params& params);

}  // namespace mmdm
