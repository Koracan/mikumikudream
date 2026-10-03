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

// physics_selftest 的 --profile：**接受并忽略**是禁止的，所以它由算子自己（在 execute 里）三分：
//   * 该算子的世界是编译期写死的（帧率 30 / 重力 (0,-98,0) / 默认 N=2），它从不加载 profile 文件；
//   * **读不到**（名字查不到 / 路径打错 / 文件坏了）⇒ 这一条**点名的 WARN**、rc=0：对不读 profile
//     文件的算子，"读不到"与"没有"是同一件事。仓库内既有调用方就是这么传的 ——
//     tests/test_01_cli.py:116（--profile does-not-exist-yet）、:126（--profile builtin）、
//     :175（python execute_operator profile="builtin"）、tests/test_29_silent_flags.py:186-204。
//   * **读得到但配方常量不一致** ⇒ 算子**点名拒绝**（rc≠0，理由里逐项列出不一致的字段）：
//     那份 profile 会给出另一个世界，而本算子无法履行它。见
//     src/operators/physics_selftest_operator.cpp 与 tests/test_77_physics_invariants.py 的判据 C。
// 它不是"入口级的拒绝"：physics_selftest **不**声明 flag_scope_error（声明非空就会被入口拦成 rc=2，
// 那会打破上面那几处断言 rc=0 的既有调用方），WARN 与拒绝都由算子在 execute 里发。
std::string physics_selftest_profile_warning(const Params& params);

}  // namespace mmdm
