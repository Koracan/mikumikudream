#include "operators_next/camera_family.h"

#include "core/edit_data_write.h"
#include "core/log_line.h"
#include "eval/ik_cli_text.h"
#include "io/json_writer.h"
#include "operators_next/answer.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/values.h"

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

std::string vec3_text(const Vec3 &value) {
    return json::number(value.x) + "," + json::number(value.y) + "," + json::number(value.z);
}

bool the_same_key(const CameraKeyframe &left, const CameraKeyframe &right) {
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
bool the_camera_key_this_call_names(const Params &params, CameraKeyRequest *out, std::string *refusal) {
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

//   The keys the track already carries at one frame. One is the key this call replaces; two is AMBIGUOUS, and the
//   evaluator would silently pick the later one, so the call refuses instead of picking for anybody.
std::size_t the_keys_at_frame(const EditData &edit, FrameIndex frame) {
    std::size_t at = 0;
    edit.camera_keys().for_each([frame, &at](const CameraKeyframe &key) {
        if (key.frame == frame)
            at++;
    });
    return at;
}

const CameraKeyframe *the_key_at_frame(const EditData &edit, FrameIndex frame) {
    const CameraKeyframe *held = nullptr;
    edit.camera_keys().for_each([frame, &held](const CameraKeyframe &key) {
        if (held == nullptr && key.frame == frame)
            held = &key;
    });
    return held;
}

AnswerWith<EditData> the_camera_key_that_lands(const Params &params, const EditData &edit, const session::View &,
                                               const session::EditStack &) {
    AnswerWith<EditData> answer;
    answer.reading.shape = AnswerShape::Text;
    CameraKeyRequest request;
    std::string refusal;
    if (!the_camera_key_this_call_names(params, &request, &refusal))
        return keep_the_document(std::move(answer), edit, refusal);
    const std::size_t at = the_keys_at_frame(edit, request.key.frame);
    if (at >= 2) {
        return keep_the_document(std::move(answer), edit,
                                 "camera_set_key: refusing: the camera track already carries " + std::to_string(at) +
                                     " keys at frame " + std::to_string(request.key.frame) +
                                     ": the key at this frame is AMBIGUOUS, the evaluator would silently pick the later"
                                     " one, so this operator refuses instead of picking for you - nothing was written");
    }
    const CameraKeyframe *held = the_key_at_frame(edit, request.key.frame);
    if (held != nullptr && the_same_key(*held, request.key)) {
        answer.edit() = edit;
        const std::string message = "camera_set_key: frame " + std::to_string(request.key.frame) +
                                    " already carries exactly this key; nothing was written and no edit was recorded";
        answer.reading.text = message;
        answer.log.assign(1, log_line(LogLevel::Warn, message));
        return answer;
    }
    CameraKeyWrite write;
    write.frame = request.key.frame;
    write.has_key = true;
    write.key = request.key;
    EditDelta delta;
    std::size_t removed = 0;
    std::string problem;
    EditData landing = write_a_camera_key(edit, write, &delta, &removed, &problem);
    if (!problem.empty())
        return keep_the_document(std::move(answer), edit,
                                 "camera_set_key: refusing: " + problem +
                                     "; nothing was written and no edit was recorded");
    //   The two end numbers live in the document's own project cell, and a key moves the end its keys reach: they are
    //   written here as one fact, so a save writes the numbers the value already holds.
    landing = write_the_project(
        landing, the_project_with_its_ends(landing.project(), the_timeline_end(landing), the_live_end_of(landing)),
        nullptr);
    answer.edit() = std::move(landing);
    const std::string message =
        "camera_set_key: frame " + std::to_string(request.key.frame) + " " +
        (delta.camera.had_key ? "replaced" : "added") + " one camera key (look_at (" + vec3_text(request.key.look_at) +
        "), angle (" + vec3_text(request.key.angle) + "), distance " + json::number(request.key.distance) +
        ", field of view " + std::to_string(request.key.fov) + " whole degree(s), perspective " +
        (request.key.perspective ? "on" : "off") +
        "); the six curves are VMD's linear ones, and the end this document stands on is now frame " +
        std::to_string(the_timeline_end(answer.edit())) +
        "; this call wrote the edit data and nothing else: the view, which is where the selection stands, and the undo"
        " history are the ones this session already had";
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

//   The face and the purity are read off the implementation, never written in a declaration: these lines are what
//   proves it. This call writes one camera key of the edit data, and not one cell of the state beside the three values.
static_assert(writes_of_the_implementation<decltype(&the_camera_key_that_lands)> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<decltype(&the_camera_key_that_lands)>);

}

void register_the_camera_family() {
    Operator camera_set_key{"camera_set_key", OperatorVisibility::Visible};
    camera_set_key.set_the_implementation(the_camera_key_that_lands);
    camera_set_key.summary =
        "write one camera key of the scene's own track: camera_set_key(frame, look_at, angle, distance, fov,"
        " perspective). One key is the whole framing (six numbers), the six curves are VMD's linear ones and the field"
        " of view lands as whole degrees; a key at that frame is replaced whole and a track that already carries two"
        " keys at that frame is refused by name, because the evaluator would silently pick the later one. The camera"
        " track belongs to the scene and not to any model";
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
    add_operator(camera_set_key);
}

}
}
