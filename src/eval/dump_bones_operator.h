//   一个名字两条路那一条算子的**无头那一半**：把一个模型文件过一遍动作、逐帧写出每根骨的世界矩阵
//   （JSONL 或 CSV）。它的另一半（交互那条路：写这个会话此刻站在那一帧）住在算子层的会话声明表那
//   一行里 —— 那一行说名字、一句话与**一张并集参数表**（哪个参数哪条路真的会履行它），这一处只有
//   实现。
//
//   为什么分成两处：这一半要 eval / io / physics 那一层，而"一个名字两条路"这件事要那个名字与那张
//   表（它们住在算子层）。两半在算子层的注册那一步装成**同一个名字**下的那一条算子（见
//   src/operators/session_family.cpp 里装配那一段），所以这个头文件是两者之间唯一的交代。
#pragma once

#include "operators/registry.h"

namespace mmdm {

//   无头那条路：命令行（mmdm dump_bones --flags ...）与 Python 出口的 execute_operator 走的就是它。
//   参数表不在这里（一个名字一张表：它在声明表那一行）。
OperatorResult dump_bones_execute(const Params& params);

}  // namespace mmdm
