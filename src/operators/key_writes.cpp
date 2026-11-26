#include "operators/edit_writes_internal.h"

#include "core/gesture_override.h"
#include "core/log_line.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/vmd_draft.h"
#include "io/text_builder.h"
#include "operators/derived_store.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/row_model.h"
#include "operators/values.h"
#include "session/row_model.h"
#include "session/view_write.h"

#include <cmath>
#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

//   The key one delete took away: the name it was keyed under, the frame, and how many keys the track it left behind
//   holds. A zero says both that this was the last key and that the track went with it.
void write_deleted_key_data(OperatorData &data, const std::string &name, FrameIndex frame, std::size_t keys_left) {
    data.key("name").text(name);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("keys_left").integer(static_cast<long long>(keys_left));
}

//   The rows one Return wrote, one small object each: which subject the row is, its name, the frame and whether the
//   numbers written were the ones the gesture held.
void write_pinned_rows_data(OperatorData &data, const std::vector<RowWritten> &rows, bool changed) {
    data.key("rows").begin_array();
    for (const RowWritten &row : rows) {
        data.begin_object();
        data.key("kind").text(row.kind);
        data.key("name").text(row.name);
        data.key("frame").integer(static_cast<long long>(row.frame));
        data.key("held").truth(row.held);
        data.end_object();
    }
    data.end_array();
    if (changed)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

//   The rows one delete took away, one small object each.
void write_deleted_rows_data(OperatorData &data, const std::vector<RowWritten> &rows) {
    data.key("rows").begin_array();
    for (const RowWritten &row : rows) {
        data.begin_object();
        data.key("kind").text(row.kind);
        data.key("name").text(row.name);
        data.key("frame").integer(static_cast<long long>(row.frame));
        data.end_object();
    }
    data.end_array();
}

//   ---- one key of one name: set, delete and the pose the motion's own sampling says ----------------------------
AnswerWith<EditData> named_key_set(const Params &params, OperatorData data, const EditData &edit,
                                   const session::View &view, const session::EditStack &) {
    const std::string op = "motion_set_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return keep_document(AnswerWith<EditData>{}, edit, io::TextBuilder().literal(model_refused(op, why)));
    const NumbersView translation_numbers = param_numbers(params, "translation");
    const NumbersView rotation_numbers = param_numbers(params, "rotation");
    BoneKeyNumbers numbers;
    numbers.has_translation = !translation_numbers.empty();
    numbers.has_rotation = !rotation_numbers.empty();
    numbers.translation = Vec3{static_cast<float>(translation_numbers[0]), static_cast<float>(translation_numbers[1]),
                               static_cast<float>(translation_numbers[2])};
    numbers.rotation = Vec4{static_cast<float>(rotation_numbers[0]), static_cast<float>(rotation_numbers[1]),
                            static_cast<float>(rotation_numbers[2]), static_cast<float>(rotation_numbers[3])};
    if (const ChannelCurves *curves = param_curves(params, "interpolation"); curves != nullptr)
        numbers.curves = *curves;
    const long long frame = param_integer(params, "frame");
    const std::string name{param_text(params, "name")};
    const BoneKeyOutcome outcome =
        motion_key_written(edit, cells, op, BoneKeyEditKind::Set, name, static_cast<FrameIndex>(frame), numbers);
    if (!outcome.ok)
        return keep_document(AnswerWith<EditData>{}, edit, io::TextBuilder().literal(outcome.refusal));
    if (data.writing())
        write_key_set_data(data, name, outcome);
    return an_answer(std::move(*outcome.value));
}

AnswerWith<EditData> named_key_deleted(const Params &params, OperatorData data, const EditData &edit,
                                       const session::View &view, const session::EditStack &) {
    const std::string op = "motion_delete_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return keep_document(AnswerWith<EditData>{}, edit, io::TextBuilder().literal(model_refused(op, why)));
    const long long frame = param_integer(params, "frame");
    const std::string name{param_text(params, "name")};
    BoneKeyOutcome outcome = motion_key_written(edit, cells, op, BoneKeyEditKind::Delete, name,
                                                static_cast<FrameIndex>(frame), BoneKeyNumbers{});
    if (!outcome.ok)
        return keep_document(AnswerWith<EditData>{}, edit, io::TextBuilder().literal(outcome.refusal));
    const MotionValue *after = outcome.value->motion_of(cells.index);
    const BoneTrackValue *bone_track = after == nullptr ? nullptr : bone_track_named(*after, name);
    const ControllerTrackValue *controller_track = after == nullptr ? nullptr : controller_track_named(*after, name);
    const std::size_t left = bone_track != nullptr
                                 ? bone_track->keyframes.size()
                                 : (controller_track == nullptr ? 0 : controller_track->keyframes.size());
    write_deleted_key_data(data, name, static_cast<FrameIndex>(frame), left);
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
AnswerWith<EditData, session::View> pose_pinned(const Params &params, OperatorData data, const EditData &edit,
                                                const session::View &view, const session::EditStack &history) {
    const std::string op = "keypose";
    const auto refused = [&](const io::TextBuilder &why) {
        return keep_both(AnswerWith<EditData, session::View>{}, edit, view, why);
    };
    if (view.playing())
        return refused(io::TextBuilder().literal(op).literal(
            ": refusing: the PLAYBACK is RUNNING - the frame a key would land on is whichever frame the playback has"
            " walked to by then, so it is not the frame you picked (stop the playback first); NOTHING was written and"
            " the undo stack did not move"));
    const long long frame = param_integer(params, "frame");
    const FrameIndex at =
        frame < 0 ? static_cast<FrameIndex>(display_frame(edit, view)) : static_cast<FrameIndex>(frame);
    //   Which rows this Return writes: the one bone the call names, or every row the selection stands on. The camera is
    //   one per scene and never stands beside a bone, so it is a row of its own.
    std::string named{param_text(params, "bone")};
    if (named == "None")
        named.clear();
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
        const bool held = scene.source == "candidate";
        AnswerWith<EditData> written =
            camera_key_written("keypose", framing_as_a_key(framing), OperatorData{}, landing, history);
        if (!written.ok)
            return refused(io::TextBuilder().literal(written.error));
        changed = written.edit().identity() != landing.identity();
        landing = std::move(written.edit());
        rows.push_back(RowWritten{"camera", std::string(), at, held});
    } else {
        if (edit.models() == 0)
            return refused(io::TextBuilder().literal(op).literal(
                ": refusing: this scene holds no model - a bone key and a morph key are written into one model's"
                " motion, and there is none here (a scene camera key is written when the camera row is the"
                " selection)"));
        ModelCells cells;
        std::string why;
        if (!model_of_this_call(params, edit, view, &cells, &why))
            return refused(io::TextBuilder().literal(model_refused(op, why)));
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
            return refused(io::TextBuilder().literal(op).literal(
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
                sample.translate = read.anim_translate;
                sample.rotate = read.anim_rotate;
                held = true;
            }
            BoneKeyNumbers numbers;
            numbers.has_translation = true;
            numbers.translation = sample.translate;
            numbers.has_rotation = true;
            numbers.rotation = vec4(sample.rotate);
            BoneKeyOutcome outcome = bone_key_written(landing, cells, op, BoneKeyEditKind::Set, bone, at, numbers);
            if (!outcome.ok)
                return refused(io::TextBuilder().literal(outcome.refusal));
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
                    return refused(io::TextBuilder()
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
                const Operator &morph_op = operator_named("motion_set_morph_key");
                Params key;
                put_param(key, morph_op, "morph", morph);
                put_param(key, morph_op, "frame", static_cast<long long>(at));
                put_param(key, morph_op, "weight", weight);
                put_param(key, morph_op, "model", model_identity_cell(edit, cells.index));
                AnswerWith<EditData> written = morph_key_set(key, OperatorData{}, landing, view, history);
                if (!written.ok)
                    return refused(io::TextBuilder().literal(written.error));
                changed = changed || written.edit().identity() != landing.identity();
                rows.push_back(RowWritten{"morph", morph, at, held});
                landing = std::move(written.edit());
            }
        }
        //   The controller's own seven cells, written into its own track: the numbers are what this frame reads, and
        //   the ones the gesture holds when it holds any - the picture's own value is the value the key takes.
        if (!controller.empty()) {
            const ControllerReading reading = read_controller_value(
                *cells.asset, *cells.motion, planned_controllers_of(*cells.asset), controller, at);
            if (reading.place.kind != ControllerKind::Controller)
                return refused(io::TextBuilder()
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
                return refused(io::TextBuilder().literal(outcome.refusal));
            changed = changed || outcome.changed;
            rows.push_back(RowWritten{"controller", controller, at, held});
            if (outcome.changed)
                landing = std::move(*outcome.value);
        }
    }
    write_pinned_rows_data(data, rows, changed);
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
AnswerWith<EditData> selected_key_deleted(const Params &, OperatorData data, const EditData &edit,
                                          const session::View &view, const session::EditStack &) {
    const std::string op = "delete_key";
    const auto refused = [&](const io::TextBuilder &why) { return keep_document(AnswerWith<EditData>{}, edit, why); };
    const std::vector<session::SelectedKey> selected = view.selection().keys.keys.to_a_sequence();
    if (selected.empty())
        return refused(io::TextBuilder().literal(op).literal(
            ": refusing: NO KEY IS SELECTED - keys are selected by clicking their diamonds in the time view, and only"
            " the keys that are selected would be deleted (never a whole bone); nothing was done"));

    //   Every cell is judged before the first key is written: a set with one cell this layer cannot delete refuses as a
    //   whole, so a call never leaves half of its answer behind.
    struct PlannedKey {
        session::SelectedKey key;
        values::RowIdentity identity;
        std::size_t model = 0;
        std::string name;
        enum class Writer { Bone, Morph, Camera, Controller } writer = Writer::Bone;
    };
    std::vector<PlannedKey> plan;
    for (const session::SelectedKey &one : selected) {
        PlannedKey planned;
        planned.key = one;
        if (!values::parse_row_identity(one.row, &planned.identity))
            return refused(io::TextBuilder()
                               .literal(op)
                               .literal(": refusing: the selected key names the row '")
                               .literal(one.row)
                               .literal("', which is not a row identity any more; nothing was done"));
        const std::string asked = planned.identity.text();
        if (planned.identity.kind == values::RowKind::Camera) {
            if (camera_keys_at(edit, one.frame) == 0)
                return refused(io::TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the selected key (row '")
                                   .literal(asked)
                                   .literal("', frame ")
                                   .integer(one.frame)
                                   .literal(") is not in this session any more (the motion changed under"
                                            " it); nothing was done"));
            planned.writer = PlannedKey::Writer::Camera;
            plan.push_back(std::move(planned));
            continue;
        }
        if (planned.identity.kind != values::RowKind::Bone && planned.identity.kind != values::RowKind::Morph &&
            planned.identity.kind != values::RowKind::Controller)
            return refused(io::TextBuilder()
                               .literal(op)
                               .literal(": refusing: the selected key is on the row '")
                               .literal(asked)
                               .literal("', and this layer deletes bone keys, morph keys, a controller's own key and"
                                        " the scene camera's key; a chain's IK switch is not a key of this selection,"
                                        " and a model row or a group row folds the keys beneath it rather than"
                                        " carrying one, so nothing was done rather than deleting something else"));
        planned.model = static_cast<std::size_t>(planned.identity.model);
        const ModelAsset *asset = asset_of(edit, planned.model);
        const MotionValue *motion = edit.motion_of(planned.model);
        if (asset == nullptr || motion == nullptr)
            return refused(io::TextBuilder()
                               .literal(op)
                               .literal(": refusing: the selected key (row '")
                               .literal(asked)
                               .literal("') names a model with no skeleton or no action this scene can reach; nothing"
                                        " was done"));
        if (planned.identity.kind == values::RowKind::Controller) {
            const PlannedControllers controllers = planned_controllers_of(*asset);
            if (planned.identity.index < 0 || static_cast<std::size_t>(planned.identity.index) >= controllers.size())
                return refused(io::TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the selected key names a controller of ")
                                   .literal(model_cell(edit, asset, planned.model))
                                   .literal(", and this model's own chains name no such controller any more; nothing"
                                            " was done"));
            planned.name = controllers[static_cast<std::size_t>(planned.identity.index)].name;
            planned.writer = PlannedKey::Writer::Controller;
            const ControllerTrackValue *track = controller_track_named(*motion, planned.name);
            if (track == nullptr || track->keyframes.count_at(one.frame) == 0)
                return refused(io::TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the selected key (row '")
                                   .literal(asked)
                                   .literal("', frame ")
                                   .integer(one.frame)
                                   .literal(") is not in this session any more (the motion changed under it); nothing"
                                            " was done"));
        } else if (planned.identity.kind == values::RowKind::Morph) {
            if (planned.identity.index < 0 || static_cast<std::size_t>(planned.identity.index) >= asset->morphs.size())
                return refused(io::TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the selected key names a morph of ")
                                   .literal(model_cell(edit, asset, planned.model))
                                   .literal(", and this action carries no such morph any more; nothing was done"));
            planned.name = asset->morphs[static_cast<std::size_t>(planned.identity.index)].name;
            planned.writer = PlannedKey::Writer::Morph;
            const MorphTrackValue *track = morph_track_named(*motion, planned.name);
            if (track == nullptr || track->keyframes.count_at(one.frame) == 0)
                return refused(io::TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the selected key (row '")
                                   .literal(asked)
                                   .literal("', frame ")
                                   .integer(one.frame)
                                   .literal(") is not in this session any more (the motion changed under it); nothing"
                                            " was done"));
        } else {
            if (planned.identity.index < 0 ||
                static_cast<std::size_t>(planned.identity.index) >= asset->skeleton.bones.size())
                return refused(io::TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the selected key names a bone of ")
                                   .literal(model_cell(edit, asset, planned.model))
                                   .literal(", and this model carries no such bone any more; nothing was done"));
            planned.name = asset->skeleton.bones[static_cast<std::size_t>(planned.identity.index)].name;
            planned.writer = PlannedKey::Writer::Bone;
            const BoneTrackValue *track = bone_track_named(*motion, planned.name);
            if (track == nullptr || track->keyframes.count_at(one.frame) == 0)
                return refused(io::TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the selected key (row '")
                                   .literal(asked)
                                   .literal("', frame ")
                                   .integer(one.frame)
                                   .literal(") is not in this session any more (the motion changed under it); nothing"
                                            " was done"));
        }
        plan.push_back(std::move(planned));
    }

    EditData landing = edit;
    std::vector<RowWritten> rows;
    for (const PlannedKey &one : plan) {
        io::TextBuilder place;
        place.literal("row '").literal(one.identity.text()).literal("', frame ").integer(one.key.frame);
        const std::string where = place.take();
        if (one.writer == PlannedKey::Writer::Camera) {
            CameraKeyWrite write;
            write.frame = one.key.frame;
            write.has_key = false;
            WrittenEdit written = a_camera_key_written(landing, write);
            if (!written.landed())
                return refused(io::TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the write door did not delete the key (")
                                   .literal(where)
                                   .literal("): ")
                                   .literal(written.problem)
                                   .literal("; nothing was written"));
            landing = std::move(written.value);
            rows.push_back(RowWritten{"camera", std::string(), one.key.frame, false});
            continue;
        }
        if (one.writer == PlannedKey::Writer::Morph) {
            EditData taken;
            const std::string problem = morph_key_taken_away(landing, one.model, one.name, one.key.frame, &taken);
            if (!problem.empty())
                return refused(io::TextBuilder()
                                   .literal(op)
                                   .literal(": refusing: the write door did not delete the key (")
                                   .literal(where)
                                   .literal("): ")
                                   .literal(problem)
                                   .literal("; nothing was written"));
            landing = std::move(taken);
            rows.push_back(RowWritten{"morph", one.name, one.key.frame, false});
            continue;
        }
        ModelCells cells;
        cells.index = one.model;
        cells.model = landing.model_at(one.model);
        cells.motion = landing.motion_of(one.model);
        cells.asset = asset_of(landing, one.model);
        if (cells.model == nullptr || cells.motion == nullptr || cells.asset == nullptr)
            return refused(io::TextBuilder()
                               .literal(op)
                               .literal(": refusing: the selected key (")
                               .literal(where)
                               .literal(") names a model with no skeleton or no action this scene can reach; nothing"
                                        " was done"));
        //   A bone's key and a controller's key are one record, and one name-addressed door deletes both: the row
        //   said which kind it was, and the name is all the door needs.
        BoneKeyOutcome outcome =
            motion_key_written(landing, cells, op, BoneKeyEditKind::Delete, one.name, one.key.frame, BoneKeyNumbers{});
        if (!outcome.ok)
            return refused(io::TextBuilder().literal(outcome.refusal));
        landing = std::move(*outcome.value);
        rows.push_back(RowWritten{one.writer == PlannedKey::Writer::Controller ? "controller" : "bone", one.name,
                                  one.key.frame, false});
    }
    write_deleted_rows_data(data, rows);
    return an_answer(std::move(landing));
}
using BoneKeySetWriter = decltype(&named_key_set);
using BoneKeyDeleteWriter = decltype(&named_key_deleted);
using PoseWriter = decltype(&pose_pinned);
using KeyDeleteWriter = decltype(&selected_key_deleted);
static_assert(writes_of_implementation<BoneKeySetWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<BoneKeyDeleteWriter> == Writes{true, false, false});
//   The one bone-key writer whose face carries the view too: the Return lands the keys and drops the candidate it read.
static_assert(writes_of_implementation<PoseWriter> == Writes{true, true, false});
//   The delete door writes the edit data and nothing else: a deleted key leaves the view's key set where it was.
static_assert(writes_of_implementation<KeyDeleteWriter> == Writes{true, false, false});
static_assert(!touches_state_of_implementation<BoneKeySetWriter>);
static_assert(!touches_state_of_implementation<BoneKeyDeleteWriter>);
static_assert(!touches_state_of_implementation<PoseWriter>);
static_assert(!touches_state_of_implementation<KeyDeleteWriter>);
}
}
