//   界面层自己那两条算子的名字：**唯一一处**。
//
//   算子清单（gui/interface_layer_operators.cpp 交出的那两条 Operator 的 name）与调度
//   （WindowSessionActions 按名字认这两条、以及"哪几条动作点名要了外观"那一问）读的是同一份符号 ——
//   名字写第二遍时，一处改了另一处只会静默地变成"这条名字没有人认得"，编译器一句话都不说。
#pragma once

namespace mmdm {
namespace gui {

//   眼前那个窗口的样子（没有参数）。
extern const char* const kTheWindowReadingOperatorName;
//   把眼前那个窗口写成一个 PNG（一个必填路径）。
extern const char* const kTheScreenshotOperatorName;

}  // namespace gui
}  // namespace mmdm
