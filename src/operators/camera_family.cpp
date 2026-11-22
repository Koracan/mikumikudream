#include "operators/camera_family.h"

#include "session/edit_data_write.h"
#include "core/key_types.h"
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

int degrees_without_fraction(float degrees) { return static_cast<int>(std::lround(degrees)); }

bool same_key(const CameraKeyframe &left, const CameraKeyframe &right) {
    return left.frame == right.frame && left.look_at.x == right.look_at.x && left.look_at.y == right.look_at.y &&
           left.look_at.z == right.look_at.z && left.rotation.x == right.rotation.x &&
           left.rotation.y == right.rotation.y && left.rotation.z == right.rotation.z &&
           left.rotation.w == right.rotation.w && left.distance == right.distance && left.fov == right.fov &&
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

//   The key this call writes, once its numbers have been read: the gate takes the whole key, because a write that
//   left one number out would rewrite that number with something nobody named.
struct CameraKeyRequest {
    CameraKeyframe key;
};

//   One camera key read off the parameters, with every refusal the old writer answered a request with. A missing
//   parameter is the door's own refusal (the parameter table is the one declaration of what a key needs), and a value of
//   the wrong kind was refused where it was converted; these are the values that fit the declaration but cannot be a key.
bool camera_key_this_call_names(const Params &params, CameraKeyRequest *out, std::string *refusal) {
    const long long frame = param_integer(params, "frame");
    if (frame < 0) {
        *refusal = "camera_set_key: refusing: --frame must be a non-negative whole number (got '" +
                   std::to_string(frame) + "'); nothing was done";
        return false;
    }
    if (frame > kTheFarthestCameraFrame) {
        *refusal = "camera_set_key: refusing: frame " + std::to_string(frame) + " is outside [0, " +
                   std::to_string(kTheFarthestCameraFrame) +
                   "]: a camera key lands on a frame that can be walked to; nothing was done";
        return false;
    }
    const NumbersView look_at = param_numbers(params, "look_at");
    const NumbersView rotation = param_numbers(params, "rotation");
    const double distance = param_number(params, "distance");
    const double fov = param_number(params, "fov");
    out->key.look_at =
        Vec3{static_cast<float>(look_at[0]), static_cast<float>(look_at[1]), static_cast<float>(look_at[2])};
    out->key.rotation = Vec4{static_cast<float>(rotation[0]), static_cast<float>(rotation[1]),
                             static_cast<float>(rotation[2]), static_cast<float>(rotation[3])};
    out->key.frame = static_cast<FrameIndex>(frame);
    out->key.distance = static_cast<float>(distance);
    out->key.fov = degrees_without_fraction(static_cast<float>(fov));
    //   Not naming the perspective names the perspective camera: that is the default this call has always had.
    out->key.perspective = param_named(params, "perspective") ? param_switch(params, "perspective") : true;
    if (!std::isfinite(out->key.distance) || !std::isfinite(static_cast<float>(fov)) ||
        !std::isfinite(out->key.look_at.x) || !std::isfinite(out->key.look_at.y) ||
        !std::isfinite(out->key.look_at.z) || !std::isfinite(out->key.rotation.x) ||
        !std::isfinite(out->key.rotation.y) || !std::isfinite(out->key.rotation.z) ||
        !std::isfinite(out->key.rotation.w)) {
        *refusal = "camera_set_key: refusing: one of the numbers is not a finite number: a camera key with a NaN in"
                   " it would make every frame it drives unrenderable, so nothing was written";
        return false;
    }
    return true;
}

//   What one camera key wrote: the numbers the key holds, whether this call wrote it at all, and the last frame
//   the keys reach afterwards. A frame that already carried exactly these numbers writes no_op instead of an action,
//   because a replace that lands the same numbers makes no step.
void write_camera_key_write_facts(OperatorData data, const CameraKeyframe &key, FrameIndex max_key, bool replaced,
                                  bool moved) {
    data.key("frame").integer(static_cast<long long>(key.frame));
    data.key("look_at").begin_array().number(key.look_at.x).number(key.look_at.y).number(key.look_at.z).end_array();
    data.key("rotation")
        .begin_array()
        .number(key.rotation.x)
        .number(key.rotation.y)
        .number(key.rotation.z)
        .number(key.rotation.w)
        .end_array();
    data.key("distance").number(key.distance);
    data.key("fov").integer(key.fov);
    data.key("perspective").truth(key.perspective);
    if (!moved) {
        data.key("no_op").truth(true);
        return;
    }
    data.key("written").truth(true);
    data.key("action").text(replaced ? "replaced" : "inserted");
    data.key("max_key_frame").integer(static_cast<long long>(max_key));
}

AnswerWith<EditData> camera_key_that_lands(const Params &params, OperatorData data, const EditData &edit,
                                           const session::View &, const session::EditStack &) {
    AnswerWith<EditData> answer;
    CameraKeyRequest request;
    std::string refusal;
    if (!camera_key_this_call_names(params, &request, &refusal))
        return keep_document(std::move(answer), edit, refusal);
    const std::size_t at = edit.camera_keys().count_at(request.key.frame);
    if (at >= 2) {
        return keep_document(std::move(answer), edit,
                             "camera_set_key: refusing: the camera track already carries " + std::to_string(at) +
                                 " keys at frame " + std::to_string(request.key.frame) +
                                 ": the key at this frame is AMBIGUOUS, the evaluator would silently pick the later"
                                 " one, so this operator refuses instead of picking for you - nothing was written");
    }
    const CameraKeyframe *held = edit.camera_keys().find(request.key.frame);
    if (held != nullptr && same_key(*held, request.key)) {
        write_camera_key_write_facts(data, request.key, max_key_frame(edit), true, false);
        answer.edit() = edit;
        return answer;
    }
    CameraKeyWrite write;
    write.frame = request.key.frame;
    write.has_key = true;
    write.key = request.key;
    WrittenEdit written = a_camera_key_written(edit, write);
    if (!written.landed())
        return keep_document(std::move(answer), edit,
                             "camera_set_key: refusing: " + written.problem +
                                 "; nothing was written and no edit was recorded");
    const bool replaced = held != nullptr;
    answer.edit() = std::move(written.value);
    write_camera_key_write_facts(data, request.key, max_key_frame(answer.edit()), replaced, true);
    return answer;
}

//   The face and the purity are read off the implementation, never written in a declaration: these lines are what
//   proves it. This call writes one camera key of the edit data, and not one cell of the state beside the three values.
static_assert(writes_of_implementation<decltype(&camera_key_that_lands)> == Writes{true, false, false});
static_assert(!touches_state_of_implementation<decltype(&camera_key_that_lands)>);

}

