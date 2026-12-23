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

void declare_none(io::DataSink &) {}

AnswerWith<EditData> camera_key_set(const op::camera_set_key &params, const EditData &edit, const session::View &,
                                    const session::EditStack &) {
    return camera_key_written(params.operator_name, params, edit);
}

}

MMDM_BIND(camera_set_key, camera_key_set, nullptr, declare_none,
          "insert or replace one camera key of the scene's track at one frame, leaving every other camera key "
          "untouched. The camera track belongs to the scene and not to any model")

}
