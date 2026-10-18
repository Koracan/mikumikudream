#include "operators/interface_layer_operators.h"

#include "gui/interface_layer_operators.h"

#include "session/operator_list.h"   // 转交给会话动作的那两半（一处实现，两份清单各读一次）

#include <utility>

//   **窗口宿主**组合进来的那一份算子清单：这个前端有界面层，所以它的注册表里多出两条要**真窗口**
//   的算子 —— 读眼前那个窗口的样子，以及把它写成一个 PNG。
//
//   为什么要这一层自己声明它们（而不是留在会话那张声明表里）：这两条说的不是会话上的事。它们读的是
//   眼前那个窗口、写的是那个窗口的像素，而会话库不链 Qt、拿不到其中任何一样。留在那张表里就等于让
//   会话库替一个它看不见的东西声明名字，并且让"这一版程序有没有它"变成一句运行期的具名拒绝
//   （"有，但这台宿主没有那种能力"）—— 而正确的答案是**这个前端根本没有这条算子**。
//
//   组合是**链接期**的：这一份定义只链进窗口那个前端（src/gui/CMakeLists.txt 收这个目录下的每一个
//   .cpp），没有窗口的那些目标链的是 src/cli 那一份空表。于是"这台宿主有哪些算子"是这一版二进制的
//   事实（见 operators/interface_layer_operators.h）。
//
//   实现仍住这一层：WindowSessionActions 按这两个名字认它们（名字只有一处：gui/interface_layer_operators.h）。
//   这里只交**声明**（名字 / 一句话 / 参数表 / 上下文位 / 哪几条路 / 答案带不带数据 / 可见性），
//   与下面那一句"怎么问宿主"。

namespace mmdm {
namespace gui {

const char* const kTheWindowReadingOperatorName = "window";
const char* const kTheScreenshotOperatorName = "screenshot";

namespace {

//   一条界面层算子的声明：与声明表那几行同一种形状 —— 只有交互那一条路、答案带数据、用户可见，
//   而且要的是"有一个交互上下文"那一档里**窗口**那一位（会话那一格不要：它们答的是眼前那个窗口，
//   不是会话里的东西）。
Operator make_the_windows_own_operator(const char* name, const char* summary,
                                       std::vector<OperatorParam> params) {
    Operator op{name, {kWayInvoke, /*writes_edit_data=*/false, /*answer_carries_data=*/true,
                       OperatorVisibility::Visible}};
    op.summary = summary;
    op.params = std::move(params);
    op.context_requirements = kNeedsWindow;
    //   这两条不问会话要不要一份现成的会话，它们要的是**眼前那个真窗口**：那一问住界面层那一份实现
    //   （WindowSessionActions::refusal），所以这里与声明表那几行读同一处转交（session/operator_list.h）。
    op.rules_of_the_context = the_session_action_context_rule(op.name);
    op.invoke = [name = op.name](const Params& params, InteractionContext& ctx) {
        return invoke_as_the_session_action(name, params, ctx);
    };
    return op;
}

}  // namespace
}  // namespace gui

std::vector<Operator> interface_layer_operators() {
    //   两句话是**逐字**搬过来的（它们进机读出口、帮助与随包那三份文本）：那两条算子换了住址，
    //   而它们对外说的每一个字节都不动。
    return {
        gui::make_the_windows_own_operator(
            gui::kTheWindowReadingOperatorName,
            "what the window in front of this session shows; refused by name when there is none", {}),
        gui::make_the_windows_own_operator(
            gui::kTheScreenshotOperatorName,
            "write the whole window in front of this session as a PNG: screenshot(path)",
            {OperatorParam{"path", /*required=*/true, /*takes_value=*/true,
                           "where to write the PNG of the whole window", "", ParamType::Text,
                           kWayInvoke}}),
    };
}

}  // namespace mmdm
