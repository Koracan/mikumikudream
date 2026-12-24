module;
#include "core/display_options.h"

#include <cstddef>
#include "io/data_sink.h"
#include <concepts>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>
#include <cstdint>
#include "core/gesture_override.h"
#include "core/camera.h"
#include "core/editor_camera.h"
#include <iterator>
#include "core/evaluation_model_sources.h"
#include "core/physics_profile.h"
#include "core/pose_set.h"
#include "core/project_value.h"

module mmdm.operator_base;

import mmdm.cpu_render;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.persistent;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

VerdictWith<EditData> keep_edit_data(VerdictWith<EditData> answer, const EditData &edit, const std::string &why) {
    answer.edit() = edit;
    answer.refuse(why);
    return answer;
}

VerdictWith<EditData> keep_edit_data(VerdictWith<EditData> answer, const EditData &edit, const TextBuilder &why) {
    return keep_edit_data(std::move(answer), edit, std::string(why.value()));
}

VerdictWith<EditData, session::View> keep_both(VerdictWith<EditData, session::View> answer, const EditData &edit,
                                               const session::View &view, const std::string &why) {
    answer.edit() = edit;
    answer.view() = view;
    answer.refuse(why);
    return answer;
}

VerdictWith<EditData, session::View> keep_both(VerdictWith<EditData, session::View> answer, const EditData &edit,
                                               const session::View &view, const TextBuilder &why) {
    return keep_both(std::move(answer), edit, view, std::string(why.value()));
}

}
}
