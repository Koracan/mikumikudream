#include "operators/edit_writes.h"

#include "operators/edit_writes_internal.h"

#include "session/edit_data_write.h"
#include "core/edit_values.h"
#include "eval/ik_cli_text.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/vmd_draft.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "io/text_spelling.h"

#include <cmath>
#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

std::string joined(const std::vector<std::string> &lines) {
    std::string out;
    for (const std::string &line : lines)
        out += (out.empty() ? "" : " | ") + line;
    return out;
}

std::string bone_name_list(const DeformSkeleton &skeleton, std::size_t cap) {
    std::string text;
    const std::size_t shown = skeleton.bones.size() < cap ? skeleton.bones.size() : cap;
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            text += ", ";
        text += "'" + skeleton.bones[i].name + "'";
    }
    if (skeleton.bones.size() > shown)
        text += ", ... (" + std::to_string(skeleton.bones.size() - shown) + " more)";
    return text.empty() ? std::string("(none)") : text;
}

std::string morph_name_list(const ModelAsset *asset, std::size_t cap) {
    if (asset == nullptr)
        return "(none)";
    std::string text;
    const std::size_t shown = asset->morphs.size() < cap ? asset->morphs.size() : cap;
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            text += ", ";
        text += "'" + asset->morphs[i].name + "'";
    }
    if (asset->morphs.size() > shown)
        text += ", ... (" + std::to_string(asset->morphs.size() - shown) + " more)";
    return text.empty() ? std::string("(none)") : text;
}

std::string controller_name_list(const MotionValue &motion, std::size_t cap) {
    const PersistentVector<ControllerTrackValue> &tracks = motion.controller_tracks();
    if (tracks.empty())
        return "(none)";
    std::string text;
    const std::size_t shown = tracks.size() < cap ? tracks.size() : cap;
    for (std::size_t i = 0; i < shown; i++) {
        if (i != 0)
            text += ", ";
        text += "'" + tracks.at(i).name + "'";
    }
    if (tracks.size() > shown)
        text += ", ... (" + std::to_string(tracks.size() - shown) + " more)";
    return text;
}

std::string key_frames_text(const PersistentKeyMap<BoneKeyframe> &keys, std::size_t cap) {
    std::string text;
    std::size_t shown = 0;
    keys.for_each([&text, &shown, cap](const BoneKeyframe &key) {
        if (shown >= cap)
            return;
        if (shown != 0)
            text += ", ";
        text += std::to_string(static_cast<long long>(key.frame));
        shown++;
    });
    if (keys.size() > cap)
        text += ", ...";
    return text.empty() ? std::string("this track carries no key at all") : text;
}

std::string curve_text(const InterpolationCurve &curve) {
    char buffer[64];
    std::snprintf(buffer, sizeof(buffer), "%u,%u,%u,%u", static_cast<unsigned>(curve.x1),
                  static_cast<unsigned>(curve.y1), static_cast<unsigned>(curve.x2), static_cast<unsigned>(curve.y2));
    return buffer;
}

std::string frame_refused(const std::string &op, FrameIndex frame) {
    if (frame < 0)
        return op + ": refusing: frame " + std::to_string(frame) +
               " is negative: the timeline has no position below zero -- nothing was written";
    if (frame > kTheAbsurdFrameBound)
        return op + ": refusing: frame " + std::to_string(frame) + " is beyond the ABSURD frame bound (" +
               std::to_string(kTheAbsurdFrameBound) +
               "), which no real motion reaches: the model is broken, this number is nonsense -- the motion's end is a"
               " consequence of its keys, not the thing that refused this frame; nothing was written";
    return {};
}

AnswerWith<EditData> an_answer(EditData landing) {
    //   A key can move where the keys end, and the end is a cell of the value, not a consequence a save re-derives: every
    //   write of this family lands through the one settle, so the value a save writes is the value this call answered.
    return AnswerWith<EditData>(value_with_its_ends_settled(std::move(landing)));
}

AnswerWith<EditData> an_answer(WrittenEdit written) { return an_answer(std::move(written.value)); }

//   A call that ran and left the value where it stood: the identity it hands back is the one it was given, so the scope
//   that runs it pushes no step. That nothing moved is the operator's own no_op fact, written before this.
AnswerWith<EditData> an_answer_that_moved_nothing(const EditData &edit) { return AnswerWith<EditData>(edit); }

