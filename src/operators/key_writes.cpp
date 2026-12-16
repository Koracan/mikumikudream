#include "operators/edit_writes_internal.h"
#include "operators/door_internal.h"

#include "core/gesture_override.h"
#include "core/log_line.h"
#include "eval/key_space.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/vmd_draft.h"
#include "core/text_builder.h"
#include "operators/derived_store.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/row_model.h"
#include "operators/values.h"
#include "session/row_model.h"
#include "session/view_write.h"
#include "operators/param.h"

#include <cmath>
#include <cstddef>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

//   The key one delete took away: the name it was keyed under, the frame, and how many keys the track it left behind
//   holds. A zero says both that this was the last key and that the track went with it.
void DeletedKeyReport::write(OperatorData data) const {
    data.key("name").text(name);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("keys_left").integer(static_cast<long long>(keys_left));
}

//   The rows one Return wrote, one small object each: which subject the row is, its name, the frame and whether the
//   numbers written were the ones the gesture held.
void PinnedRowsReport::write(OperatorData data) const {
    data.key("rows").begin_array();
    for (const RowWritten &row : data.each(rows)) {
        data.begin_object();
        data.key("kind").text(row.kind);
        data.key("name").text(row.name);
        data.key("frame").integer(static_cast<long long>(row.frame));
        data.key("held").truth(row.held);
        data.end_object();
    }
    data.end_array();
    data.when(changed).key("written").truth(true);
    data.when(!changed).key("no_op").truth(true);
}

//   The one number a set-wide delete answers with: how many keys the call took away. A set of a hundred thousand keys is
//   a count and not a list - a list of them is bytes no caller reads, and writing it costs more than the deletion.
void DeletedKeysReport::write(OperatorData data) const { data.key("keys").integer(static_cast<long long>(keys)); }

//   ---- one key of one name: set, delete and the pose the motion's own sampling says ----------------------------
AnswerWith<EditData> named_key_set(const op::motion_set_key &params, ReportTo<KeySetReport> output,
                                   const EditData &edit, const session::View &view, const session::EditStack &) {
    const std::string op = "motion_set_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params.model, edit, view, &cells, &why))
        return keep_edit_data(AnswerWith<EditData>{}, edit, TextBuilder().literal(model_refused(op, why)));
    BoneKeyNumbers numbers;
    if (params.translation) {
        const Triple &given = *params.translation;
        numbers.has_translation = true;
        numbers.translation =
            Vec3{static_cast<float>(given[0]), static_cast<float>(given[1]), static_cast<float>(given[2])};
    }
    if (params.rotation) {
        const Quad &given = *params.rotation;
        numbers.has_rotation = true;
        numbers.rotation = Vec4{static_cast<float>(given[0]), static_cast<float>(given[1]),
                                static_cast<float>(given[2]), static_cast<float>(given[3])};
    }
    if (params.interpolation)
        numbers.curves = channel_curves_of(*params.interpolation);
    const long long frame = *params.frame;
    const std::string name{*params.name};
    const BoneKeyOutcome outcome =
        motion_key_written(edit, cells, op, BoneKeyEditKind::Set, name, static_cast<FrameIndex>(frame), numbers);
    if (!outcome.ok)
        return keep_edit_data(AnswerWith<EditData>{}, edit, TextBuilder().literal(outcome.refusal));
    output(KeySetReport{name, outcome.key, outcome.changed, outcome.inserted});
    return an_answer(std::move(*outcome.value));
}

AnswerWith<EditData> named_key_deleted(const op::motion_delete_key &params, ReportTo<DeletedKeyReport> output,
                                       const EditData &edit, const session::View &view, const session::EditStack &) {
    const std::string op = "motion_delete_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(Optional<std::string_view>{}, edit, view, &cells, &why))
        return keep_edit_data(AnswerWith<EditData>{}, edit, TextBuilder().literal(model_refused(op, why)));
    const long long frame = *params.frame;
    const std::string name{*params.name};
    BoneKeyOutcome outcome = motion_key_written(edit, cells, op, BoneKeyEditKind::Delete, name,
                                                static_cast<FrameIndex>(frame), BoneKeyNumbers{});
    if (!outcome.ok)
        return keep_edit_data(AnswerWith<EditData>{}, edit, TextBuilder().literal(outcome.refusal));
    const MotionValue *after = outcome.value->motion_of(cells.index);
    const BoneTrackValue *bone_track = after == nullptr ? nullptr : bone_track_named(*after, name);
    const ControllerTrackValue *controller_track = after == nullptr ? nullptr : controller_track_named(*after, name);
    const std::size_t left = bone_track != nullptr
                                 ? bone_track->keyframes.size()
                                 : (controller_track == nullptr ? 0 : controller_track->keyframes.size());
    output(DeletedKeyReport{name, static_cast<FrameIndex>(frame), left});
    return an_answer(std::move(*outcome.value));
}

