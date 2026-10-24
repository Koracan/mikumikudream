#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   一格怎么被触发：菜单行（app_actions() / panel_toggles() 里那一行）、输入算子（把一次输入事件交进来的那条
//   算子）、或者窗口自己的一个控件（按它的 objectName 找得到的那一个）。
enum class CapabilityTrigger {
    MenuRow,
    InputOperator,
    WindowCell,
};

struct CapabilityRow {
    std::string name;
    std::string operator_name;
    CapabilityTrigger trigger;
    std::string trigger_name;
    std::string why;
};

const char *capability_trigger_name(CapabilityTrigger trigger);

const std::vector<CapabilityRow> &capability_table();

}
}
