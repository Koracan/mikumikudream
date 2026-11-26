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

const char *const kTheNameThisCallReads =
    "the bone's name, or the name of a controller this model's chain plan names, matched the way MMD matches a bone's"
    " name";
const char *const kTheMorphThisCallNames = "the morph name, matched the way MMD matches it";
const char *const kTheFrameThisCallReads = "the frame whose key is read, as a whole number";
const char *const kTheModelThisCallReads =
    "which model the key belongs to, by the identity the readings report (#3); left out (or None) means the model this"
    " session is on";

std::string frame_refused(const std::string &op, const char *parameter, long long frame) {
    if (frame < 0)
        return io::TextBuilder()
            .literal(op)
            .literal(": refusing: ")
            .literal(parameter)
            .literal(" ")
            .integer(frame)
            .literal(" is negative: the timeline has no position below zero, so no key stands there; nothing was read")
            .take();
    if (frame > kTheHighestFrame)
        return io::TextBuilder()
            .literal(op)
            .literal(": refusing: ")
            .literal(parameter)
            .literal(" ")
            .integer(frame)
            .literal(" is beyond the highest frame a frame number holds (")
            .integer(kTheHighestFrame)
            .literal("); nothing was read")
            .take();
    return {};
}

//   The keys one name stands on: a bone's own track or a controller's own track, which carry the same keys, so a track
//   that is not there and a track that carries nothing read alike. A name that is neither is refused by the writer's
//   own sentence, because that is where both readings are named.
const PersistentKeyMap<BoneKeyframe> *keys_of_this_name(const ModelAsset &asset, const MotionValue &motion,
                                                        const std::string &name, std::string *refusal,
                                                        const std::string &op) {
    switch (place_of_a_name(asset, name).kind) {
    case ControllerKind::Bone: {
        const BoneTrackValue *track = bone_track_named(motion, name);
        return track == nullptr ? nullptr : &track->keyframes;
    }
    case ControllerKind::Controller: {
        const ControllerTrackValue *track = controller_track_named(motion, name);
        return track == nullptr ? nullptr : &track->keyframes;
    }
    case ControllerKind::Missing:
        break;
    }
    *refusal = name_refused(op, asset, name, "nothing was read");
    return nullptr;
}

std::string morph_refused(const std::string &op, const ModelAsset &asset, const std::string &morph) {
    io::TextBuilder why;
    why.literal(op)
        .literal(": refusing: morph '")
        .literal(morph)
        .literal("' is not in model '")
        .literal(asset.name)
        .literal("' (")
        .integer(static_cast<long long>(asset.morphs.size()))
        .literal(" morph(s): ");
    write_morph_name_list(why, &asset);
    return why
        .literal("); refusing instead of reading a key nothing could reach (VMD tracks are matched by name);"
                 " nothing was read")
        .take();
}

//   Two records do not name one key, so no value is picked for the caller.
void write_key_reading(OperatorData data, const std::string &name, FrameIndex frame, const BoneKeyframe *key,
                       std::size_t records) {
    if (key != nullptr) {
        write_key_facts(data, name, *key);
    } else {
        data.key("name").text(name);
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

bool name_of_this_call(const std::string &op, const Params &params, const EditData &edit, const session::View &view,
                       ModelCells *cells, std::string *name, std::string *refusal) {
    std::string why;
    if (!model_of_this_call(params, edit, view, cells, &why)) {
        *refusal = io::TextBuilder()
                       .literal(op)
                       .literal(": refusing: ")
                       .literal(why)
                       .literal("; nothing was"
                                " read")
                       .take();
        return false;
    }
    *name = std::string(param_text(params, "name"));
    return true;
}

bool morph_of_this_call(const std::string &op, const Params &params, const EditData &edit, const session::View &view,
                        ModelCells *cells, std::string *morph, std::string *refusal) {
    std::string why;
    if (!model_of_this_call(params, edit, view, cells, &why)) {
        *refusal = io::TextBuilder()
                       .literal(op)
                       .literal(": refusing: ")
                       .literal(why)
                       .literal("; nothing was"
                                " read")
                       .take();
        return false;
    }
    *morph = std::string(param_text(params, "morph"));
    if (model_carries_morph(*cells->asset, *morph))
        return true;
    *refusal = morph_refused(op, *cells->asset, *morph);
    return false;
}

}

Answer a_key_read(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                  const session::EditStack &) {
    const std::string op = "motion_key";
    Answer answer;
    ModelCells cells;
    std::string name;
    std::string refusal;
    if (!name_of_this_call(op, params, edit, view, &cells, &name, &refusal)) {
        answer.refuse(refusal);
        return answer;
    }
    const PersistentKeyMap<BoneKeyframe> *keys = keys_of_this_name(*cells.asset, *cells.motion, name, &refusal, op);
    if (keys == nullptr && !refusal.empty()) {
        answer.refuse(refusal);
        return answer;
    }
    const long long frame = param_integer(params, "frame");
    if (const std::string outside = frame_refused(op, "--frame", frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const std::size_t records = keys == nullptr ? 0 : keys->count_at(at);
    write_key_reading(data, name, at, records == 1 ? keys->find(at) : nullptr, records);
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
static_assert(writes_of_implementation<decltype(&a_key_read)>.empty());
static_assert(writes_of_implementation<decltype(&a_morph_key_read)>.empty());
static_assert(writes_of_implementation<decltype(&a_camera_key_read)>.empty());
static_assert(!touches_state_of_implementation<decltype(&a_key_read)>);
static_assert(!touches_state_of_implementation<decltype(&a_morph_key_read)>);
static_assert(!touches_state_of_implementation<decltype(&a_camera_key_read)>);

namespace {

template <class Implementation> Operator a_key_reading(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Visible};
    op.set_implementation(run);
    return op;
}

OperatorParam name_param() { return OperatorParam{"name", true, kTheNameThisCallReads, "", ParamType::Text}; }

OperatorParam morph_param() { return OperatorParam{"morph", true, kTheMorphThisCallNames, "", ParamType::Text}; }

OperatorParam frame_param() { return OperatorParam{"frame", true, kTheFrameThisCallReads, "", ParamType::Integer}; }

OperatorParam model_param() { return OperatorParam{"model", false, kTheModelThisCallReads, "", ParamType::Text}; }

}

void register_key_reads_family() {
    Operator one = a_key_reading("motion_key", a_key_read);
    one.summary =
        "read one key at (name, frame): a name that is a bone of the model reads that bone's key, and a name the model's"
        " chain plan names reads that controller's own key - the same record either way, so the same fields: its"
        " translation and rotation, each of its four curves, and whether it still carries the VMD interpolation block"
        " the file gave it. Its data names the address, says whether a key stands there (found) and how many records"
        " the frame carries (records), and gives the key's own fields only when exactly one record stands there - two"
        " records do not name one key, so none is picked. A name that is neither is refused with both readings named:"
        " motion_key(name, frame, model)";
    one.params = {name_param(), frame_param(), model_param()};
    one.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        const BoneKeyframe key;
        write_key_reading(data, std::string(), 0, &key, 1);
        write_key_reading(data, std::string(), 0, nullptr, 0);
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