void write_the_key_data(io::DataSink &sink, const std::string &bone, FrameIndex frame, const BoneKeyOutcome &outcome) {
    const OperatorData data(sink);
    data.key("bone").text(bone);
    data.key("frame").integer(static_cast<long long>(frame));
    if (!outcome.changed) {
        data.key("no_op").truth(true);
        return;
    }
    data.key("written").truth(true);
    data.key("action").text(outcome.removed ? "removed" : (outcome.inserted ? "inserted" : "replaced"));
    if (outcome.wrote_translation) {
        data.key("translation").begin_array();
        data.number(outcome.translation.x);
        data.number(outcome.translation.y);
        data.number(outcome.translation.z);
        data.end_array();
    }
    if (outcome.wrote_rotation) {
        data.key("rotation").begin_array();
        data.number(outcome.rotation.x);
        data.number(outcome.rotation.y);
        data.number(outcome.rotation.z);
        data.number(outcome.rotation.w);
        data.end_array();
        data.key("rotation_norm").number(outcome.rotation_norm);
    }
    if (outcome.ik_link_translation_only) {
        data.key("ik_link_translation_only").truth(true);
        data.key("ik_driver").text(outcome.ik_driver);
    }
}

AnswerWith<EditData> a_refusal(const EditData &edit, const std::string &why) {
    AnswerWith<EditData> answer(edit);
    answer.refuse(why);
    return answer;
}

bool model_of_this_call(const Params &params, const EditData &edit, const session::View &view, ModelCells *cells,
                        std::string *refusal) {
    std::size_t index = 0;
    std::string why;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &index, &why)) {
        *refusal = why;
        return false;
    }
    cells->index = index;
    cells->model = edit.model_at(index);
    cells->motion = edit.motion_of(index);
    cells->asset = asset_of(edit, index);
    if (cells->model == nullptr || cells->motion == nullptr || cells->asset == nullptr) {
        *refusal = "model " + std::to_string(index) +
                   " names no skeleton and no action this scene can reach: this"
                   " scene holds " +
                   std::to_string(edit.models()) + " model(s)";
        return false;
    }
    return true;
}

std::string model_refused(const std::string &op, const std::string &why) {
    return op + ": refusing: " + why + "; nothing was written";
}

//   The record a key carries: two halves, the frame it lands on, the curves an inserted key takes from its neighbours
//   and the file record it no longer has (an edited key is not the file's own record any more).
BoneKeyframe key_from_the_neighbours(const BoneTrackValue *track, FrameIndex frame) {
    BoneKeyframe key;
    key.frame = frame;
    key.file_record = -1;
    if (track == nullptr) {
        set_curves(key, kDefaultInsertedKeyCurves);
        return key;
    }
    const KeyNeighbourhoodOf<BoneKeyframe> near = track->keyframes.neighbourhood_of(frame);
    if (near.after != nullptr)
        set_curves(key, curves_of_key(*near.after));
    else if (near.at_or_before != nullptr)
        set_curves(key, curves_of_key(*near.at_or_before));
    else
        set_curves(key, kDefaultInsertedKeyCurves);
    return key;
}

Vec4 vec4(const Quat &rotation) { return Vec4{rotation.x, rotation.y, rotation.z, rotation.w}; }

