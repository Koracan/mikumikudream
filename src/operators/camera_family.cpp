#include "operators/door_internal.h"
#include "operators/edit_writes_internal.h"

namespace mmdm::operators {

std::string camera_interpolation_help() {
    return TextBuilder()
        .literal("the curves this call writes, as a dict of channel name to its four numbers,"
                 " each in ")
        .literal(curve_range_text())
        .literal(" in the VMD order x1,y1,x2,y2: {'rotation': [x1, y1, x2, y2]} writes that one"
                 " channel. A channel it does not name keeps the key's own curve")
        .take();
}

namespace {

AnswerWith<EditData> camera_key_set(const op::camera_set_key &params, ReportTo<CameraKeyOutcome> output,
                                    const EditData &edit, const session::View &, const session::EditStack &) {
    return camera_key_written(params.operator_name, params, output, edit);
}

}

MMDM_BIND(camera_set_key, camera_key_set, nullptr, declare_report<Report>,
          "insert or replace one camera key of the scene's track at one frame, leaving every other camera key "
          "untouched. The camera track belongs to the scene and not to any model. Its data is the key as it now "
          "reads - frame, look_at, rotation, distance, fov, perspective and the six curves - plus action (inserted "
          "or replaced); no_op means the key already read exactly these numbers and curves, so nothing was written")

}