void register_camera_family() {
    Operator camera_set_key{"camera_set_key", OperatorVisibility::Visible};
    camera_set_key.set_implementation(camera_key_that_lands);
    camera_set_key.summary =
        "write one camera key of the scene's own track: camera_set_key(frame, look_at, rotation, distance, fov,"
        " perspective). One key is the whole framing, the six curves are VMD's linear ones and the field of view lands"
        " as whole degrees; a key at that frame is replaced whole and a track that already carries two keys at that"
        " frame is refused by name, because the evaluator would silently pick the later one. The camera track belongs"
        " to the scene and not to any model. Its data says what happened: frame, look_at, rotation, distance, fov and"
        " perspective are the key it wrote, action is inserted or replaced, max_key_frame is the last frame the keys"
        " reach afterwards, and no_op means the frame already carried exactly these numbers, so nothing was written";
    camera_set_key.params = {
        OperatorParam{"frame", true, "the frame to write the camera key at, as a whole number", "", ParamType::Integer},
        OperatorParam{"look_at", true, "x,y,z: the point the camera looks at (the MMD camera's own units)", "",
                      ParamType::Numbers},
        OperatorParam{"rotation", true, "x,y,z,w quaternion in VMD order: the camera's own rotation", "",
                      ParamType::Numbers},
        OperatorParam{"distance", true,
                      "the MMD camera's distance; NEGATIVE means the eye stands in front of the look-at point", "",
                      ParamType::Number},
        OperatorParam{"fov", true, "the field of view in degrees; the key carries it as whole degrees", "",
                      ParamType::Number},
        OperatorParam{"perspective", false,
                      "true (the default) for the perspective camera, false for the orthographic one", "true,false",
                      ParamType::Switch}};
    camera_set_key.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_camera_key_write_facts(data, CameraKeyframe{}, 0, false, true);
        write_camera_key_write_facts(data, CameraKeyframe{}, 0, true, false);
    };
    add_operator(camera_set_key);
}

}
}