namespace {

//   Whether the gesture candidate is about this frame and this model: it names both, so a stale one is not read here.
bool candidate_is_on_this_frame(const session::View &view, const ModelCells &cells, FrameIndex at) {
    return view.candidate().belongs_to_frame(at) && cells.model != nullptr &&
           view.candidate().belongs_to(cells.model->model_identity());
}

//   The index a morph name stands on in this model, -1 when the model carries none.
int morph_named(const ModelAsset &asset, const std::string &name) {
    for (std::size_t at = 0; at < asset.morphs.size(); ++at) {
        if (asset.morphs[at].name == name)
            return static_cast<int>(at);
    }
    return -1;
}

//   A call that wrote neither cell: the answer hands back the two values as they came in.
AnswerWith<EditData, session::View> both_as_they_came(EditData edit, session::View view) {
    AnswerWith<EditData, session::View> answer;
    answer.edit() = std::move(edit);
    answer.view() = std::move(view);
    return answer;
}

}

//   The keys this frame stands on, written down: every row the selection holds, each as one key of this frame. A row the
//   gesture candidate holds is written as the numbers the candidate shows, and a row it does not hold as the motion's own
//   sampling at that frame. Three subjects, three writers: a bone key, a morph key, and the scene camera's own key when
//   the camera row is the selection.
AnswerWith<EditData, session::View> pose_pinned(const op::keypose &params, ReportTo<PinnedRowsReport> output,
                                                const EditData &edit, const session::View &view,
                                                const session::EditStack &) {
    const std::string op = "keypose";
    const auto refused = [&](const TextBuilder &why) {
        return keep_both(AnswerWith<EditData, session::View>{}, edit, view, why);
    };
    if (view.playing())
        return refused(TextBuilder().literal(op).literal(
            ": refusing: the PLAYBACK is RUNNING - the frame a key would land on is whichever frame the playback has"
            " walked to by then, so it is not the frame you picked (stop the playback first); NOTHING was written and"
            " the undo stack did not move"));
    const long long frame = *params.frame;
    const FrameIndex at =
        frame < 0 ? static_cast<FrameIndex>(display_frame(edit, view)) : static_cast<FrameIndex>(frame);
    //   Which rows this Return writes: the one bone the call names, or every row the selection stands on. The camera is
    //   one per scene and never stands beside a bone, so it is a row of its own.
    const std::string named = params.bone ? std::string(*params.bone) : std::string();
    const session::Selection &selection = view.selection();
    EditData landing = edit;
    std::vector<RowWritten> rows;
    bool changed = false;

    if (named.empty() && selection.on_scene_camera) {
        const values::SceneCamera scene = scene_camera_at(edit, view, at);
        CameraParameters framing = scene.camera;
        framing.frame = at;
        //   A framing a gesture holds is the one this Return lands: it is the framing the picture shows, so the key
        //   written here is exactly it. With no candidate the track's own framing at this frame is the one written.
        const bool held = scene.source == values::SceneCameraSource::Candidate;
        std::optional<CameraKeyOutcome> key;
        AnswerWith<EditData> written = camera_key_written("keypose", framing_as_a_key(framing), {{}, key}, landing);
        if (!written.ok)
            return refused(TextBuilder().literal(written.error));
        changed = written.edit().identity() != landing.identity();
        landing = std::move(written.edit());
        rows.push_back(RowWritten{"camera", std::string(), at, held});
    } else {
        if (edit.models() == 0)
            return refused(TextBuilder().literal(op).literal(
                ": refusing: this scene holds no model - a bone key and a morph key are written into one model's"
                " motion, and there is none here (a scene camera key is written when the camera row is the"
                " selection)"));
        ModelCells cells;
        std::string why;
        if (!model_of_this_call(Optional<std::string_view>{}, edit, view, &cells, &why))
            return refused(TextBuilder().literal(model_refused(op, why)));
        std::vector<std::string> bones;
        if (!named.empty()) {
            bones.push_back(named);
        } else {
            selection.bones.for_each([&](const BoneIndex one) {
                if (one >= 0 && static_cast<std::size_t>(one) < cells.asset->skeleton.bones.size())
                    bones.push_back(cells.asset->skeleton.bones[static_cast<std::size_t>(one)].name);
            });
        }
        const std::vector<std::string> morphs =
            named.empty() ? selection.morphs.to_a_sequence() : std::vector<std::string>();
        //   A controller's key is one record too, and it is written by the same name-addressed door a bone's is: the
        //   selection says which controller, and the plan says whether that name is one at all.
        const std::string controller = bones.empty() && morphs.empty() ? selection.controller : std::string();
        if (bones.empty() && morphs.empty() && controller.empty()) {
            return refused(TextBuilder().literal(op).literal(
                ": refusing: NO ROW IS SELECTED YET - the selection IS the write target, so there is no row to write"
                " the pose seen on this frame into (click a bone in the viewport, or click a bone row, a morph row, a"
                " controller row or the camera row in the structure view; the model row is the MODEL, not a row that"
                " carries keys); NOTHING was written and the undo stack did not move"));
        }
        //   The pose this frame evaluates to, read once: it is the motion and the candidate together, so a row the
        //   gesture holds is written as the numbers it shows. A row it does not hold falls back to the sampling.
        const bool candidate_is_here = candidate_is_on_this_frame(view, cells, at);
        const std::vector<ModelEvaluation> *poses = nullptr;
        if (candidate_is_here)
            poses = &gizmo_detail::pose_before_write_back(edit, view, at);
        MotionSampler sampler(*cells.asset, *cells.motion);
        for (const std::string &bone : bones) {
            const BoneIndex index = cells.asset->skeleton.find(bone);
            SampledBoneMotion sample = sampler.bone_at(at, index);
            bool held = false;
            const GestureOverrideBone *candidate = index >= 0 ? view.candidate().at(index) : nullptr;
            if (candidate_is_here && candidate != nullptr && candidate->holds() && poses != nullptr &&
                cells.index < poses->size() && static_cast<std::size_t>(index) < (*poses)[cells.index].bones.size()) {
                const BonePose &read = (*poses)[cells.index].bones[static_cast<std::size_t>(index)];
                sample.translate = key_space_translate(read);
                sample.rotate = key_space_rotation(read);
                held = true;
            }
            BoneKeyNumbers numbers;
            numbers.has_translation = true;
            numbers.translation = sample.translate;
            numbers.has_rotation = true;
            numbers.rotation = vec4(sample.rotate);
            BoneKeyOutcome outcome = bone_key_written(landing, cells, op, bone, at, numbers);
            if (!outcome.ok)
                return refused(TextBuilder().literal(outcome.refusal));
            changed = changed || outcome.changed;
            rows.push_back(RowWritten{"bone", bone, at, held});
            if (outcome.changed)
                landing = std::move(*outcome.value);
        }
        if (!morphs.empty()) {
            SampledMotion sampled;
            sampler.sample(at, sampled);
            for (const std::string &morph : morphs) {
                const int index = morph_named(*cells.asset, morph);
                if (index < 0)
                    return refused(TextBuilder()
                                       .literal(op)
                                       .literal(": refusing: morph '")
                                       .literal(morph)
                                       .literal("' is not in model '")
                                       .literal(cells.asset->name)
                                       .literal("' (")
                                       .integer(static_cast<long long>(cells.asset->morphs.size()))
                                       .literal(" morph(s)); nothing was written"));
                double weight = static_cast<std::size_t>(index) < sampled.morph_weights.size()
                                    ? sampled.morph_weights[static_cast<std::size_t>(index)]
                                    : 0.0;
                const GestureOverrideMorph *candidate = candidate_is_here ? view.candidate().morph_at(morph) : nullptr;
                const bool held = candidate != nullptr && candidate->holds();
                if (held)
                    weight = candidate->weight;
                MorphKeyOutcome written = morph_key_written(landing, cells, morph, static_cast<long long>(at), weight);
                if (!written.ok)
                    return refused(TextBuilder().literal(written.refusal));
                changed = changed || written.changed;
                rows.push_back(RowWritten{"morph", morph, at, held});
                if (written.changed)
                    landing = std::move(*written.value);
            }
        }
        //   The controller's own seven cells, written into its own track: the numbers are what this frame reads, and
        //   the ones the gesture holds when it holds any - the picture's own value is the value the key takes.
        if (!controller.empty()) {
            const ControllerReading reading = read_controller_value(
                *cells.asset, *cells.motion, planned_controllers_of(*cells.asset), controller, at);
            if (reading.place.kind != ControllerKind::Controller)
                return refused(TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the selection is the controller '")
                                   .literal(controller)
                                   .literal("', which is not one this model's own chains name (it is not a bone of it"
                                            " either), so there is no value standing where that name did; nothing was"
                                            " written"));
            BoneKeyNumbers numbers;
            numbers.has_translation = true;
            numbers.translation = reading.value;
            numbers.has_rotation = true;
            numbers.rotation = reading.rotation;
            bool held = false;
            const GestureOverrideController *candidate =
                candidate_is_here ? view.candidate().controller_at(controller) : nullptr;
            if (candidate != nullptr && candidate->holds()) {
                held = true;
                if (candidate->has_position)
                    numbers.translation = candidate->position;
                if (candidate->has_rotation)
                    numbers.rotation = Vec4{candidate->rotation.x, candidate->rotation.y, candidate->rotation.z,
                                            candidate->rotation.w};
            }
            BoneKeyOutcome outcome =
                motion_key_written(landing, cells, op, BoneKeyEditKind::Set, controller, at, numbers);
            if (!outcome.ok)
                return refused(TextBuilder().literal(outcome.refusal));
            changed = changed || outcome.changed;
            rows.push_back(RowWritten{"controller", controller, at, held});
            if (outcome.changed)
                landing = std::move(*outcome.value);
        }
    }
    output(PinnedRowsReport{std::move(rows), changed});
    if (!changed)
        return both_as_they_came(edit, view);
    //   The candidate these keys now carry is gone: what the picture shows is what the keys say, and a Return is the one
    //   moment the gesture stops being a gesture.
    return both_as_they_came(std::move(landing), session::write_candidate(view, GestureOverride{}));
}

