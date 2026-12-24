module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include <cstddef>
#include <limits>
#include <string>
#include <string_view>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstdint>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.persistent;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

void write_morph_key_record(OperatorData &data, const MorphKeyframe &key) { data.key("weight").number(key.weight); }

template <class Key>
void write_records(OperatorData data, void (*write)(OperatorData &, const Key &),
                   const PersistentKeyMap<Key> *keys = nullptr, FrameIndex frame = 0) {
    const auto record = [&](const Key &key) {
        data.begin_object();
        write(data, key);
        data.end_object();
    };
    data.begin_array();
    if (data.declaring())
        record(Key{});
    else if (keys)
        keys->records_at(frame, record);
    data.end_array();
}

void declare_bone_key_read(io::DataSink &sink) { write_records(OperatorData(sink), write_bone_key_record); }
void declare_morph_key_read(io::DataSink &sink) { write_records(OperatorData(sink), write_morph_key_record); }
void declare_camera_key_read(io::DataSink &sink) { write_records(OperatorData(sink), write_camera_key_record); }

void write_selected_key(OperatorData data, const session::SelectedKey &key) {
    data.begin_object();
    data.key("row").text(key.row.text());
    data.key("frame").integer(key.frame);
    data.end_object();
}

void write_key_selection_data(OperatorData data, const session::KeySelection &selection) {
    data.key("held").begin_array();
    if (data.declaring())
        write_selected_key(data, {});
    selection.keys.for_each([&](const auto &key) { write_selected_key(data, key); });
    data.end_array();
    write_selected_key(data.key("anchor"), selection.anchor);
    write_selected_key(data.key("main"), selection.present() ? selection.main() : session::SelectedKey{});
}

void declare_key_selection(io::DataSink &sink) { write_key_selection_data(OperatorData(sink), {}); }

//   The highest frame an address can name: a frame beyond this one is not cast down to a frame it is not.
constexpr long long kTheHighestFrame = std::numeric_limits<FrameIndex>::max();

std::string frame_refused(OperatorId op, const char *parameter, long long frame) {
    if (frame < 0)
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: ")
            .literal(parameter)
            .literal(" ")
            .integer(frame)
            .literal(" is negative: the timeline has no position below zero, so no key stands there; nothing was read")
            .take();
    if (frame > kTheHighestFrame)
        return TextBuilder()
            .literal(name_of(op))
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
                                                        const std::string &name, std::string *refusal, OperatorId op) {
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

std::string morph_refused(OperatorId op, const ModelAsset &asset, const std::string &morph) {
    TextBuilder why;
    why.literal(name_of(op))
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

bool name_of_this_call(OperatorId op, const Optional<std::string_view> &model, std::string_view asked,
                       const EditData &edit, const session::View &view, ModelCells *cells, std::string *name,
                       std::string *refusal) {
    std::string why;
    if (!model_of_this_call(model, edit, view, cells, &why)) {
        *refusal = TextBuilder()
                       .literal(name_of(op))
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

bool morph_of_this_call(OperatorId op, const Optional<std::string_view> &model, std::string_view asked,
                        const EditData &edit, const session::View &view, ModelCells *cells, std::string *morph,
                        std::string *refusal) {
    std::string why;
    if (!model_of_this_call(model, edit, view, cells, &why)) {
        *refusal = TextBuilder()
                       .literal(name_of(op))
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

Verdict a_key_read(const op::motion_key &params, OperatorData data, const EditData &edit, const session::View &view,
                   const session::EditStack &) {
    const OperatorId op = params.operator_id;
    Verdict answer;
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
    write_records(data, write_bone_key_record, keys, at);
    return answer;
}

Verdict a_morph_key_read(const op::motion_morph_key &params, OperatorData data, const EditData &edit,
                         const session::View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    Verdict answer;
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
    write_records(data, write_morph_key_record, track ? &track->keyframes : nullptr, at);
    return answer;
}

Verdict a_camera_key_read(const op::camera_key &params, OperatorData data, const EditData &edit, const session::View &,
                          const session::EditStack &) {
    const OperatorId op = params.operator_id;
    Verdict answer;
    const long long frame = *params.frame;
    if (const std::string outside = frame_refused(op, "frame", frame); !outside.empty()) {
        answer.refuse(outside);
        return answer;
    }
    const FrameIndex at = static_cast<FrameIndex>(frame);
    write_records(data, write_camera_key_record, &edit.camera_keys(), at);
    return answer;
}

Verdict key_selection_read(const op::_key_selection &, OperatorData data, const EditData &, const session::View &view,
                           const session::EditStack &) {
    write_key_selection_data(data, view.selection().keys);
    return Verdict{};
}

}

MMDM_BIND(motion_key, a_key_read, nullptr, declare_bone_key_read,
          "read the keys of a bone or controller at one frame: a list carrying every record the frame holds (none "
          "when no key stands there), each with its translation, rotation, four curves, and whether it still "
          "carries the VMD interpolation block the file gave it")

MMDM_BIND(motion_morph_key, a_morph_key_read, nullptr, declare_morph_key_read,
          "read the morph keys at one frame: a list carrying every record the frame holds, each with the weight it "
          "carries and nothing else, because a morph key has no interpolation curve. A morph this model does not "
          "carry is refused by name")

MMDM_BIND(camera_key, a_camera_key_read, nullptr, declare_camera_key_read,
          "read the scene camera's keys at one frame: a list carrying every record the frame holds, each with its "
          "look-at point, rotation, distance, field of view, projection and six curves")

MMDM_BIND(_key_selection, key_selection_read, nullptr, declare_key_selection,
          "the session's held key cells, anchor and main key, including held cells whose keys are gone")

}
}
