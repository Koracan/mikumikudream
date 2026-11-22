#include "operators/key_reads.h"

#include "core/edit_values.h"
#include "core/key_types.h"
#include "eval/motion_edit.h"
#include "operators/answer.h"
#include "operators/edit_writes_internal.h"
#include "operators/operator.h"
#include "operators/registry.h"

#include <cstddef>
#include <limits>
#include <string>

namespace mmdm {
namespace operators {

namespace {

//   The highest frame an address can name: a frame beyond this one is not cast down to a frame it is not.
constexpr long long kTheHighestFrame = std::numeric_limits<FrameIndex>::max();

const char *const kTheBoneThisCallNames = "the bone name, matched the way MMD matches it";
const char *const kTheFrameThisCallReads = "the frame whose key is read, as a whole number";
const char *const kTheModelThisCallReads =
    "which model the key belongs to, by the identity the readings report (#3); left out (or None) means the model this"
    " session is on";

std::string frame_refused(const std::string &op, const char *parameter, long long frame) {
    if (frame < 0)
        return op + ": refusing: " + parameter + " " + std::to_string(frame) +
               " is negative: the timeline has no position below zero, so no key stands there; nothing was read";
    if (frame > kTheHighestFrame)
        return op + ": refusing: " + parameter + " " + std::to_string(frame) +
               " is beyond the highest frame a frame number holds (" + std::to_string(kTheHighestFrame) +
               "); nothing was read";
    return {};
}

std::string bone_refused(const std::string &op, const ModelAsset &asset, const std::string &bone) {
    return op + ": refusing: bone '" + bone + "' is not in model '" + asset.name + "' (" +
           std::to_string(asset.skeleton.bones.size()) + " bones: " + bone_name_list(asset.skeleton) +
           "); refusing instead of reading a key nothing could reach (VMD tracks are matched by name); nothing was"
           " read";
}

//   Two records do not name one key, so no value is picked for the caller.
void write_bone_key_reading(OperatorData data, const std::string &bone, FrameIndex frame, const BoneKeyframe *key,
                            std::size_t records) {
    if (key != nullptr) {
        write_bone_key_facts(data, bone, *key);
    } else {
        data.key("bone").text(bone);
        data.key("frame").integer(static_cast<long long>(frame));
    }
    data.key("found").truth(records >= 1);
    data.key("records").integer(static_cast<long long>(records));
}

void write_camera_key_reading(OperatorData data, FrameIndex frame, const CameraKeyframe *key, std::size_t records) {
    if (key != nullptr) {
        write_camera_key_facts(data, *key);
    } else {
        data.key("frame").integer(static_cast<long long>(frame));
    }
    data.key("found").truth(records >= 1);
    data.key("records").integer(static_cast<long long>(records));
}

void write_bone_key_record(OperatorData data, const std::string &bone, const BoneKeyframe &key, std::size_t records) {
    write_bone_key_facts(data, bone, key);
    data.key("records").integer(static_cast<long long>(records));
}

void write_camera_key_record(OperatorData data, const CameraKeyframe &key, std::size_t records) {
    write_camera_key_facts(data, key);
    data.key("records").integer(static_cast<long long>(records));
}

bool bone_of_this_call(const std::string &op, const Params &params, const EditData &edit, const session::View &view,
                       ModelCells *cells, std::string *bone, std::string *refusal) {
    std::string why;
    if (!model_of_this_call(params, edit, view, cells, &why)) {
        *refusal = op + ": refusing: " + why + "; nothing was read";
        return false;
    }
    *bone = std::string(param_text(params, "bone"));
    if (cells->asset->skeleton.find(*bone) < 0) {
        *refusal = bone_refused(op, *cells->asset, *bone);
        return false;
    }
    return true;
}

//   Both ends are checked before a record is read, so a range that cannot run refuses rather than answering an empty
//   list.
bool range_of_this_call(const std::string &op, const Params &params, long long *first, long long *last,
                        bool *bounded_last, std::string *refusal) {
    *first = 0;
    if (param_named(params, "first_frame")) {
        *first = param_integer(params, "first_frame");
        if (const std::string outside = frame_refused(op, "--first_frame", *first); !outside.empty()) {
            *refusal = outside;
            return false;
        }
    }
    *bounded_last = param_named(params, "last_frame");
    *last = 0;
    if (!*bounded_last)
        return true;
    *last = param_integer(params, "last_frame");
    if (const std::string outside = frame_refused(op, "--last_frame", *last); !outside.empty()) {
        *refusal = outside;
        return false;
    }
    if (*last < *first) {
        *refusal = op + ": refusing: first frame " + std::to_string(*first) + " is beyond last frame " +
                   std::to_string(*last) + ": a range runs from its first frame to its last; nothing was read";
        return false;
    }
    return true;
}

template <class Key> bool in_range(const Key &key, long long first, long long last, bool bounded_last) {
    if (static_cast<long long>(key.frame) < first)
        return false;
    return !bounded_last || static_cast<long long>(key.frame) <= last;
}

}

Answer a_bone_key_read(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                       const session::EditStack &) {
    const std::string op = "motion_key";
    Answer answer;
    ModelCells cells;
    std::string bone;
    std::string refusal;
    if (!bone_of_this_call(op, params, edit, view, &cells, &bone, &refusal)) {
        answer.refuse(refusal);
        return answer;
    }
    const long long frame = param_integer(params, "frame");
    if (const std::string outside = frame_refused(op, "--frame", frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const BoneTrackValue *track = bone_track_named(*cells.motion, bone);
    const std::size_t records = track == nullptr ? 0 : track->keyframes.count_at(at);
    write_bone_key_reading(data, bone, at, records == 1 ? track->keyframes.find(at) : nullptr, records);
    return answer;
}

Answer the_bone_keys_of_a_range(const Params &params, OperatorData data, const EditData &edit,
                                const session::View &view, const session::EditStack &) {
    const std::string op = "motion_keys";
    Answer answer;
    ModelCells cells;
    std::string bone;
    std::string refusal;
    if (!bone_of_this_call(op, params, edit, view, &cells, &bone, &refusal)) {
        answer.refuse(refusal);
        return answer;
    }
    long long first = 0;
    long long last = 0;
    bool bounded_last = false;
    if (!range_of_this_call(op, params, &first, &last, &bounded_last, &refusal)) {
        answer.refuse(refusal);
        return answer;
    }
    const BoneTrackValue *track = bone_track_named(*cells.motion, bone);
    data.key("keys").begin_array();
    if (track != nullptr) {
        track->keyframes.for_each([&](const BoneKeyframe &key) {
            if (!in_range(key, first, last, bounded_last))
                return;
            data.begin_object();
            write_bone_key_record(data, bone, key, track->keyframes.count_at(key.frame));
            data.end_object();
        });
    }
    data.end_array();
    return answer;
}

Answer a_camera_key_read(const Params &params, OperatorData data, const EditData &edit, const session::View &,
                         const session::EditStack &) {
    const std::string op = "camera_key";
    Answer answer;
    const long long frame = param_integer(params, "frame");
    if (const std::string outside = frame_refused(op, "--frame", frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const std::size_t records = edit.camera_keys().count_at(at);
    write_camera_key_reading(data, at, records == 1 ? edit.camera_keys().find(at) : nullptr, records);
    return answer;
}

Answer the_camera_keys_of_a_range(const Params &params, OperatorData data, const EditData &edit, const session::View &,
                                  const session::EditStack &) {
    const std::string op = "camera_keys";
    Answer answer;
    long long first = 0;
    long long last = 0;
    bool bounded_last = false;
    std::string refusal;
    if (!range_of_this_call(op, params, &first, &last, &bounded_last, &refusal)) {
        answer.refuse(refusal);
        return answer;
    }
    const PersistentKeyMap<CameraKeyframe> &keys = edit.camera_keys();
    data.key("keys").begin_array();
    keys.for_each([&](const CameraKeyframe &key) {
        if (!in_range(key, first, last, bounded_last))
            return;
        data.begin_object();
        write_camera_key_record(data, key, keys.count_at(key.frame));
        data.end_object();
    });
    data.end_array();
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Every one of the four reads the three values and writes none of them.
static_assert(writes_of_implementation<decltype(&a_bone_key_read)>.empty());
static_assert(writes_of_implementation<decltype(&the_bone_keys_of_a_range)>.empty());
static_assert(writes_of_implementation<decltype(&a_camera_key_read)>.empty());
static_assert(writes_of_implementation<decltype(&the_camera_keys_of_a_range)>.empty());
static_assert(!touches_state_of_implementation<decltype(&a_bone_key_read)>);
static_assert(!touches_state_of_implementation<decltype(&the_bone_keys_of_a_range)>);
static_assert(!touches_state_of_implementation<decltype(&a_camera_key_read)>);
static_assert(!touches_state_of_implementation<decltype(&the_camera_keys_of_a_range)>);

namespace {

template <class Implementation> Operator a_key_reading(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Visible};
    op.set_implementation(run);
    return op;
}

OperatorParam bone_param() { return OperatorParam{"bone", true, kTheBoneThisCallNames, "", ParamType::Text}; }

OperatorParam frame_param() { return OperatorParam{"frame", true, kTheFrameThisCallReads, "", ParamType::Integer}; }

OperatorParam model_param() { return OperatorParam{"model", false, kTheModelThisCallReads, "", ParamType::Text}; }

OperatorParam first_frame_param() {
    return OperatorParam{"first_frame", false,
                         "the first frame of the range, as a whole number; left out means the track's own beginning",
                         "", ParamType::Integer};
}

OperatorParam last_frame_param() {
    return OperatorParam{"last_frame", false,
                         "the last frame of the range, as a whole number; left out means the track's own end", "",
                         ParamType::Integer};
}

}

void register_key_reads_family() {
    Operator one = a_key_reading("motion_key", a_bone_key_read);
    one.summary =
        "read one bone key at (bone, frame): its translation and rotation, each of its four curves, and whether it still"
        " carries the VMD interpolation block the file gave it. Its data names the address, says whether a key stands"
        " there (found) and how many records the frame carries (records), and gives the key's own fields only when"
        " exactly one record stands there - two records do not name one key, so none is picked. A bone this model does"
        " not carry is refused by name: motion_key(bone, frame, model)";
    one.params = {bone_param(), frame_param(), model_param()};
    one.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        const BoneKeyframe key;
        write_bone_key_reading(data, std::string(), 0, &key, 1);
        write_bone_key_reading(data, std::string(), 0, nullptr, 0);
    };
    add_operator(one);

    Operator range = a_key_reading("motion_keys", the_bone_keys_of_a_range);
    range.summary =
        "read every bone key of a range, or of the whole track when the range is left out: one object per record under"
        " keys, in canonical order (frame ascending, then the order the value carries), each carrying that frame's key"
        " fields and how many records stand at that frame. A range whose first frame is beyond its last is refused by"
        " name, and a bone this model does not carry is refused by name: motion_keys(bone, first_frame, last_frame,"
        " model)";
    range.params = {bone_param(), first_frame_param(), last_frame_param(), model_param()};
    range.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        const BoneKeyframe key;
        data.key("keys").begin_array();
        data.begin_object();
        write_bone_key_record(data, std::string(), key, 1);
        data.end_object();
        data.end_array();
    };
    add_operator(range);

    Operator camera = a_key_reading("camera_key", a_camera_key_read);
    camera.summary =
        "read one key of the scene's own camera track at (frame): its look-at point, rotation, distance, field of view,"
        " projection and six curves. Its data says whether a key stands there (found) and how many records the frame"
        " carries (records), and gives the key's own fields only when exactly one record stands there; a frame with no"
        " key answers found false: camera_key(frame)";
    camera.params = {frame_param()};
    camera.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        const CameraKeyframe key;
        write_camera_key_reading(data, 0, &key, 1);
        write_camera_key_reading(data, 0, nullptr, 0);
    };
    add_operator(camera);

    Operator camera_range = a_key_reading("camera_keys", the_camera_keys_of_a_range);
    camera_range.summary =
        "read every camera key of a range, or of the whole track when the range is left out: one object per record"
        " under keys, in canonical order (frame ascending, then the order the value carries), each carrying that"
        " frame's key fields and how many records stand at that frame. A range whose first frame is beyond its last is"
        " refused by name: camera_keys(first_frame, last_frame)";
    camera_range.params = {first_frame_param(), last_frame_param()};
    camera_range.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        const CameraKeyframe key;
        data.key("keys").begin_array();
        data.begin_object();
        write_camera_key_record(data, key, 1);
        data.end_object();
        data.end_array();
    };
    add_operator(camera_range);
}

}
}
