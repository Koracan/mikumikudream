#include "operators/camera_family.h"

#include "eval/motion_edit.h"
#include "core/text_builder.h"
#include "operators/answer.h"
#include "operators/edit_writes_internal.h"
#include "operators/operator.h"
#include "operators/registry.h"

namespace mmdm {
namespace operators {

namespace {

//   The camera key's own call: the one writer answers, under this name, so a refusal names the call that made it.
AnswerWith<EditData> camera_key_set(const Params &params, OperatorData data, const EditData &edit,
                                    const session::View &, const session::EditStack &history) {
    return camera_key_written("camera_set_key", params, data, edit, history);
}

//   The face and the purity are read off the implementation, never written in a declaration: these lines are what
//   proves it. This call writes one camera key of the edit data, and not one cell of the state beside the three values.
static_assert(writes_of_implementation<decltype(&camera_key_set)> == Writes{true, false, false});
static_assert(!touches_state_of_implementation<decltype(&camera_key_set)>);

}

//   The five numbers of one framing: what a camera looks at, how it is turned, how far it stands, how wide it sees and
//   which projection it sees with. The call that writes a key and the call that seats the viewport's camera declare
//   them here once, so a number means the same thing in both.
std::vector<OperatorParam> camera_framing_params() {
    return std::vector<OperatorParam>{
        OperatorParam{"look_at", false,
                      "x,y,z: the point the camera looks at (the MMD camera's own units); left out keeps what the frame"
                      " already reads",
                      "", ParamType::Numbers, 3},
        OperatorParam{
            "rotation", false,
            "x,y,z,w quaternion in VMD order: the camera's own rotation; left out keeps what the frame already"
            " reads",
            "", ParamType::Numbers, 4},
        OperatorParam{"distance", false,
                      "the MMD camera's distance; NEGATIVE means the eye stands in front of the look-at point; left out"
                      " keeps what the frame already reads",
                      "", ParamType::Number},
        OperatorParam{"fov", false, "the field of view in degrees; left out keeps what the frame already reads", "",
                      ParamType::Number},
        OperatorParam{"perspective", false,
                      "true for the perspective camera, false for the orthographic one; left out keeps what the frame"
                      " already reads",
                      kSwitchValues, ParamType::Switch},
    };
}

void register_camera_family() {
    Operator camera_set_key{"camera_set_key", OperatorVisibility::Visible};
    camera_set_key.set_implementation(camera_key_set);
    camera_set_key.summary =
        "insert or replace one camera key of the scene's own track at frame, leaving every other camera key untouched:"
        " this call writes the numbers it names and any number of the key's channel curves, and a part it leaves out"
        " keeps what the key already reads - a frame with no key reads the camera track's own framing there and takes"
        " the neighbour key's curves. The field of view lands as whole degrees, and a frame that already carries two"
        " records is refused by name, because the evaluator would silently pick the later one. The camera track belongs"
        " to the scene and not to any model. Its data is the key as it now reads - frame, look_at, rotation, distance,"
        " fov, perspective and the six curves - plus action (inserted or replaced); no_op means the key already read"
        " exactly these numbers and curves, so nothing was written";
    camera_set_key.params = camera_framing_params();
    camera_set_key.params.insert(camera_set_key.params.begin(),
                                 OperatorParam{"frame", true, "the frame to write the camera key at, as a whole number",
                                               "", ParamType::Integer});
    camera_set_key.params.push_back(
        OperatorParam{"interpolation", false,
                      TextBuilder()
                          .literal("the curves this call writes, as a dict of channel name to its four numbers,"
                                   " each in ")
                          .literal(curve_range_text())
                          .literal(" in the VMD order x1,y1,x2,y2: {'rotation': [x1, y1, x2, y2]} writes that one"
                                   " channel. A channel it does not name keeps the key's own curve")
                          .take(),
                      camera_curve_channel_names(), ParamType::ChannelCurves});
    camera_set_key.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_camera_key_set_data(data, CameraKeyframe{}, true, true);
        write_camera_key_set_data(data, CameraKeyframe{}, false, false);
    };
    add_operator(camera_set_key);
}

}
}