//   ---- every key the view has selected is deleted by the writer its row names ---------------------------------
//   One call deletes the whole set and is one step of the history. It writes no view cell: the set the user picked is
//   still the set the view holds, and the grid paints a selected key only where the motion still has one, so a deleted
//   key stops being red without the selection being taken away. Deleting a key is not choosing another one.
//   The frames are gathered per row before the first one is written and the row is rewritten once: a key deleted on its
//   own copies and hashes the track it stands in, which is what a set of a hundred thousand keys pays for and a set of
//   one does not. The rows keep the order their first key was picked in, which is the order the answer lists them in.
AnswerWith<EditData> selected_key_deleted(const op::_delete_key &, ReportTo<DeletedKeysReport> output,
                                          const EditData &edit, const session::View &view, const session::EditStack &) {
    const std::string op = "_delete_key";
    const auto refused = [&](const TextBuilder &why) { return keep_edit_data(AnswerWith<EditData>{}, edit, why); };
    const std::vector<session::SelectedKey> selected = view.selection().keys.keys.to_a_sequence();
    if (selected.empty())
        return refused(TextBuilder().literal(op).literal(
            ": refusing: NO KEY IS SELECTED - keys are selected by clicking their diamonds in the time view, and only"
            " the keys that are selected would be deleted (never a whole bone); nothing was done"));

    //   Every cell is judged before the first key is written: a set with one cell this layer cannot delete refuses as a
    //   whole, so a call never leaves half of its answer behind.
    enum class Writer { Bone, Morph, Camera, Controller };
    const auto writer_name = [](Writer writer) {
        switch (writer) {
        case Writer::Morph:
            return "morph";
        case Writer::Camera:
            return "camera";
        case Writer::Controller:
            return "controller";
        case Writer::Bone:
            break;
        }
        return "bone";
    };
    struct PlannedRow {
        std::size_t model = 0;
        std::string name;
        //   The row as a refusal names it.
        std::string asked;
        Writer writer = Writer::Bone;
        std::vector<FrameIndex> frames;
    };
    std::vector<PlannedRow> planned_rows;
    std::unordered_map<values::RowIdentity, std::size_t, values::RowIdentityHash> rows_seen;

    //   How many records one row's own track carries at a frame: the plan reads it, and a key the motion no longer
    //   carries refuses rather than being skipped.
    const auto records_at = [&edit](const PlannedRow &row, FrameIndex frame) -> std::size_t {
        const MotionValue *motion = edit.motion_of(row.model);
        if (motion == nullptr)
            return 0;
        switch (row.writer) {
        case Writer::Bone: {
            const BoneTrackValue *track = bone_track_named(*motion, row.name);
            return track == nullptr ? 0 : track->keyframes.count_at(frame);
        }
        case Writer::Controller: {
            const ControllerTrackValue *track = controller_track_named(*motion, row.name);
            return track == nullptr ? 0 : track->keyframes.count_at(frame);
        }
        case Writer::Morph: {
            const MorphTrackValue *track = morph_track_named(*motion, row.name);
            return track == nullptr ? 0 : track->keyframes.count_at(frame);
        }
        case Writer::Camera:
            break;
        }
        return camera_keys_at(edit, frame);
    };

    for (std::size_t at = 0; at < selected.size(); at++) {
        const session::SelectedKey &one = selected[at];
        const values::RowIdentity &identity = one.row;
        auto seen = rows_seen.find(identity);
        if (seen == rows_seen.end()) {
            PlannedRow row;
            row.model = static_cast<std::size_t>(identity.model);
            row.asked = identity.text();
            if (identity.kind == values::RowKind::Camera) {
                row.writer = Writer::Camera;
            } else {
                if (identity.kind != values::RowKind::Bone && identity.kind != values::RowKind::Morph &&
                    identity.kind != values::RowKind::Controller)
                    return refused(TextBuilder()
                                       .literal(op)
                                       .literal(": refusing: the selected key is on the row '")
                                       .literal(row.asked)
                                       .literal("', and this layer deletes bone keys, morph keys, a controller's"
                                                " own key and the scene camera's key; a chain's IK switch is not a"
                                                " key of this selection, and a model row or a group row folds the"
                                                " keys beneath it rather than carrying one, so nothing was done"
                                                " rather than deleting something else"));
                const ModelAsset *asset = asset_of(edit, row.model);
                const MotionValue *motion = edit.motion_of(row.model);
                if (asset == nullptr || motion == nullptr)
                    return refused(TextBuilder()
                                       .literal(op)
                                       .literal(": refusing: the selected key (row '")
                                       .literal(row.asked)
                                       .literal("') names a model with no skeleton or no action this scene can"
                                                " reach; nothing was done"));
                if (identity.kind == values::RowKind::Controller) {
                    const PlannedControllers controllers = planned_controllers_of(*asset);
                    if (identity.index < 0 || static_cast<std::size_t>(identity.index) >= controllers.size())
                        return refused(
                            TextBuilder()
                                .literal(op)
                                .literal(": refusing: the selected key names a controller of ")
                                .literal(model_cell(edit, asset, row.model))
                                .literal(", and this model's own chains name no such controller any more; nothing"
                                         " was done"));
                    row.name = controllers[static_cast<std::size_t>(identity.index)].name;
                    row.writer = Writer::Controller;
                } else if (identity.kind == values::RowKind::Morph) {
                    if (identity.index < 0 || static_cast<std::size_t>(identity.index) >= asset->morphs.size())
                        return refused(TextBuilder()
                                           .literal(op)
                                           .literal(": refusing: the selected key names a morph of ")
                                           .literal(model_cell(edit, asset, row.model))
                                           .literal(", and this action carries no such morph any more; nothing was"
                                                    " done"));
                    row.name = asset->morphs[static_cast<std::size_t>(identity.index)].name;
                    row.writer = Writer::Morph;
                } else {
                    if (identity.index < 0 || static_cast<std::size_t>(identity.index) >= asset->skeleton.bones.size())
                        return refused(TextBuilder()
                                           .literal(op)
                                           .literal(": refusing: the selected key names a bone of ")
                                           .literal(model_cell(edit, asset, row.model))
                                           .literal(", and this model carries no such bone any more; nothing was"
                                                    " done"));
                    row.name = asset->skeleton.bones[static_cast<std::size_t>(identity.index)].name;
                    row.writer = Writer::Bone;
                }
            }
            seen = rows_seen.emplace(identity, planned_rows.size()).first;
            planned_rows.push_back(std::move(row));
        }
        const std::size_t index = seen->second;
        if (records_at(planned_rows[index], one.frame) == 0)
            return refused(TextBuilder()
                               .literal(op)
                               .literal(": refusing: the selected key (row '")
                               .literal(planned_rows[index].asked)
                               .literal("', frame ")
                               .integer(one.frame)
                               .literal(") is not in this session any more (the motion changed under it); nothing"
                                        " was done"));
        planned_rows[index].frames.push_back(one.frame);
    }

    //   One write per row: the frames of the row are the run its writer takes, and the rows go in the order their first
    //   key was picked in.
    EditData landing = edit;
    for (const PlannedRow &one : planned_rows) {
        const auto a_refusal_about = [&](const std::string &problem, FrameIndex frame) {
            return refused(TextBuilder()
                               .literal(op)
                               .literal(": refusing: the write door did not delete the key (row '")
                               .literal(one.asked)
                               .literal("', frame ")
                               .integer(frame)
                               .literal("): ")
                               .literal(problem)
                               .literal("; nothing was written"));
        };
        if (one.writer == Writer::Camera) {
            for (const FrameIndex frame : one.frames) {
                CameraKeyWrite write;
                write.frame = frame;
                write.has_key = false;
                WrittenEdit written = a_camera_key_written(landing, write);
                if (!written.landed())
                    return a_refusal_about(written.problem, frame);
                landing = std::move(written.value);
            }
            continue;
        }
        ModelCells cells;
        cells.index = one.model;
        cells.model = landing.model_at(one.model);
        cells.motion = landing.motion_of(one.model);
        cells.asset = asset_of(landing, one.model);
        if (cells.model == nullptr || cells.motion == nullptr || cells.asset == nullptr)
            return refused(TextBuilder()
                               .literal(op)
                               .literal(": refusing: the selected key (row '")
                               .literal(one.asked)
                               .literal("') names a model with no skeleton or no action this scene can reach;"
                                        " nothing was done"));
        if (one.writer == Writer::Morph) {
            EditData taken;
            const std::string problem = morph_keys_taken_away(landing, one.model, one.name, one.frames, &taken);
            if (!problem.empty())
                return a_refusal_about(problem, one.frames.front());
            landing = std::move(taken);
            continue;
        }
        //   A bone's key and a controller's key are one record, and one name-addressed door deletes both: the row said
        //   which kind it was, and the name is all the door needs.
        BoneKeyOutcome outcome = motion_keys_deleted(landing, cells, op, one.name, one.frames);
        if (!outcome.ok)
            return refused(TextBuilder().literal(outcome.refusal));
        landing = std::move(*outcome.value);
    }

    output(DeletedKeysReport{selected.size()});
    return an_answer(std::move(landing));
}

