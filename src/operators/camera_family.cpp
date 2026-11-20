#include "operators/camera_family.h"

#include "session/edit_data_write.h"
#include "eval/ik_cli_text.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/write_gates.h"

#include <cmath>
#include <cstddef>
#include <string>
#include <utility>

namespace mmdm {
namespace operators {

namespace {

//   The far bound a camera key may land on: a key on a frame the timeline can never walk to is not a key, and the
//   number is the one the old writer measured the request against.
constexpr int kTheFarthestCameraFrame = 2147483647;

int degrees_without_the_fraction(float degrees) { return static_cast<int>(std::lround(degrees)); }

bool same_key(const CameraKeyframe &left, const CameraKeyframe &right) {
    return left.frame == right.frame && left.look_at.x == right.look_at.x && left.look_at.y == right.look_at.y &&
           left.look_at.z == right.look_at.z && left.angle.x == right.angle.x && left.angle.y == right.angle.y &&
           left.angle.z == right.angle.z && left.distance == right.distance && left.fov == right.fov &&
           left.perspective == right.perspective && left.ix.x1 == right.ix.x1 && left.ix.y1 == right.ix.y1 &&
           left.ix.x2 == right.ix.x2 && left.ix.y2 == right.ix.y2 && left.iy.x1 == right.iy.x1 &&
           left.iy.y1 == right.iy.y1 && left.iy.x2 == right.iy.x2 && left.iy.y2 == right.iy.y2 &&
           left.iz.x1 == right.iz.x1 && left.iz.y1 == right.iz.y1 && left.iz.x2 == right.iz.x2 &&
           left.iz.y2 == right.iz.y2 && left.irotation.x1 == right.irotation.x1 &&
           left.irotation.y1 == right.irotation.y1 && left.irotation.x2 == right.irotation.x2 &&
           left.irotation.y2 == right.irotation.y2 && left.idistance.x1 == right.idistance.x1 &&
           left.idistance.y1 == right.idistance.y1 && left.idistance.x2 == right.idistance.x2 &&
           left.idistance.y2 == right.idistance.y2 && left.ifov.x1 == right.ifov.x1 && left.ifov.y1 == right.ifov.y1 &&
           left.ifov.x2 == right.ifov.x2 && left.ifov.y2 == right.ifov.y2;
}

//   The key this call writes, once the six numbers have been read: the gate takes the whole key, because a write that
//   left one number out would rewrite that number with something nobody named.
struct CameraKeyRequest {
    CameraKeyframe key;
};

//   One camera key read off the parameters, with every refusal the old writer answered a request with. A missing
//   parameter is the door's own refusal (the parameter table is the one declaration of what a key needs); these are
//   the values that fit the type but cannot be a key.
bool camera_key_this_call_names(const Params &params, CameraKeyRequest *out, std::string *refusal) {
    int frame = 0;
    if (const std::string problem = param_integer(params, "camera_set_key", "frame", &frame); !problem.empty()) {
        *refusal = "camera_set_key: refusing: --frame must be a whole number (got '" + param_text(params, "frame") +
                   "'); nothing was done";
        return false;
    }
    if (frame < 0) {
        *refusal = "camera_set_key: refusing: --frame must be a non-negative whole number (got '" +
                   param_text(params, "frame") + "'); nothing was done";
        return false;
    }
    if (frame > kTheFarthestCameraFrame) {
        *refusal = "camera_set_key: refusing: frame " + std::to_string(frame) + " is outside [0, " +
                   std::to_string(kTheFarthestCameraFrame) +
                   "]: a camera key lands on a frame that can be walked to; nothing was done";
        return false;
    }
    std::string why;
    if (!ik_parse_triple(param_text(params, "look_at"), out->key.look_at, why)) {
        *refusal = "camera_set_key: refusing: --look_at needs x,y,z (" + why + "); nothing was written";
        return false;
    }
    if (!ik_parse_triple(param_text(params, "angle"), out->key.angle, why)) {
        *refusal = "camera_set_key: refusing: --angle needs x,y,z in radians (" + why + "); nothing was written";
        return false;
    }
    double distance = 0.0;
    if (!ik_parse_float(param_text(params, "distance"), distance)) {
        *refusal = "camera_set_key: refusing: --distance expects a number, got '" + param_text(params, "distance") +
                   "'; nothing was done";
        return false;
    }
    double fov = 0.0;
    if (!ik_parse_float(param_text(params, "fov"), fov)) {
        *refusal = "camera_set_key: refusing: --fov expects a number of degrees, got '" + param_text(params, "fov") +
                   "'; nothing was done";
        return false;
    }
    const std::string perspective = param_text(params, "perspective");
    out->key.frame = static_cast<FrameIndex>(frame);
    out->key.distance = static_cast<float>(distance);
    out->key.fov = degrees_without_the_fraction(static_cast<float>(fov));
    out->key.perspective = perspective != "off";
    if (!std::isfinite(out->key.distance) || !std::isfinite(static_cast<float>(fov)) ||
        !std::isfinite(out->key.look_at.x) || !std::isfinite(out->key.look_at.y) ||
        !std::isfinite(out->key.look_at.z) || !std::isfinite(out->key.angle.x) || !std::isfinite(out->key.angle.y) ||
        !std::isfinite(out->key.angle.z)) {
        *refusal = "camera_set_key: refusing: one of the six numbers is not a finite number: a camera key with a NaN in"
                   " it would make every frame it drives unrenderable, so nothing was written";
        return false;
    }
    return true;
}

//   What one camera key wrote: the six numbers the key holds, whether this call wrote it at all, and where the
//   document's end stands afterwards. A frame that already carried exactly these numbers writes no_op instead of an
//   action, because a replace that lands the same six numbers makes no step.
void write_the_camera_key_facts(OperatorData data, const CameraKeyframe &key, FrameIndex end, bool replaced,
                                bool moved) {
    data.key("frame").integer(static_cast<long long>(key.frame));
    data.key("look_at").begin_array().number(key.look_at.x).number(key.look_at.y).number(key.look_at.z).end_array();
    data.key("angle").begin_array().number(key.angle.x).number(key.angle.y).number(key.angle.z).end_array();
    data.key("distance").number(key.distance);
    data.key("fov").integer(key.fov);
    data.key("perspective").truth(key.perspective);
    if (!moved) {
        data.key("no_op").truth(true);
        return;
    }
    data.key("written").truth(true);
    data.key("action").text(replaced ? "replaced" : "inserted");
    data.key("end_frame").integer(static_cast<long long>(end));
}

AnswerWith<EditData> camera_key_that_lands(const Params &params, OperatorData data, const EditData &edit,
                                           const session::View &, const session::EditStack &) {
    AnswerWith<EditData> answer;
    CameraKeyRequest request;
    std::string refusal;
    if (!camera_key_this_call_names(params, &request, &refusal))
        return keep_the_document(std::move(answer), edit, refusal);
    const std::size_t at = edit.camera_keys().count_at(request.key.frame);
    if (at >= 2) {
        return keep_the_document(std::move(answer), edit,
                                 "camera_set_key: refusing: the camera track already carries " + std::to_string(at) +
                                     " keys at frame " + std::to_string(request.key.frame) +
                                     ": the key at this frame is AMBIGUOUS, the evaluator would silently pick the later"
                                     " one, so this operator refuses instead of picking for you - nothing was written");
    }
    const CameraKeyframe *held = edit.camera_keys().find(request.key.frame);
    if (held != nullptr && same_key(*held, request.key)) {
        write_the_camera_key_facts(data, request.key, timeline_end(edit), true, false);
        answer.edit() = edit;
        return answer;
    }
    CameraKeyWrite write;
    write.frame = request.key.frame;
    write.has_key = true;
    write.key = request.key;
    WrittenEdit written = a_camera_key_written(edit, write);
    if (!written.landed())
        return keep_the_document(std::move(answer), edit,
                                 "camera_set_key: refusing: " + written.problem +
                                     "; nothing was written and no edit was recorded");
    //   A camera key moves the end its keys reach, and the end lives in the document's own project cell: the one settle
    //   writes it, so a save writes the numbers this value already holds.
    const bool replaced = held != nullptr;
    answer.edit() = value_with_its_ends_settled(std::move(written.value));
    write_the_camera_key_facts(data, request.key, timeline_end(answer.edit()), replaced, true);
    return answer;
}

//   The face and the purity are read off the implementation, never written in a declaration: these lines are what
//   proves it. This call writes one camera key of the edit data, and not one cell of the state beside the three values.
static_assert(writes_of_the_implementation<decltype(&camera_key_that_lands)> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<decltype(&camera_key_that_lands)>);

}

void register_the_camera_family() {
    Operator camera_set_key{"camera_set_key", OperatorVisibility::Visible};
    camera_set_key.set_the_implementation(camera_key_that_lands);
    camera_set_key.summary =
        "write one camera key of the scene's own track: camera_set_key(frame, look_at, angle, distance, fov,"
        " perspective). One key is the whole framing (six numbers), the six curves are VMD's linear ones and the field"
        " of view lands as whole degrees; a key at that frame is replaced whole and a track that already carries two"
        " keys at that frame is refused by name, because the evaluator would silently pick the later one. The camera"
        " track belongs to the scene and not to any model. Its data says what happened: frame, look_at, angle,"
        " distance, fov and perspective are the key it wrote, action is inserted or replaced, end_frame is where the"
        " document ends afterwards, and no_op means the frame already carried exactly these six numbers, so nothing was"
        " written and no step was made";
    camera_set_key.params = {
        OperatorParam{"frame", true, "the frame to write the camera key at, as a whole number", "", ParamType::Integer},
        OperatorParam{"look_at", true, "x,y,z: the point the camera looks at (the MMD camera's own units)", "",
                      ParamType::Numbers},
        OperatorParam{"angle", true, "x,y,z: the camera's own rotation in radians", "", ParamType::Numbers},
        OperatorParam{"distance", true,
                      "the MMD camera's distance; NEGATIVE means the eye stands in front of the look-at point", "",
                      ParamType::Number},
        OperatorParam{"fov", true, "the field of view in degrees; the key carries it as whole degrees", "",
                      ParamType::Number},
        OperatorParam{"perspective", false, "on (the default) for the perspective camera, off for the orthographic one",
                      "on,off", ParamType::Switch}};
    camera_set_key.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_camera_key_facts(data, CameraKeyframe{}, 0, false, true);
        write_the_camera_key_facts(data, CameraKeyframe{}, 0, true, false);
    };
    add_operator(camera_set_key);
}

}
}
