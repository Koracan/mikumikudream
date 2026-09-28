// 操作子的 flag 适用域（票 23 建表，票 29 按同一形状扩到别的算子）。
//
// 背景（实测事故，不是理论）：`mmdm report --verify <manifest> --h1-mode replay` 曾经 rc=0，
// 而且输出里**根本没有 H1 段** —— `--h1-mode` 被接受但静默丢弃，rc=0 只是"清单摘要校验通过"。
// 人工验收把这条绿色读成了"H1 stability PASS"。
//
// 纪律：凡是操作子无法履行的 flag，不许静默忽略。要么履行，要么 rc=2 + 一行信息点名那个 flag
// 并说清它需要什么才能生效。**rc 的语义是判定结果，不是"跑完了"**。
// 唯一例外是 physics_selftest 的 --profile（见下面 inline 函数的证据）：仓库内既有测试就是这么传的，
// 所以退成**点名**的 WARN —— 泛泛的 WARN 不算，必须是"点名 flag + 说清为什么"。
//
// 本文件是这张表的**唯一一份实现**：CLI（src/cli/main.cpp，execute 之前拦住 -> rc=2）与能链接到本库的
// 算子自己（src/bake/bake_operator.cpp，覆盖 Python 的 execute_operator 与任何直接调用者）都调它，
// 不存在两份会漂的清单。
//
// 链接方向说明（票 29）：mmdm_report -> mmdm_eval，所以 mmdm_eval 里的 dump_bones、mmdm_operators 里的
// physics_selftest 不能反向依赖本库。dump_bones 的守卫因此在 CLI 一处（测试缝只有 CLI，plan §7）；
// physics_selftest 的 WARN 文本放在本头文件的 inline 函数里——实现仍然只有一份。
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
// 放在头里（inline）是链接方向逼出来的：本算子在 mmdm_operators，而 flag_scope.cpp 在 mmdm_report
// （mmdm_report -> mmdm_eval；让 operators 反向依赖 report 会是一个没写进 CMakeLists 的隐式依赖）。
inline std::string physics_selftest_profile_warning(const Params& params) {
    const auto it = params.find("profile");
    if (it == params.end()) return {};
    const std::string& requested = it->second;
    if (requested.empty()) {
        return "--profile was given with an empty value, so it has NO effect on physics_selftest: this operator "
               "always runs the compiled-in builtin-mmd recipe";
    }
    std::string text = "--profile '" + requested +
                       "' has NO effect on physics_selftest: this operator always runs the compiled-in "
                       "builtin-mmd recipe (it never loads a profile file), so the result is the same as without "
                       "the flag";
    if (requested != "builtin-mmd" && requested != "builtin" && requested != "stable") {
        // 既有测试断言这两段子串（tests/test_01_cli.py:121-122），别改词。
        text += "; unknown profile '" + requested + "': falling back to the builtin default "
                "(named profiles arrive with ticket 05)";
    }
    return text;
}

}  // namespace mmdm
