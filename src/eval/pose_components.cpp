#include "eval/pose_components.h"

namespace mmdm {

const std::vector<PoseComponentDecl>& pose_component_decls() {
    //   这一行就是「七个分量名」的唯一来源，住在这里的理由是结构上的：cli 读不到 gui 的头文件，
    //   名单住在 gui 里就只能被两边各抄一份（抄出来的两处一定会漂）。放在 Qt 无关层之后，声明、
    //   拒绝文本、面板字段与名字->字段那条链读的是同一个符号。
    static const std::vector<PoseComponentDecl> table = {
        {"px", false},
        {"py", false},
        {"pz", false},
        {"rx", true},
        {"ry", true},
        {"rz", true},
        {"rw", true},
    };
    return table;
}

int pose_component_slot(const std::string& name) {
    const std::vector<PoseComponentDecl>& table = pose_component_decls();
    for (std::size_t i = 0; i < table.size(); ++i) {
        if (name == table[i].name) return static_cast<int>(i);
    }
    return -1;
}

int pose_translation_component_count() {
    int count = 0;
    for (const PoseComponentDecl& component : pose_component_decls()) {
        if (!component.rotation) ++count;
    }
    return count;
}

std::vector<std::string> pose_component_names() {
    std::vector<std::string> names;
    for (const PoseComponentDecl& component : pose_component_decls()) {
        names.push_back(component.name);
    }
    return names;
}

std::string pose_component_names_text(const char* separator) {
    std::string out;
    for (const PoseComponentDecl& component : pose_component_decls()) {
        if (!out.empty()) out += (separator == nullptr ? "" : separator);
        out += component.name;
    }
    return out;
}

}  // namespace mmdm
