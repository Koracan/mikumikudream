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

MMDM_BIND(
    camera_set_key, camera_key_set, nullptr, declare_report<Report>,
    "insert or replace one camera key of the scene's own track at frame, leaving every other camera key untouched:"
    " this call writes the numbers it names and any number of the key's channel curves, and a part it leaves out"
    " keeps what the key already reads - a frame with no key reads the camera track's own framing there and takes"
    " the neighbour key's curves. The field of view lands as whole degrees, and a frame that already carries two"
    " records is refused by name, because the evaluator would silently pick the later one. The camera track belongs"
    " to the scene and not to any model. Its data is the key as it now reads - frame, look_at, rotation, distance,"
    " fov, perspective and the six curves - plus action (inserted or replaced); no_op means the key already read"
    " exactly these numbers and curves, so nothing was written")

}
