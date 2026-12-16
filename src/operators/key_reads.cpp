#include "core/edit_values.h"
#include "core/key_types.h"
#include "eval/motion_edit.h"
#include "operators/answer.h"
#include "operators/door_internal.h"
#include "operators/edit_writes_internal.h"

#include <cstddef>
#include <limits>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

void KeyReadReport::write(OperatorData data) const {
    if (key.has_value())
        write_key_facts(data, name, *key);
    else if (data.declaring())
        write_key_facts(data, name, BoneKeyframe{});
    else {
        data.key("name").text(name);
        data.key("frame").integer(static_cast<long long>(frame));
    }
    data.key("found").truth(records >= 1);
    data.key("records").integer(static_cast<long long>(records));
}

void MorphKeyReadReport::write(OperatorData data) const {
    data.key("morph").text(morph);
    data.key("frame").integer(static_cast<long long>(frame));
    if (key.has_value() || data.declaring())
        data.key("weight").number(key.has_value() ? static_cast<double>(key->weight) : 0.0);
    data.key("found").truth(records >= 1);
    data.key("records").integer(static_cast<long long>(records));
}

void CameraKeyReadReport::write(OperatorData data) const {
    if (key.has_value())
        write_camera_key_facts(data, *key);
    else if (data.declaring())
        write_camera_key_facts(data, CameraKeyframe{});
    else
        data.key("frame").integer(static_cast<long long>(frame));
    data.key("found").truth(records >= 1);
    data.key("records").integer(static_cast<long long>(records));
}