BoneKeyOutcome bone_key_written(const EditData &edit, const ModelCells &cells, const std::string &op,
                                BoneKeyEditKind kind, const std::string &bone, FrameIndex frame, bool has_translation,
                                const Vec3 &translation, bool has_rotation, const Vec4 &rotation) {
    BoneKeyOutcome out;
    const DeformSkeleton &skeleton = cells.asset->skeleton;
    const BoneIndex bone_index = skeleton.find(bone);
    if (bone_index < 0) {
        out.refusal = op + ": refusing: bone '" + bone + "' is not in model '" + cells.asset->name + "' (" +
                      std::to_string(skeleton.bones.size()) + " bones: " + bone_name_list(skeleton) +
                      "); refusing instead of writing a key nothing can reach (VMD tracks are matched by name);"
                      " nothing was written";
        return out;
    }
    if (const std::string outside = frame_refused(op, frame); !outside.empty()) {
        out.refusal = outside;
        return out;
    }
    //   One walk of the motion's tracks answers both which track this bone is keyed on and where it stands, and the
    //   write below is handed that position: the same lookup is not done four times for one key.
    const PersistentVector<BoneTrackValue> &bone_tracks = cells.motion->bone_tracks();
    const std::size_t track_position = bone_track_position(*cells.motion, bone);
    const BoneTrackValue *track = track_position < bone_tracks.size() ? &bone_tracks.at(track_position) : nullptr;
    const std::size_t at = track != nullptr ? track->keyframes.count_at(frame) : 0;
    if (at >= 2) {
        std::string records;
        track->keyframes.records_at(frame, [&records](const BoneKeyframe &key) {
            if (!records.empty())
                records += ", ";
            records += key.file_record >= 0 ? ("record " + std::to_string(key.file_record)) : "record (inserted)";
        });
        out.refusal = op + ": refusing: bone '" + bone + "' has " + std::to_string(at) + " records at frame " +
                      std::to_string(frame) + " (" + records +
                      "). The key at this frame is AMBIGUOUS: the evaluator takes the frame's first record in canonical"
                      " order, so this operator refuses instead of picking for you -- nothing was written";
        return out;
    }

    //   A replace that would land the values the key already carries is answered before the IK links are judged: there
    //   is no write for that judgement to refuse, so the links are never sampled for it.
    BoneKeyframe key;
    if (kind == BoneKeyEditKind::Set && at != 0) {
        key = *track->keyframes.find(frame);
        const BoneKeyframe before = key;
        if (has_translation)
            key.translation = translation;
        if (has_rotation)
            key.rotation = rotation;
        out.had_key = true;
        out.replaced = true;
        const bool moved =
            (has_translation &&
             (before.translation.x != key.translation.x || before.translation.y != key.translation.y ||
              before.translation.z != key.translation.z)) ||
            (has_rotation && (before.rotation.x != key.rotation.x || before.rotation.y != key.rotation.y ||
                              before.rotation.z != key.rotation.z || before.rotation.w != key.rotation.w));
        if (!moved) {
            out.ok = true;
            out.changed = false;
            return out;
        }
    }

    //   The model's own IK decides this frame's local rotation on the links it drives: a key written there could not
    //   carry the pose a reader sees, so the write is refused and the IK bone's own handle is named instead.
    const BoneIndex driver = ik_bone_driving_at(*cells.asset, *cells.motion, frame, bone_index);
    if (driver >= 0) {
        const Bone &ik_bone = skeleton.bones[static_cast<std::size_t>(driver)];
        if (kind == BoneKeyEditKind::Set && !has_rotation) {
            out.ik_link_translation_only = true;
            out.ik_driver = ik_bone.name;
        } else {
            out.refusal = op + ": refusing to " + (kind == BoneKeyEditKind::Delete ? "delete" : "write") +
                          " a key on '" + bone + "' at frame " + std::to_string(frame) +
                          ": its local rotation at this frame is produced by the model's own IK '" + ik_bone.name +
                          "' (target '" + skeleton.bones[static_cast<std::size_t>(ik_bone.ik.target)].name +
                          "'), which this"
                          " motion has switched on at this frame. Key the IK bone's own translate handle instead, or"
                          " fold this segment into pure FK (build_ik_graph + ik_takeover + collapse_controllers);"
                          " nothing was written";
            return out;
        }
    }

    if (kind == BoneKeyEditKind::Delete) {
        if (at == 0) {
            FrameIndex previous = -1;
            FrameIndex next = -1;
            std::size_t count = 0;
            if (track != nullptr) {
                count = track->keyframes.size();
                const KeyNeighbourhoodOf<BoneKeyframe> near = track->keyframes.neighbourhood_of(frame);
                if (near.at_or_before != nullptr)
                    previous = near.at_or_before->frame;
                if (near.after != nullptr)
                    next = near.after->frame;
            }
            const std::string nearest =
                count == 0 ? std::string("the track has no keys at all")
                           : ("the nearest frames are " +
                              (previous >= 0 ? std::to_string(previous) : std::string("(none below)")) + " and " +
                              (next >= 0 ? std::to_string(next) : std::string("(none above)")));
            out.refusal = op + ": refusing: bone '" + bone + "' has no key at frame " + std::to_string(frame) + " (" +
                          std::to_string(count) + " key(s) in this track; " + nearest +
                          "), so there is nothing to delete -- refusing instead of exiting 0 on a deletion that never"
                          " happened";
            return out;
        }
        BoneKeyWrite write;
        write.model = cells.index;
        write.bone = bone;
        write.frame = frame;
        write.has_key = false;
        write.track = track_position;
        WrittenEdit written = a_bone_key_written(edit, write);
        if (!written.landed()) {
            out.refusal = op + ": refusing: " + written.problem + "; nothing was written";
            return out;
        }
        out.value = std::move(written.value);
        out.ok = true;
        out.changed = true;
        out.removed = true;
        out.had_key = true;
        return out;
    }

    if (has_rotation && rotation_is_degenerate(rotation)) {
        char buffer[512];
        std::snprintf(
            buffer, sizeof(buffer),
            "%s: --rotation is degenerate (norm %.9g < %.3g): a zero quaternion is not an orientation, and"
            " this operator never silently normalizes or substitutes one -- nothing was written",
            op.c_str(),
            std::sqrt(static_cast<double>(rotation.x) * rotation.x + static_cast<double>(rotation.y) * rotation.y +
                      static_cast<double>(rotation.z) * rotation.z + static_cast<double>(rotation.w) * rotation.w),
            kRotationDegenerateNorm);
        out.refusal = buffer;
        return out;
    }
    if (has_rotation) {
        out.rotation_norm =
            std::sqrt(static_cast<double>(rotation.x) * rotation.x + static_cast<double>(rotation.y) * rotation.y +
                      static_cast<double>(rotation.z) * rotation.z + static_cast<double>(rotation.w) * rotation.w);
    }

    if (at != 0) {
        BoneKeyWrite write;
        write.model = cells.index;
        write.bone = bone;
        write.frame = frame;
        write.has_key = true;
        write.track = track_position;
        write.key = key;
        WrittenEdit written = a_bone_key_written(edit, write);
        if (!written.landed()) {
            out.refusal = op + ": refusing: " + written.problem + "; nothing was written";
            return out;
        }
        out.value = std::move(written.value);
        out.ok = true;
        out.changed = true;
        out.translation = key.translation;
        out.rotation = key.rotation;
        out.wrote_translation = has_translation;
        out.wrote_rotation = has_rotation;
        return out;
    }

    key = key_from_the_neighbours(track, frame);
    //   A half the call left out keeps the motion's own value at that frame, which is the pose the insert is pinning.
    const SampledBoneMotion sample = MotionSampler(*cells.asset, *cells.motion).bone_at(frame, bone_index);
    key.translation = has_translation ? translation : sample.translate;
    key.rotation = has_rotation ? rotation : vec4(sample.rotate);
    BoneKeyWrite write;
    write.model = cells.index;
    write.bone = bone;
    write.frame = frame;
    write.has_key = true;
    write.track = track_position;
    write.key = key;
    WrittenEdit written = a_bone_key_written(edit, write);
    if (!written.landed()) {
        out.refusal = op + ": refusing: " + written.problem + "; nothing was written";
        return out;
    }
    out.value = std::move(written.value);
    out.ok = true;
    out.changed = true;
    out.inserted = true;
    out.translation = key.translation;
    out.rotation = key.rotation;
    out.wrote_translation = has_translation;
    out.wrote_rotation = has_rotation;
    return out;
}

