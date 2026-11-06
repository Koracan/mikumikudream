#pragma once

#include "gui/structure_view.h"
#include "operators/registry.h"

#include <string>
#include <vector>

namespace mmdm {

namespace session {
struct AppState;
class AppSession;
}

namespace gui {

class MainWindow;

//   这一行右键菜单里有哪几项：模型行是删除模型（读 delete_model 那条算子），相机行是视角附着到相机
//   （读 View 菜单那一行 mmdm_action_view_attach，勾选态与禁用态与它读同一格）；别的行没有可用项。
//   答案只有这一份状态：菜单那一行怎么摆、这一项能不能按，都从它读，菜单自己不另记一份。
std::vector<RowMenuItem> the_menu_of_the_row(const session::AppState &state, const std::string &identity);

//   选了那一项：动作行走菜单那一行自己的入口（与手点菜单栏同一条路），删除走会话的 delete_model。
//   结论落在这扇窗口手里那一份答案上，调用它的人（那条算子）把它当自己的答案交出去。
void run_the_row_menu_item(MainWindow &window, const session::AppState &state, const std::string &name,
                           const std::string &identity);

//   structure_menu 那一条算子的两半：参数面与它自己那一句拒绝、以及这一下开菜单 / 选第几项。
std::string the_structure_menu_refusal(const std::string &name, const Params &values);
OperatorResult run_the_structure_menu(MainWindow &window, session::AppSession &session, const Params &values,
                                      const std::string &name, const std::string &surface);

}
}