namespace {

//   The highest frame an address can name: a frame beyond this one is not cast down to a frame it is not.
constexpr long long kTheHighestFrame = std::numeric_limits<FrameIndex>::max();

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

bool name_of_this_call(const std::string &op, const Optional<std::string_view> &model, std::string_view asked,
                       const EditData &edit, const session::View &view, ModelCells *cells, std::string *name,
                       std::string *refusal) {
    std::string why;
    if (!model_of_this_call(model, edit, view, cells, &why)) {
        *refusal = TextBuilder()
                       .literal(op)
                       .literal(": refusing: ")
                       .literal(why)
                       .literal("; nothing was"
                                " read")
                       .take();
        return false;
    }
    *name = std::string(asked);
    return true;
}

bool morph_of_this_call(const std::string &op, const Optional<std::string_view> &model, std::string_view asked,
                        const EditData &edit, const session::View &view, ModelCells *cells, std::string *morph,
                        std::string *refusal) {
    std::string why;
    if (!model_of_this_call(model, edit, view, cells, &why)) {
        *refusal = TextBuilder()
                       .literal(op)
                       .literal(": refusing: ")
                       .literal(why)
                       .literal("; nothing was"
                                " read")
                       .take();
        return false;
    }
    *morph = std::string(asked);
    if (model_carries_morph(*cells->asset, *morph))
        return true;
    *refusal = morph_refused(op, *cells->asset, *morph);
    return false;
}

Answer a_key_read(const op::motion_key &params, ReportTo<KeyReadReport> output, const EditData &edit,
                  const session::View &view, const session::EditStack &) {
    const std::string op = "motion_key";
    Answer answer;
    ModelCells cells;
    std::string name;
    std::string refusal;
    if (!name_of_this_call(op, params.model, *params.name, edit, view, &cells, &name, &refusal)) {
        answer.refuse(refusal);
        return answer;
    }
    const PersistentKeyMap<BoneKeyframe> *keys = keys_of_this_name(*cells.asset, *cells.motion, name, &refusal, op);
    if (keys == nullptr && !refusal.empty()) {
        answer.refuse(refusal);
        return answer;
    }
    const long long frame = *params.frame;
    if (const std::string outside = frame_refused(op, "frame", frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const std::size_t records = keys == nullptr ? 0 : keys->count_at(at);
    KeyReadReport report;
    report.name = name;
    report.frame = at;
    report.records = records;
    if (records == 1)
        report.key = *keys->find(at);
    output(std::move(report));
    return answer;
}

Answer a_morph_key_read(const op::motion_morph_key &params, ReportTo<MorphKeyReadReport> output, const EditData &edit,
                        const session::View &view, const session::EditStack &) {
    const std::string op = "motion_morph_key";
    Answer answer;
    ModelCells cells;
    std::string morph;
    std::string refusal;
    if (!morph_of_this_call(op, params.model, *params.morph, edit, view, &cells, &morph, &refusal)) {
        answer.refuse(refusal);
        return answer;
    }
    const long long frame = *params.frame;
    if (const std::string outside = frame_refused(op, "frame", frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const MorphTrackValue *track = morph_track_named(*cells.motion, morph);
    const std::size_t records = track == nullptr ? 0 : track->keyframes.count_at(at);
    MorphKeyReadReport report;
    report.morph = morph;
    report.frame = at;
    report.records = records;
    if (records == 1)
        report.key = *track->keyframes.find(at);
    output(std::move(report));
    return answer;
}

Answer a_camera_key_read(const op::camera_key &params, ReportTo<CameraKeyReadReport> output, const EditData &edit,
                         const session::View &, const session::EditStack &) {
    const std::string op = "camera_key";
    Answer answer;
    const long long frame = *params.frame;
    if (const std::string outside = frame_refused(op, "frame", frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex at = static_cast<FrameIndex>(frame);
    const std::size_t records = edit.camera_keys().count_at(at);
    CameraKeyReadReport report;
    report.frame = at;
    report.records = records;
    if (records == 1)
        report.key = *edit.camera_keys().find(at);
    output(std::move(report));
    return answer;
}

void write_selected_key(OperatorData data, const session::SelectedKey &key) {
    data.begin_object();
    data.key("row").text(key.row.text());
    data.key("frame").integer(key.frame);
    data.end_object();
}

Answer key_selection_read(const op::_key_selection &, ReportTo<KeySelectionReport> output, const EditData &,
                          const session::View &view, const session::EditStack &) {
    const session::KeySelection &selection = view.selection().keys;
    KeySelectionReport report;
    report.held = selection.keys.to_a_sequence();
    report.anchor = selection.anchor;
    report.main = selection.present() ? selection.main() : session::SelectedKey{};
    output(std::move(report));
    return Answer{};
}

}

void KeySelectionReport::write(OperatorData data) const {
    data.key("held").begin_array();
    for (const session::SelectedKey &key : data.each(held))
        write_selected_key(data, key);
    data.end_array();
    write_selected_key(data.key("anchor"), anchor);
    write_selected_key(data.key("main"), main);
}

MMDM_BIND(
    motion_key, a_key_read, nullptr, declare_report<Report>,
    "read one key at (name, frame): a name that is a bone of the model reads that bone's key, and a name the model's"
    " chain plan names reads that controller's own key - the same record either way, so the same fields: its"
    " translation and rotation, each of its four curves, and whether it still carries the VMD interpolation block"
    " the file gave it. Its data names the address, says whether a key stands there (found) and how many records"
    " the frame carries (records), and gives the key's own fields only when exactly one record stands there - two"
    " records do not name one key, so none is picked. A name that is neither is refused with both readings named")

MMDM_BIND(
    motion_morph_key, a_morph_key_read, nullptr, declare_report<Report>,
    "read one morph key at (morph, frame): the weight it carries, and nothing else, because a morph key has no"
    " interpolation curve. Its data names the address, says whether a key stands there (found) and how many records"
    " the frame carries (records), and gives the weight only when exactly one record stands there - two records do"
    " not name one key, so no weight is picked. A morph this model does not carry is refused by name")

MMDM_BIND(
    camera_key, a_camera_key_read, nullptr, declare_report<Report>,
    "read one key of the scene's own camera track at (frame): its look-at point, rotation, distance, field of view,"
    " projection and six curves. Its data says whether a key stands there (found) and how many records the frame"
    " carries (records), and gives the key's own fields only when exactly one record stands there; a frame with no"
    " key answers found false")

MMDM_BIND(_key_selection, key_selection_read, nullptr, declare_report<Report>,
          "the session's held key cells, anchor and main key, including held cells whose keys are gone")

}
}