MMDM_BIND(
    motion_set_key, named_key_set, nullptr, declare_report<Report>,
    "insert or replace one key at (name, frame), leaving every other key untouched: a name that is a bone of"
    " the model writes that bone's key, and a name the model's chain plan names writes that controller's own key -"
    " one record either way, with the same four curves. This call writes the key's translation, its rotation and any"
    " number of its channel curves, and a part it leaves out keeps what the key already reads - a frame with no key"
    " reads the motion's own sampling there, curves included. A curve that really differs from the key's own drops"
    " the VMD interpolation block the file gave it. A name that is neither is refused with both readings named. Its"
    " data is the key as it now reads, plus action (inserted or replaced); no_op means the key already read exactly"
    " these numbers and curves, so nothing was written")

MMDM_BIND(motion_delete_key, named_key_deleted, nullptr, declare_report<Report>,
          "delete one key at (name, frame), leaving every other key untouched: a name that is a"
          " bone of the model deletes that bone's key, a name the model's chain plan names deletes"
          " that controller's own key, and deleting the last key of a track takes the track with it")

MMDM_BIND(keypose, pose_pinned, nullptr, declare_report<Report>,
          "write this frame's keys for every row the selection holds. A row the gesture"
          " candidate holds is written as the numbers that candidate shows, and a row it does not hold as the"
          " motion's (or the camera track's) own value at that frame; a bone, a morph and the scene camera are"
          " the three subjects, and the candidate the keys now carry is dropped; no_op means every row"
          " already carried exactly the numbers that Return would write, so nothing was written")

MMDM_BIND(_delete_key, selected_key_deleted, nullptr, declare_report<Report>,
          "delete every key this session has selected, and nothing else: each row goes through its own"
          " writer - a bone key through motion_delete_key, a morph key through"
          " motion_delete_morph_key and a camera key of the scene's track through"
          " camera_delete_key. The view is not written: the selected"
          " keys and the rest of the selection stay where they are. Its data is one number: how many keys"
          " the call took away, never the keys themselves: _delete_key")
}
}
