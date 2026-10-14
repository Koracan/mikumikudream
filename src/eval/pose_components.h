// 「一个姿态有哪七个分量、它们各是哪一格的槽位」这件事**只有这一份**。
//
// 上面坐着的都是这一份的读者，各人取自己那一格：
//   * 会话上那些动作的声明表（src/operators/session_decls.cpp 的 edit_pose）：component 的**合法取值**
//     就是这里这几个名字；
//   * gui 的拒绝文本（src/session/gizmo_session.cpp 的 edit_pose_component）：拿一个不认识的名字调
//     一次，列出来的就是这几个名字（pose_component_names_text(" / ")）；
//   * 属性面板那七个数值框（src/gui/properties_panel.cpp 的 build_fields）：**字段名**取自这里
//     （mmdm_prop_<name>），标签文本走界面文案目录的 prop.component.<name> —— 面板上的那一句
//     人话**不是**这里给的；
//   * 「名字 → 姿态字段」那条链（gizmo_session.cpp 的 edit_pose_component 与 app_session_edit.cpp
//     的 AppPose::components）：先按这里取**槽位**，再按槽位取字段，不再抄一份名字 if/else。
//
// 为什么住在这里：src/eval 是 Qt 无关层（src/eval/CMakeLists.txt），命令行与窗口两边都链它
// （mmdm_register_module(eval)），所以这一份能被两边同时读到，而 gui 的头文件 cli 读不到。
//
// 表序 = 槽位序：前 pose_translation_component_count() 个是**平移**（按 x y z 的槽位），其余是
// **旋转四元数**的分量（按 x y z w 的槽位）。槽位就是表下标，别再自己数一遍。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

struct PoseComponentDecl {
    const char* name;   // "px" / "py" / "pz" / "rx" / "ry" / "rz" / "rw"
    bool rotation;      // false = 平移分量；true = 旋转四元数的分量
};

// 七个分量，按**槽位序**。
const std::vector<PoseComponentDecl>& pose_component_decls();

// 名字 -> 槽位；-1 = 这个名字不认识（调用方据此具名拒绝，不许静默当成某一个槽位）。
int pose_component_slot(const std::string& name);

// 表里前几个是平移分量（按槽位取字段时的那个偏移就是它，不是写死的 3）。
int pose_translation_component_count();

// 名字本身（表序）：闭集参数的合法取值、要逐个点名时用它。
std::vector<std::string> pose_component_names();

// 名字拼成一行（拒绝文本 / 声明表里那一格用）；separator 由调用方给（" / " 或 ","）。
std::string pose_component_names_text(const char* separator);

}  // namespace mmdm