//   The answer of one bone key: a refusal in its own words, a call that moved nothing, or the value it landed.
//   A morph track that loses its last key leaves the motion: the action goes back to what it was before that key was
//   written, and an empty track is not a thing the file had.
EditData morph_track_dropped_if_empty(const EditData &edit, std::size_t model, const std::string &morph) {
    const ModelValue *held = edit.model_at(model);
    const MotionValue *after = edit.motion_of(model);
    if (held == nullptr || after == nullptr)
        return edit;
    const MorphTrackValue *track = morph_track_named(*after, morph);
    if (track == nullptr || !track->keyframes.empty())
        return edit;
    MotionWrite write;
    write.model = model;
    write.motion = motion_without_the_morph_track_named(*after, morph);
    write.motion_source = held->record().motion_source();
    WrittenEdit written = a_motion_written(edit, write);
    if (!written.landed())
        return edit;
    return std::move(written.value);
}

//   The camera track's own two readings: how many records stand at a frame, and where the nearest ones are.
std::size_t camera_keys_at(const EditData &edit, FrameIndex frame) { return edit.camera_keys().count_at(frame); }

bool same_camera_key(const CameraKeyframe &left, const CameraKeyframe &right) {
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

//   The three numbers a camera key is given, parsed off the two triples and the two singles; the refusal names the
//   parameter it could not read.
std::string camera_numbers_read(const Params &params, CameraNumbers *numbers) {
    const std::string op = "motion_set_camera_key";
    std::string why;
    if (!ik_parse_triple(param_text(params, "look_at"), numbers->look_at, why))
        return op + ": refusing: --look_at needs x,y,z (" + why + "); nothing was written";
    if (!ik_parse_triple(param_text(params, "angle"), numbers->angle, why))
        return op + ": refusing: --angle needs x,y,z in radians (" + why + "); nothing was written";
    (void)param_number(params, op, "distance", &numbers->distance);
    (void)param_number(params, op, "fov", &numbers->fov);
    const std::string perspective = param_text(params, "perspective");
    if (!perspective.empty() && perspective != "on" && perspective != "off")
        return op + ": refusing: --perspective must be on or off (got '" + perspective + "'); nothing was written";
    return {};
}

namespace {

std::string flag_scope_refusal(const std::string &op, const Params &params, const char *what) {
    for (const char *key : {"model", "motion", "output"}) {
        if (!param_text(params, key).empty())
            return op + ": --" + key +
                   " is not accepted by the interactive entry: the scene comes from the session and the product is"
                   " the host's to save, so the file you named would be silently ignored -- refusing instead";
    }
    return {};
}

std::string motion_set_key_rules(const Params &params) {
    if (!param_text(params, "translation").empty() || !param_text(params, "rotation").empty())
        return {};
    return "motion_set_key: refusing to run because --translation and --rotation were both omitted (or given with an"
           " empty value): the operator would rewrite the key at (--bone, --frame) with no new value at all, and the"
           " green exit code would then be read as an edit that never happened. Pass --translation x,y,z and/or"
           " --rotation x,y,z,w. The CLI exits 2: rc is the judgement, not 'the run finished'.";
}

std::string motion_set_morph_key_rules(const Params &params) {
    return flag_scope_refusal("motion_set_morph_key", params, "morph");
}

std::string motion_restore_record_rules(const Params &params) {
    return flag_scope_refusal("motion_restore_record", params, "bone");
}

std::string motion_restore_morph_record_rules(const Params &params) {
    return flag_scope_refusal("motion_restore_morph_record", params, "morph");
}

std::string motion_set_camera_key_rules(const Params &params) {
    for (const char *key : {"model", "motion", "output"}) {
        if (!param_text(params, key).empty())
            return std::string("motion_set_camera_key: --") + key +
                   " is not accepted by the interactive entry: the camera track belongs to the scene the session"
                   " holds, so the file you named would be silently ignored -- refusing instead";
    }
    return {};
}

OperatorParam a_param(const char *name, bool required, const char *help, ParamType type) {
    return OperatorParam{name, required, help, "", type};
}

template <class Implementation> Operator a_write(const char *name, Implementation run) {
    Operator op{name, OperatorVisibility::Visible};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_edit_writes_family() {
    Operator set_key = a_write("motion_set_key", bone_key_set);
    set_key.summary = "insert or replace one bone key at (--bone, --frame), leaving every other key untouched: a"
                      " component the call leaves out keeps the motion's own sampled value, and a key an existing"
                      " frame already carries is replaced whole. Its data says what happened: no_op means the key"
                      " already carried exactly these values, so nothing was written and no step was pushed; written"
                      " means the key was written, and action says whether it was inserted or replaced, or removed"
                      " when the call was a deletion; rotation_norm is the length of the quaternion the call wrote,"
                      " and a value away from 1 means it"
                      " was written verbatim and a consumer that expects a unit quaternion may show another"
                      " orientation; ik_link_translation_only means this bone's rotation is produced by the model's"
                      " own IK at this frame (ik_driver names that bone), so a rotation alone could not be carried and"
                      " the translation was";
    set_key.params = {
        a_param("bone", true, "the bone name, matched the way MMD matches it", ParamType::Text),
        a_param("frame", true,
                "the frame to key: any non-negative frame below the absurd bound. A frame past the motion's last key"
                " extends the motion there",
                ParamType::Integer),
        a_param("translation", false, "x,y,z in MMD units, written exactly as given", ParamType::Numbers),
        a_param("rotation", false, "x,y,z,w quaternion in VMD order, written exactly as given", ParamType::Numbers)};
    set_key.rules_of_the_call = motion_set_key_rules;
    set_key.declares_the_data = [](io::DataSink &sink) {
        BoneKeyOutcome moved;
        moved.changed = true;
        moved.inserted = true;
        moved.wrote_translation = true;
        moved.wrote_rotation = true;
        write_the_key_data(sink, std::string(), 0, moved);
        write_the_key_data(sink, std::string(), 0, BoneKeyOutcome{});
    };
    add_operator(set_key);

    Operator delete_key_row = a_write("motion_delete_key", bone_key_deleted);
    delete_key_row.summary = "delete one bone key at (--bone, --frame), leaving every other key untouched: deleting the"
                             " last key of a track takes the track with it";
    delete_key_row.params = {a_param("bone", true, "the bone name, matched the way MMD matches it", ParamType::Text),
                             a_param("frame", true, "the frame whose key is deleted", ParamType::Integer)};
    delete_key_row.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_deleted_bone_key_data(data, std::string(), 0, 0);
    };
    add_operator(delete_key_row);

    Operator pose = a_write("keypose", pose_pinned);
    pose.summary = "write this frame's keys for every row the selection holds: keypose(bone, frame). A row the gesture"
                   " candidate holds is written as the numbers that candidate shows, and a row it does not hold as the"
                   " motion's (or the camera track's) own value at that frame; a bone, a morph and the scene camera are"
                   " the three subjects, and the candidate the keys now carry is dropped. One Return is one step;"
                   " no_op means every row already carried exactly the numbers that Return would write, so nothing was"
                   " written";
    pose.params = {
        a_param("bone", true,
                "the bone name to write the key on, or None for every row the selection stands on (its bones, its"
                " morphs, or the scene camera)",
                ParamType::Text),
        a_param("frame", true,
                "the frame to write the key at as a whole number; a negative frame means the frame the cursor stands"
                " on",
                ParamType::Integer)};
    pose.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_pinned_rows_data(data,
                                   std::vector<RowWritten>{RowWritten{"bone", std::string(), 0, true},
                                                           RowWritten{"morph", std::string(), 0, false},
                                                           RowWritten{"camera", std::string(), 0, false}},
                                   true);
        write_the_pinned_rows_data(data, std::vector<RowWritten>{}, false);
    };
    add_operator(pose);

    Operator selected = a_write("delete_key", selected_key_deleted);
    selected.summary = "delete every key this session has selected, and nothing else: each row goes through its own"
                       " writer - a bone key through motion_delete_key, a morph key through"
                       " motion_restore_morph_record and a camera key of the scene's track through"
                       " motion_delete_camera_key - and one call is one step. The view is not written: the selected"
                       " keys and the rest of the selection stay where they are: delete_key";
    selected.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_deleted_rows_data(data, std::vector<RowWritten>{RowWritten{"bone", std::string(), 0, false},
                                                                  RowWritten{"morph", std::string(), 0, false},
                                                                  RowWritten{"camera", std::string(), 0, false}});
    };
    add_operator(selected);

    Operator curve = a_write("set_key_curve", key_curve_rewritten);
    curve.summary = "rewrite ONE interpolation curve of ONE bone key that already exists: the four numbers of that"
                    " channel, one channel at a time. The key drops the VMD interpolation block it was read with, and"
                    " writing exactly the four numbers it already carries is refused whole";
    curve.params = {a_param("bone", true, "the bone whose key is rewritten", ParamType::Text),
                    a_param("frame", true, "the frame of the key whose curve is rewritten", ParamType::Integer),
                    OperatorParam{"channel", true, "which of the key's four curves is written", kBoneCurveChannelNames,
                                  ParamType::Text},
                    a_param("curve", true, "the four whole numbers x1,y1,x2,y2 of that channel's curve, each in 0..255",
                            ParamType::Numbers),
                    a_param("model", false,
                            "which model this call writes into, by the identity the readings report (#3)",
                            ParamType::Text)};
    curve.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_curve_data(data, std::string(), 0, std::string(), InterpolationCurve{}, true);
        write_the_curve_data(data, std::string(), 0, std::string(), InterpolationCurve{}, false);
    };
    add_operator(curve);

    Operator morph = a_write("motion_set_morph_key", morph_key_set);
    morph.summary = "insert or replace one morph key at (--morph, --frame), leaving every other key untouched: a name"
                    " this model does not carry is refused by name, because a write never creates a morph. Its data"
                    " says what happened: no_op means the key already carried exactly this weight, so nothing was"
                    " written and no step was recorded; written means the key was written, and action says whether it"
                    " was inserted or replaced";
    morph.params = {
        a_param("morph", true, "the morph name, matched the way MMD matches it", ParamType::Text),
        a_param("frame", true, "the frame to key", ParamType::Integer),
        a_param("weight", true, "the weight, written exactly as given", ParamType::Number),
        a_param("model", false, "which model this call writes into", ParamType::Text),
        a_param("motion", false, "not accepted by the window: the motion comes from the session", ParamType::Text),
        a_param("output", false, "not accepted by the window: it leaves saving to the host", ParamType::Text)};
    morph.rules_of_the_call = motion_set_morph_key_rules;
    morph.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_morph_key_data(data, std::string(), 0, 0.0, true, true);
        write_the_morph_key_data(data, std::string(), 0, 0.0, true, false);
        write_the_morph_key_data(data, std::string(), 0, 0.0, false, false);
    };
    add_operator(morph);

    Operator recorded = a_write("motion_restore_record", record_put_back);
    recorded.summary = "put one recorded bone key back exactly as it was recorded: the record is the one the value one"
                       " step back on the history holds, so a key a step took away comes back with its VMD block;"
                       " written says the record came back whole, and action carries removed on the call that takes"
                       " the key away";
    recorded.params = {
        a_param("bone", true, "the bone name of the recorded key", ParamType::Text),
        a_param("frame", true, "the frame of the recorded key", ParamType::Integer),
        a_param("model", false, "which model this call writes into", ParamType::Text),
        a_param("motion", false, "not accepted by the window: the motion comes from the session", ParamType::Text),
        a_param("output", false, "not accepted by the window: it leaves saving to the host", ParamType::Text)};
    recorded.rules_of_the_call = motion_restore_record_rules;
    recorded.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        RecordedKey kept;
        kept.present = true;
        write_the_restored_bone_data(data, std::string(), 0, kept);
        write_the_restored_bone_data(data, std::string(), 0, RecordedKey{});
    };
    add_operator(recorded);

    Operator morph_record = a_write("motion_restore_morph_record", morph_record_put_back);
    morph_record.summary = "put one recorded morph key back exactly as it was recorded: the record is the one the value"
                           " one step back holds, and the key is removed when that value had none; written says the"
                           " record came back, and action carries removed on the call that takes the key away";
    morph_record.params = {
        a_param("morph", true, "the morph name of the recorded key", ParamType::Text),
        a_param("frame", true, "the frame of the recorded key", ParamType::Integer),
        a_param("model", false, "which model this call writes into", ParamType::Text),
        a_param("motion", false, "not accepted by the window: the motion comes from the session", ParamType::Text),
        a_param("output", false, "not accepted by the window: it leaves saving to the host", ParamType::Text)};
    morph_record.rules_of_the_call = motion_restore_morph_record_rules;
    morph_record.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        RecordedKey kept;
        kept.present = true;
        write_the_restored_morph_data(data, std::string(), 0, kept);
        write_the_restored_morph_data(data, std::string(), 0, RecordedKey{});
    };
    add_operator(morph_record);

    Operator camera = a_write("motion_set_camera_key", camera_key_written);
    camera.summary = "insert or replace one camera key of the scene's track: the whole key (look-at, angle, distance,"
                     " field of view, perspective), linear curves, a whole degree of field of view. Its data says what"
                     " happened: no_op means the track already carried exactly this key at that frame, so nothing was"
                     " written and no step was recorded; written means the key was written, and action says whether it"
                     " was inserted or replaced";
    camera.params = {
        a_param("frame", true, "the frame to key", ParamType::Integer),
        a_param("look_at", true, "the point the camera looks at, three comma separated numbers", ParamType::Numbers),
        a_param("angle", true, "the camera's own rotation in radians, three comma separated numbers",
                ParamType::Numbers),
        a_param("distance", true, "the MMD camera's distance (NEGATIVE means the eye stands in front of the point)",
                ParamType::Number),
        a_param("fov", true, "the field of view in degrees, rounded to the whole degrees a VMD key holds",
                ParamType::Number),
        OperatorParam{"perspective", false, "on for the perspective camera and off for the orthographic one", "on,off",
                      ParamType::Switch},
        a_param("model", false, "not accepted by the window: the camera track belongs to the scene", ParamType::Text),
        a_param("motion", false, "not accepted by the window: the camera track belongs to the scene", ParamType::Text),
        a_param("output", false, "not accepted by the window: it leaves saving to the host", ParamType::Text)};
    camera.rules_of_the_call = motion_set_camera_key_rules;
    camera.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        const CameraKeyframe key{};
        write_the_camera_key_data(data, key, true, true);
        write_the_camera_key_data(data, key, true, false);
        write_the_camera_key_data(data, key, false, false);
    };
    add_operator(camera);

    Operator camera_delete = a_write("motion_delete_camera_key", camera_key_deleted);
    camera_delete.summary = "delete one camera key of this scene's track at (--frame), leaving every other camera key"
                            " untouched: a frame with two records is ambiguous and refused";
    camera_delete.params = {a_param("frame", true, "the frame whose camera key is deleted", ParamType::Integer)};
    camera_delete.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_deleted_camera_key_data(data, 0, 0);
    };
    add_operator(camera_delete);

    Operator controller = a_write("set_controller_value", controller_value_written);
    controller.summary = "write one frame of a controller's value: when the name is a bone of this model the value is"
                         " that bone's key (one bone, one source - a same-named controller track is dropped),"
                         " otherwise it is the controller's own key in its own track; no_op means the frame already"
                         " carried exactly this value and no same-named controller track had to go, written means one"
                         " of the two changed";
    controller.params = {
        a_param("name", true, "the controller (or the bone) whose value is written", ParamType::Text),
        a_param("frame", true, "the frame to write, as a whole number", ParamType::Integer),
        a_param("position", false, "x,y,z: the value relative to the captured rest position", ParamType::Numbers),
        a_param("rotation", false, "x,y,z,w quaternion in VMD order", ParamType::Numbers),
        a_param("model", false, "which model this call writes into", ParamType::Text)};
    controller.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        const Vec3 position{};
        const Vec4 rotation{};
        write_the_controller_value_data(data, std::string(), 0, &position, &rotation, true, true);
        write_the_controller_value_data(data, std::string(), 0, nullptr, nullptr, false, false);
    };
    add_operator(controller);

    Operator profile = a_write("set_profile", profile_put);
    profile.summary = "put this session on the profile this call names: the name lands in the document's own cell,"
                      " together with the substep count the profile resolves to and whether the stepper runs; a name"
                      " that cannot be resolved is refused by name; no_op when the document already stood on that"
                      " profile with that substep count, written when it moved";
    profile.params = {a_param("profile", false,
                              "the profile this run names: a profile name, a .json path, or 'none' (plain FK/IK); an"
                              " empty name is the default profile",
                              ParamType::Text)};
    profile.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_profile_data(data, std::string(), true, 0, true);
        write_the_profile_data(data, std::string(), false, 0, false);
    };
    add_operator(profile);

    Operator physics = a_write("switch_physics", physics_switched);
    physics.summary =
        "switch the document's physics cell in place: on runs the named profile, off runs none. Asking for"
        " the state it already has changes nothing and is not an error, and the profile's name is always"
        " the real name; no_op when the document's physics cell already stood where the call puts it, written when it"
        " turned";
    physics.params = {
        a_param("on", true, "on = the named physics profile, off = no physics (pure FK/IK)", ParamType::Switch)};
    physics.declares_the_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_the_physics_data(data, true, std::string(), 0, true);
        write_the_physics_data(data, false, std::string(), 0, false);
    };
    add_operator(physics);
}

}
}
