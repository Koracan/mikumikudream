// report 算子的 flag 适用域（票 23 拥有本文件）。
//
// 背景（实测事故，不是理论）：`mmdm report --verify <manifest> --h1-mode replay` 曾经 rc=0，
// 而且输出里**根本没有 H1 段** —— `--h1-mode` 被接受但静默丢弃，rc=0 只是"清单摘要校验通过"。
// 人工验收把这条绿色读成了"H1 stability PASS"。
//
// 纪律（票 23）：凡是操作子无法履行的 flag，不许静默忽略。要么履行，要么 rc=2 + 一行信息
// 点名那个 flag 并说清它需要什么才能生效。**rc 的语义是判定结果，不是"跑完了"**。
//
// 本文件是这张表的**唯一一份实现**：CLI（src/cli/main.cpp，execute 之前拦住 -> rc=2）与算子
// 自己（src/report/report_operator.cpp，覆盖 Python 的 execute_operator 与任何直接调用者）都调它，
// 不存在两份会漂的清单。
#pragma once

#include "operators/registry.h"

#include <string>

namespace mmdm {

// 空串 = 这个参数组合里没有会被静默忽略的 flag；否则返回**一行**人读信息：
// 逐个点名被忽略的 flag + 说清它在哪个入口才会生效。
// 只在「恰好选中一个参数模式」时判定：0 个/多个模式是算子自己报的错（"exactly one of ..."），
// 本函数不抢那条信息。
std::string report_flag_scope_error(const Params& params);

}  // namespace mmdm
