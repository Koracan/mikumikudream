#include "core/edit_values.h"
#include "core/key_types.h"
#include "eval/motion_edit.h"
#include "operators/answer.h"
#include "operators/edit_writes_internal.h"
#include "operators/operator.h"
#include "operators/param.h"
#include "operators/table_internal.h"

#include <cstddef>
#include <limits>
#include <string>
#include <utility>
#include <vector>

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
        return TextBuilder()
            .literal(op)
            .literal(": refusing: ")
            .literal(parameter)
            .literal(" ")
            .integer(frame)
            .literal(" is negative: the timeline has no position below zero, so no key stands there; nothing was read")
            .take();
    if (frame > kTheHighestFrame)
        return TextBuilder()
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
    TextBuilder why;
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

void declare_key_reading(io::DataSink &sink) {
    OperatorData data(sink);
    const BoneKeyframe key;
    write_key_reading(data, {}, 0, &key, 1);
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

void declare_camera_key_reading(io::DataSink &sink) {
    OperatorData data(sink);
    const CameraKeyframe key;
    write_camera_key_reading(data, 0, &key, 1);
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

void declare_morph_key_reading(io::DataSink &sink) {
    OperatorData data(sink);
    const MorphKeyframe key;
    write_morph_key_reading(data, {}, 0, &key, 1);
}

bool name_of_this_call(const std::string &op, const Params &params, const EditData &edit, const session::View &view,
                       ModelCells *cells, std::string *name, std::string *refusal) {
    std::string why;
    if (!model_of_this_call(params, edit, view, cells, &why)) {
        *refusal = TextBuilder()
                       .literal(op)
                       .literal(": refusing: ")
                       .literal(why)
                       .literal("; nothing was"
                                " read")
                       .take();
        return false;
    }
    *name = std::string(kName(params));
    return true;
}

bool morph_of_this_call(const std::string &op, const Params &params, const EditData &edit, const session::View &view,
                        ModelCells *cells, std::string *morph, std::string *refusal) {
    std::string why;
    if (!model_of_this_call(params, edit, view, cells, &why)) {
        *refusal = TextBuilder()
                       .literal(op)
                       .literal(": refusing: ")
                       .literal(why)
                       .literal("; nothing was"
                                " read")
                       .take();
        return false;
    }
    *morph = std::string(kMorph(params));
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
    const long long frame = kFrame(params);
    if (const std::string outside = frame_refused(op, "frame", frame); !outside.empty()) {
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
    const long long frame = kFrame(params);
    if (const std::string outside = frame_refused(op, "frame", frame); !outside.empty()) {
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
    const long long frame = kFrame(params);
    if (const std::string outside = frame_refused(op, "frame", frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const std::size_t records = edit.camera_keys().count_at(at);
    write_camera_key_reading(data, at, records == 1 ? edit.camera_keys().find(at) : nullptr, records);
    return answer;
}

namespace {

OperatorParam name_param() { return kName.required(kTheNameThisCallReads); }

OperatorParam morph_param() { return kMorph.required(kTheMorphThisCallNames); }

OperatorParam frame_param() { return kFrame.required(kTheFrameThisCallReads); }

OperatorParam model_param() { return kModel.optional(kTheModelThisCallReads); }

void write_selected_key(OperatorData data, const session::SelectedKey &key) {
    data.begin_object();
    data.key("row").text(key.row.text());
    data.key("frame").integer(key.frame);
    data.end_object();
}

void write_key_selection(OperatorData data, const session::KeySelection &selection) {
    const auto held = selection.keys.to_a_sequence();
    data.key("held").begin_array();
    for (const session::SelectedKey &key : data.each(held))
        write_selected_key(data, key);
    data.end_array();
    write_selected_key(data.key("anchor"), selection.anchor);
    write_selected_key(data.key("main"), selection.present() ? selection.main() : session::SelectedKey{});
}

void declare_key_selection(io::DataSink &sink) { write_key_selection(OperatorData(sink), session::KeySelection{}); }

Answer key_selection_read(const Params &, OperatorData data, const EditData &, const session::View &view,
                          const session::EditStack &) {
    write_key_selection(data, view.selection().keys);
    return Answer{};
}

}

std::vector<Operator> key_reads_operators() {
    std::vector<Operator> table;
    Operator one{"motion_key", a_key_read};
    one.summary =
        "read one key at (name, frame): a name that is a bone of the model reads that bone's key, and a name the model's"
        " chain plan names reads that controller's own key - the same record either way, so the same fields: its"
        " translation and rotation, each of its four curves, and whether it still carries the VMD interpolation block"
        " the file gave it. Its data names the address, says whether a key stands there (found) and how many records"
        " the frame carries (records), and gives the key's own fields only when exactly one record stands there - two"
        " records do not name one key, so none is picked. A name that is neither is refused with both readings named";
    one.params = {name_param(), frame_param(), model_param()};
    one.declares_data = declare_key_reading;
    table.push_back(std::move(one));

    Operator morph{"motion_morph_key", a_morph_key_read};
    morph.summary =
        "read one morph key at (morph, frame): the weight it carries, and nothing else, because a morph key has no"
        " interpolation curve. Its data names the address, says whether a key stands there (found) and how many records"
        " the frame carries (records), and gives the weight only when exactly one record stands there - two records do"
        " not name one key, so no weight is picked. A morph this model does not carry is refused by name";
    morph.params = {morph_param(), frame_param(), model_param()};
    morph.declares_data = declare_morph_key_reading;
    table.push_back(std::move(morph));

    Operator camera{"camera_key", a_camera_key_read};
    camera.summary =
        "read one key of the scene's own camera track at (frame): its look-at point, rotation, distance, field of view,"
        " projection and six curves. Its data says whether a key stands there (found) and how many records the frame"
        " carries (records), and gives the key's own fields only when exactly one record stands there; a frame with no"
        " key answers found false";
    camera.params = {frame_param()};
    camera.declares_data = declare_camera_key_reading;
    table.push_back(std::move(camera));

    Operator selection{"_key_selection", key_selection_read};
    selection.summary = "the session's held key cells, anchor and main key, including held cells whose keys are gone";
    selection.params = {};
    selection.declares_data = declare_key_selection;
    table.push_back(std::move(selection));
    return table;
}

}
}
