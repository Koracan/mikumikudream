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
const char *const kTheMorphThisCallNames = "the morph name, matched the way MMD matches it";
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

std::string morph_refused(const std::string &op, const ModelAsset &asset, const std::string &morph) {
    return op + ": refusing: morph '" + morph + "' is not in model '" + asset.name + "' (" +
           std::to_string(asset.morphs.size()) + " morph(s): " + morph_name_list(&asset) +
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

//   The same for one morph key: it carries a weight and no curves, and the weight is the reading of the one record that
//   stands at that frame.
void write_morph_key_reading(OperatorData data, const std::string &morph, FrameIndex frame, const MorphKeyframe *key,
                             std::size_t records) {
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    if (key != nullptr)
        data.key("weight").number(static_cast<double>(key->weight));
    data.key("found").truth(records >= 1);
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

bool morph_of_this_call(const std::string &op, const Params &params, const EditData &edit, const session::View &view,
                        ModelCells *cells, std::string *morph, std::string *refusal) {
    std::string why;
    if (!model_of_this_call(params, edit, view, cells, &why)) {
        *refusal = op + ": refusing: " + why + "; nothing was read";
        return false;
    }
    *morph = std::string(param_text(params, "morph"));
    if (model_carries_morph(*cells->asset, *morph))
        return true;
    *refusal = morph_refused(op, *cells->asset, *morph);
    return false;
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

Answer a_morph_key_read(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                        const session::EditStack &) {
    const std::string op = "motion_morph_key";
    Answer answer;
    ModelCells cells;
    std::string morph;
    std::string refusal;
    if (!morph_of_this_call(op, params, edit, view, &cells, &morph, &refusal)) {
        answer.refuse(refusal);
        return answer;
    }
    const long long frame = param_integer(params, "frame");
    if (const std::string outside = frame_refused(op, "--frame", frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const MorphTrackValue *track = morph_track_named(*cells.motion, morph);
    const std::size_t records = track == nullptr ? 0 : track->keyframes.count_at(at);
    write_morph_key_reading(data, morph, at, records == 1 ? track->keyframes.find(at) : nullptr, records);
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

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Every one of the three reads the three values and writes none of them.
static_assert(writes_of_implementation<decltype(&a_bone_key_read)>.empty());
static_assert(writes_of_implementation<decltype(&a_morph_key_read)>.empty());
static_assert(writes_of_implementation<decltype(&a_camera_key_read)>.empty());
static_assert(!touches_state_of_implementation<decltype(&a_bone_key_read)>);
static_assert(!touches_state_of_implementation<decltype(&a_morph_key_read)>);
static_assert(!touches_state_of_implementation<decltype(&a_camera_key_read)>);

namespace {

template <class Implementation> Operator a_key_reading(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Visible};
    op.set_implementation(run);
    return op;
}

OperatorParam bone_param() { return OperatorParam{"bone", true, kTheBoneThisCallNames, "", ParamType::Text}; }

OperatorParam morph_param() { return OperatorParam{"morph", true, kTheMorphThisCallNames, "", ParamType::Text}; }

OperatorParam frame_param() { return OperatorParam{"frame", true, kTheFrameThisCallReads, "", ParamType::Integer}; }

OperatorParam model_param() { return OperatorParam{"model", false, kTheModelThisCallReads, "", ParamType::Text}; }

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

    Operator morph = a_key_reading("motion_morph_key", a_morph_key_read);
    morph.summary =
        "read one morph key at (morph, frame): the weight it carries, and nothing else, because a morph key has no"
        " interpolation curve. Its data names the address, says whether a key stands there (found) and how many records"
        " the frame carries (records), and gives the weight only when exactly one record stands there - two records do"
        " not name one key, so no weight is picked. A morph this model does not carry is refused by name:"
        " motion_morph_key(morph, frame, model)";
    morph.params = {morph_param(), frame_param(), model_param()};
    morph.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        const MorphKeyframe key;
        write_morph_key_reading(data, std::string(), 0, &key, 1);
        write_morph_key_reading(data, std::string(), 0, nullptr, 0);
    };
    add_operator(morph);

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
}

}
}
