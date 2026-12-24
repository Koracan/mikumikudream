module;

#include <string_view>

module mmdm.operators;

import mmdm.operator_base;
import mmdm.types;

namespace mmdm {
namespace operators {

const char *param_type_name(ParamType type) {
    switch (type) {
    case ParamType::Text:
        return "text";
    case ParamType::Texts:
        return "texts";
    case ParamType::TextGroups:
        return "groups";
    case ParamType::Integer:
        return "integer";
    case ParamType::Number:
        return "number";
    case ParamType::Switch:
        return switch_type_name();
    case ParamType::Numbers:
        return "numbers";
    case ParamType::ChannelCurves:
        return "curves";
    case ParamType::PoseGroups:
        return "poses";
    }
    return "text";
}

bool is_a_promised_name(std::string_view name) { return !name.empty() && name.front() != '_'; }

}
}
