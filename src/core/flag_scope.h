// 纪律：凡是操作子无法履行的 flag，不许静默忽略。要么履行，要么拒绝 + 一行信息点名那个 flag
// 并说清它需要什么才能生效。**rc 的语义是判定结果，不是"跑完了"**。
#pragma once

#include "operators/registry.h"

#include <string>

namespace mmdm {

std::string report_flag_scope_error(const Params& params);

std::string bake_flag_scope_error(const Params& params);
std::string dump_bones_flag_scope_error(const Params& params);
std::string physics_probe_flag_scope_error(const Params& params);

// physics_selftest 的 --profile 是**唯一**一条按"点名的 WARN"处理的：
//   * 该算子永远跑编译期写死的 builtin-mmd 配方，从不加载 profile 文件；--profile 任何值都不改变结果
//     （实测 --profile stable 与不给：输出逐行相同，且**连 WARN 都没有** -> 这正是要修的静默）。
//   * 但不能升成 rc=2：仓库内既有调用方就是这么传的 —— tests/test_01_cli.py:116（--profile
//     does-not-exist-yet）、:126（--profile builtin）、:175（python execute_operator profile="builtin"），
//     三处都断言 rc=0。改坏了既有脚本比静默忽略更糟。
// 它不是"拒绝"：physics_selftest **不**声明 flag_scope_error（声明非空就会被入口拦成 rc=2），
// 这条 WARN 由算子自己在 execute 里发（src/operators/physics_selftest_operator.cpp）。
std::string physics_selftest_profile_warning(const Params& params);

}  // namespace mmdm
