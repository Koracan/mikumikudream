#include "operators/edit_writes_internal.h"

#include "session/edit_data_write.h"
#include "core/gesture_override.h"
#include "core/log_line.h"
#include "eval/ik_apply.h"
#include "eval/motion_edit.h"
#include "eval/motion_sampler.h"
#include "eval/vmd_draft.h"
#include "operators/derived_store.h"
#include "operators/gizmo_machine_detail.h"
#include "operators/row_model.h"
#include "operators/values.h"
#include "session/row_model.h"
#include "io/text_spelling.h"
#include "session/view_write.h"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

InterpolationCurve *curve_slot(BoneKeyframe &key, BoneCurveChannel channel) {
    switch (channel) {
    case BoneCurveChannel::TranslationX:
        return &key.ix;
    case BoneCurveChannel::TranslationY:
        return &key.iy;
    case BoneCurveChannel::TranslationZ:
        return &key.iz;
    case BoneCurveChannel::Rotation:
        return &key.irotation;
    }
    return &key.ix;
}

bool same_curve(const InterpolationCurve &left, const InterpolationCurve &right) {
    return left.x1 == right.x1 && left.y1 == right.y1 && left.x2 == right.x2 && left.y2 == right.y2;
}

}

//   The key one delete took away: the bone it belonged to, the frame, and how many keys the track it left behind holds.
void write_deleted_bone_key_data(OperatorData &data, const std::string &bone, FrameIndex frame, std::size_t keys_left) {
    data.key("bone").text(bone);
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

//   One curve write: the channel it rewrote, the four numbers it landed and whether the key had to drop the VMD block it
//   was read with.
void write_curve_data(OperatorData &data, const std::string &bone, FrameIndex frame, const std::string &channel,
                      const InterpolationCurve &curve, bool dropped_block) {
    data.key("bone").text(bone);
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("channel").text(channel);
    data.key("curve").begin_array();
    data.integer(static_cast<long long>(curve.x1));
    data.integer(static_cast<long long>(curve.y1));
    data.integer(static_cast<long long>(curve.x2));
    data.integer(static_cast<long long>(curve.y2));
    data.end_array();
    data.key("dropped_block").truth(dropped_block);
}

//   ---- one bone key: set, delete and the pose the motion's own sampling says -----------------------------------
AnswerWith<EditData> bone_key_set(const Params &params, OperatorData data, const EditData &edit,
                                  const session::View &view, const session::EditStack &) {
    const std::string op = "motion_set_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, model_refused(op, why));
    const NumbersView translation_numbers = param_numbers(params, "translation");
    const NumbersView rotation_numbers = param_numbers(params, "rotation");
    const bool has_translation = !translation_numbers.empty();
    const bool has_rotation = !rotation_numbers.empty();
    const Vec3 translation{static_cast<float>(translation_numbers[0]), static_cast<float>(translation_numbers[1]),
                           static_cast<float>(translation_numbers[2])};
    const Vec4 rotation{static_cast<float>(rotation_numbers[0]), static_cast<float>(rotation_numbers[1]),
                        static_cast<float>(rotation_numbers[2]), static_cast<float>(rotation_numbers[3])};
    const long long frame = param_integer(params, "frame");
    const BoneKeyOutcome outcome =
        bone_key_written(edit, cells, op, BoneKeyEditKind::Set, std::string(param_text(params, "bone")),
                         static_cast<FrameIndex>(frame), has_translation, translation, has_rotation, rotation);
    if (!outcome.ok)
        return a_refusal(edit, outcome.refusal);
    if (data.writing())
        write_key_data(*data.sink, std::string(param_text(params, "bone")), static_cast<FrameIndex>(frame), outcome);
    return an_answer(std::move(*outcome.value));
}

AnswerWith<EditData> bone_key_deleted(const Params &params, OperatorData data, const EditData &edit,
                                      const session::View &view, const session::EditStack &) {
    const std::string op = "motion_delete_key";
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, model_refused(op, why));
    const long long frame = param_integer(params, "frame");
    const std::string bone{param_text(params, "bone")};
    BoneKeyOutcome outcome = bone_key_written(edit, cells, op, BoneKeyEditKind::Delete, bone,
                                              static_cast<FrameIndex>(frame), false, Vec3{}, false, Vec4{});
    if (!outcome.ok)
        return a_refusal(edit, outcome.refusal);
    const MotionValue *after = outcome.value->motion_of(cells.index);
    const BoneTrackValue *track = after == nullptr ? nullptr : bone_track_named(*after, bone);
    write_deleted_bone_key_data(data, bone, static_cast<FrameIndex>(frame),
                                track == nullptr ? 0 : track->keyframes.size());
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
    const auto refused = [&](const std::string &why) {
        return keep_both(AnswerWith<EditData, session::View>{}, edit, view, why);
    };
    if (view.playing())
        return refused("keypose: refusing: the PLAYBACK is RUNNING - the frame a key would land on is whichever frame"
                       " the playback has walked to by then, so it is not the frame you picked (stop the playback"
                       " first); NOTHING was written and the undo stack did not move");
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
            return refused(written.error);
        changed = written.edit().identity() != landing.identity();
        landing = std::move(written.edit());
        rows.push_back(RowWritten{"camera", std::string(), at, held});
    } else {
        if (edit.models() == 0)
            return refused("keypose: refusing: this scene holds no model - a bone key and a morph key are written into"
                           " one model's motion, and there is none here (a scene camera key is written when the camera"
                           " row is the selection)");
        ModelCells cells;
        std::string why;
        if (!model_of_this_call(params, edit, view, &cells, &why))
            return refused(model_refused(op, why));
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
        //   The chain rows the key set holds are this frame's keys of those chains: the set says which rows, and each
        //   row answers which chain and which of its two cells it is.
        std::vector<values::RowIdentity> chain_rows;
        if (named.empty()) {
            selection.keys.keys.for_each([&chain_rows](const session::SelectedKey &key) {
                values::RowIdentity identity;
                if (!values::parse_row_identity(key.row, &identity))
                    return;
                if (identity.kind != values::RowKind::IkGoal && identity.kind != values::RowKind::IkSwitch)
                    return;
                for (const values::RowIdentity &held_row : chain_rows) {
                    if (held_row.text() == identity.text())
                        return;
                }
                chain_rows.push_back(identity);
            });
        }
        //   A controller's key is its own value, written by the door that owns controllers: this Return writes the
        //   rows a call stands on, and saying so is better than "no row is selected".
        if (bones.empty() && morphs.empty() && chain_rows.empty() && !selection.controller.empty())
            return refused(op + ": refusing: the selection is the controller '" + selection.controller +
                           "', whose key is written by set_controller_value, or by its chain's ik_key(goal=...) when"
                           " it is a chain's goal; this Return writes bone keys, morph keys, chain rows and the scene"
                           " camera's key; nothing was written");
        if (bones.empty() && morphs.empty() && chain_rows.empty())
            return refused("keypose: refusing: NO ROW IS SELECTED YET - the selection IS the write target, so there is"
                           " no row to write the pose seen on this frame into (click a bone in the viewport, or click a"
                           " bone row, a morph row, a chain row's key or the camera row in the structure view; the"
                           " model row is the MODEL, not a row that carries keys); NOTHING was written and the undo"
                           " stack did not move");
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
            BoneKeyOutcome outcome = bone_key_written(landing, cells, op, BoneKeyEditKind::Set, bone, at, true,
                                                      sample.translate, true, vec4(sample.rotate));
            if (!outcome.ok)
                return refused(outcome.refusal);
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
                    return refused(op + ": refusing: morph '" + morph + "' is not in model '" + cells.asset->name +
                                   "' (" + std::to_string(cells.asset->morphs.size()) +
                                   " morph(s)); nothing was written");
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
                    return refused(written.error);
                changed = changed || written.edit().identity() != landing.identity();
                rows.push_back(RowWritten{"morph", morph, at, held});
                landing = std::move(written.edit());
            }
        }
        //   The chain rows the key set holds are this frame's keys of those chains, written by the door that owns
        //   chains: a goal is written where this frame (candidate included) shows it, and a switch is written as the
        //   record that says this frame is driven. One value, one writer - a chain row never grows a writer of its own.
        for (const values::RowIdentity &identity : chain_rows) {
            const ChainRow chain = chain_row_of(edit, identity);
            if (!chain.ok)
                return refused(op + ": refusing: the selected key is on the row '" + identity.text() +
                               "': " + chain.problem + "; nothing was written");
            const Operator &chain_op = operator_named("ik_key");
            Params key;
            put_param(key, chain_op, "chain", chain.token);
            put_param(key, chain_op, "frame", static_cast<long long>(at));
            const std::string model_cell = model_identity_cell(edit, chain.model);
            put_param(key, chain_op, "model", model_cell);
            bool held = false;
            if (chain.is_switch) {
                put_param(key, chain_op, "driven", true);
            } else {
                const ModelAsset *asset = asset_of(edit, chain.model);
                const MotionValue *motion = edit.motion_of(chain.model);
                const std::vector<ModelEvaluation> &poses = gizmo_detail::pose_before_write_back(edit, view, at);
                if (asset == nullptr || motion == nullptr || chain.model >= poses.size())
                    return refused(op + ": refusing: the selected key is on the row '" + identity.text() +
                                   "', and this frame carries no pose of that chain's model; nothing was written");
                IkValuePlace place;
                place.in_a_bone = chain.ik_chain.goal_home == IkGoalKind::kBone;
                place.name = chain.ik_chain.goal;
                place.capture_bone = chain.ik_chain.capture_bone;
                place.rest = chain.ik_chain.goal_rest;
                Vec3 world;
                if (!ik_value_world(0, *asset, *motion, poses[chain.model], at, GestureOverride{}, place, &world))
                    return refused(op + ": refusing: the goal of the chain '" + chain.ik_chain.name +
                                   "' cannot be read on this frame; nothing was written");
                Numbers numbers;
                numbers.value = {world.x, world.y, world.z, 0.0};
                numbers.count = 3;
                put_param(key, chain_op, "goal", numbers);
                held = place.in_a_bone && view.candidate().at(asset->skeleton.find(place.name)) != nullptr;
            }
            AnswerWith<EditData> written = ik_key_written(key, OperatorData{}, landing, view, history);
            if (!written.ok)
                return refused(written.error);
            changed = changed || written.edit().identity() != landing.identity();
            rows.push_back(RowWritten{chain.is_switch ? "ik_switch" : "ik_goal", chain.ik_chain.name, at, held});
            landing = std::move(written.edit());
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
    const auto refused = [&](const std::string &why) { return a_refusal(edit, why); };
    const std::vector<session::SelectedKey> selected = view.selection().keys.keys.to_a_sequence();
    if (selected.empty())
        return refused("delete_key: refusing: NO KEY IS SELECTED - keys are selected by clicking their diamonds in the"
                       " time view, and only the keys that are selected would be deleted (never a whole bone); nothing"
                       " was done");

    //   Every cell is judged before the first key is written: a set with one cell this layer cannot delete refuses as a
    //   whole, so a call never leaves half of its answer behind.
    struct PlannedKey {
        session::SelectedKey key;
        values::RowIdentity identity;
        std::size_t model = 0;
        std::string name;
        enum class Writer {
            Bone,
            Morph,
            Camera,
            ChainGoalBone,
            ChainGoalController,
            ChainSwitch
        } writer = Writer::Bone;
        ChainRow chain;
    };
    std::vector<PlannedKey> plan;
    for (const session::SelectedKey &one : selected) {
        PlannedKey planned;
        planned.key = one;
        if (!values::parse_row_identity(one.row, &planned.identity))
            return refused("delete_key: refusing: the selected key names the row '" + one.row +
                           "', which is not a row identity any more; nothing was done");
        const std::string asked = planned.identity.text();
        if (planned.identity.kind == values::RowKind::Camera) {
            if (camera_keys_at(edit, one.frame) == 0)
                return refused("delete_key: refusing: the selected key (row '" + asked + "', frame " +
                               std::to_string(one.frame) +
                               ") is not in this session any more (the motion changed under"
                               " it); nothing was done");
            planned.writer = PlannedKey::Writer::Camera;
            plan.push_back(std::move(planned));
            continue;
        }
        if (planned.identity.kind == values::RowKind::IkGoal || planned.identity.kind == values::RowKind::IkSwitch) {
            planned.chain = chain_row_of(edit, planned.identity);
            if (!planned.chain.ok)
                return refused("delete_key: refusing: the selected key is on the row '" + asked +
                               "': " + planned.chain.problem + "; nothing was done");
            planned.model = planned.chain.model;
            const ModelAsset *asset = asset_of(edit, planned.model);
            const MotionValue *motion = edit.motion_of(planned.model);
            if (asset == nullptr || motion == nullptr)
                return refused("delete_key: refusing: the selected key (row '" + asked +
                               "') names a model with no skeleton or no action this scene can reach; nothing was"
                               " done");
            if (planned.chain.is_switch) {
                planned.writer = PlannedKey::Writer::ChainSwitch;
                const IkTrackValue *track = ik_track_named(*motion, planned.chain.ik_chain.switch_bone);
                if (track == nullptr || track->keyframes.count_at(one.frame) == 0)
                    return refused("delete_key: refusing: the selected key (row '" + asked + "', frame " +
                                   std::to_string(one.frame) +
                                   ") is not in this session any more (the motion changed under it); nothing was done");
            } else if (planned.chain.ik_chain.goal_home == IkGoalKind::kBone) {
                planned.writer = PlannedKey::Writer::ChainGoalBone;
                const BoneTrackValue *track = bone_track_named(*motion, planned.chain.ik_chain.goal);
                if (track == nullptr || track->keyframes.count_at(one.frame) == 0)
                    return refused("delete_key: refusing: the selected key (row '" + asked + "', frame " +
                                   std::to_string(one.frame) +
                                   ") is not in this session any more (the motion changed under it); nothing was done");
            } else {
                planned.writer = PlannedKey::Writer::ChainGoalController;
                const ControllerTrackValue *track = find_controller_track(*motion, planned.chain.ik_chain.goal);
                if (track == nullptr || track->keyframes.count_at(one.frame) == 0)
                    return refused("delete_key: refusing: the selected key (row '" + asked + "', frame " +
                                   std::to_string(one.frame) +
                                   ") is not in this session any more (the motion changed under it); nothing was done");
            }
            plan.push_back(std::move(planned));
            continue;
        }
        if (planned.identity.kind != values::RowKind::Bone && planned.identity.kind != values::RowKind::Morph)
            return refused("delete_key: refusing: the selected key is on the row '" + asked +
                           "', and this layer deletes bone keys, morph keys, the scene camera's key, and the keys of an"
                           " IK chain's two rows (its goal and its switch); a plain controller track's key has no"
                           " writer here, so nothing was done rather than deleting something else");
        planned.model = static_cast<std::size_t>(planned.identity.model);
        const ModelAsset *asset = asset_of(edit, planned.model);
        const MotionValue *motion = edit.motion_of(planned.model);
        if (asset == nullptr || motion == nullptr)
            return refused("delete_key: refusing: the selected key (row '" + asked +
                           "') names a model with no skeleton or no action this scene can reach; nothing was done");
        if (planned.identity.kind == values::RowKind::Morph) {
            if (planned.identity.index < 0 || static_cast<std::size_t>(planned.identity.index) >= asset->morphs.size())
                return refused("delete_key: refusing: the selected key names a morph of " +
                               model_cell(edit, asset, planned.model) +
                               ", and this action carries no such morph any more; nothing was done");
            planned.name = asset->morphs[static_cast<std::size_t>(planned.identity.index)].name;
            planned.writer = PlannedKey::Writer::Morph;
            const MorphTrackValue *track = morph_track_named(*motion, planned.name);
            if (track == nullptr || track->keyframes.count_at(one.frame) == 0)
                return refused("delete_key: refusing: the selected key (row '" + asked + "', frame " +
                               std::to_string(one.frame) +
                               ") is not in this session any more (the motion changed under it); nothing was done");
        } else {
            if (planned.identity.index < 0 ||
                static_cast<std::size_t>(planned.identity.index) >= asset->skeleton.bones.size())
                return refused("delete_key: refusing: the selected key names a bone of " +
                               model_cell(edit, asset, planned.model) +
                               ", and this model carries no such bone any more; nothing was done");
            planned.name = asset->skeleton.bones[static_cast<std::size_t>(planned.identity.index)].name;
            planned.writer = PlannedKey::Writer::Bone;
            const BoneTrackValue *track = bone_track_named(*motion, planned.name);
            if (track == nullptr || track->keyframes.count_at(one.frame) == 0)
                return refused("delete_key: refusing: the selected key (row '" + asked + "', frame " +
                               std::to_string(one.frame) +
                               ") is not in this session any more (the motion changed under it); nothing was done");
        }
        plan.push_back(std::move(planned));
    }

    EditData landing = edit;
    std::vector<RowWritten> rows;
    for (const PlannedKey &one : plan) {
        const std::string where = "row '" + one.identity.text() + "', frame " + std::to_string(one.key.frame);
        if (one.writer == PlannedKey::Writer::Camera) {
            CameraKeyWrite write;
            write.frame = one.key.frame;
            write.has_key = false;
            WrittenEdit written = a_camera_key_written(landing, write);
            if (!written.landed())
                return refused("delete_key: refusing: the write door did not delete the key (" + where +
                               "): " + written.problem + "; nothing was written");
            landing = std::move(written.value);
            rows.push_back(RowWritten{"camera", std::string(), one.key.frame, false});
            continue;
        }
        if (one.writer == PlannedKey::Writer::Morph) {
            EditData taken;
            const std::string problem = morph_key_taken_away(landing, one.model, one.name, one.key.frame, &taken);
            if (!problem.empty())
                return refused("delete_key: refusing: the write door did not delete the key (" + where +
                               "): " + problem + "; nothing was written");
            landing = std::move(taken);
            rows.push_back(RowWritten{"morph", one.name, one.key.frame, false});
            continue;
        }
        if (one.writer == PlannedKey::Writer::ChainSwitch) {
            IkSwitchWrite write;
            write.model = one.model;
            write.bone = one.chain.ik_chain.switch_bone;
            write.frame = one.key.frame;
            write.has_key = false;
            WrittenEdit written = an_ik_switch_written(landing, write);
            if (!written.landed())
                return refused("delete_key: refusing: the write door did not delete the switch record (" + where +
                               "): " + written.problem + "; nothing was written");
            landing = std::move(written.value);
            rows.push_back(RowWritten{"ik_switch", one.chain.ik_chain.name, one.key.frame, false});
            continue;
        }
        if (one.writer == PlannedKey::Writer::ChainGoalController) {
            const MotionValue *now_motion = landing.motion_of(one.model);
            const ControllerTrackValue *track =
                now_motion != nullptr ? find_controller_track(*now_motion, one.chain.ik_chain.goal) : nullptr;
            if (track == nullptr || track->keyframes.find(one.key.frame) == nullptr)
                return refused("delete_key: refusing: the selected key (" + where +
                               ") is not in this session any more (the motion changed under it); nothing was done");
            ControllerKeyWrite write;
            write.model = one.model;
            write.name = one.chain.ik_chain.goal;
            write.has_track = true;
            write.parent_bone = track->parent_bone;
            write.rest = track->rest;
            write.frame = one.key.frame;
            write.has_key = false;
            WrittenEdit written = a_controller_key_written(landing, write);
            if (!written.landed())
                return refused("delete_key: refusing: the write door did not delete the key (" + where +
                               "): " + written.problem + "; nothing was written");
            landing = std::move(written.value);
            rows.push_back(RowWritten{"ik_goal", one.chain.ik_chain.name, one.key.frame, false});
            continue;
        }
        ModelCells cells;
        cells.index = one.model;
        cells.model = landing.model_at(one.model);
        cells.motion = landing.motion_of(one.model);
        cells.asset = asset_of(landing, one.model);
        if (cells.model == nullptr || cells.motion == nullptr || cells.asset == nullptr)
            return refused("delete_key: refusing: the selected key (" + where +
                           ") names a model with no skeleton or no action this scene can reach; nothing was done");
        BoneKeyOutcome outcome =
            bone_key_written(landing, cells, op, BoneKeyEditKind::Delete,
                             one.writer == PlannedKey::Writer::ChainGoalBone ? one.chain.ik_chain.goal : one.name,
                             one.key.frame, false, Vec3{}, false, Vec4{});
        if (!outcome.ok)
            return refused(outcome.refusal);
        landing = std::move(*outcome.value);
        const bool a_chain_goal = one.writer == PlannedKey::Writer::ChainGoalBone;
        rows.push_back(RowWritten{a_chain_goal ? "ik_goal" : "bone", a_chain_goal ? one.chain.ik_chain.name : one.name,
                                  one.key.frame, false});
    }
    write_deleted_rows_data(data, rows);
    return an_answer(std::move(landing));
}
//   ---- one curve of one key that already exists ----------------------------------------------------------------
AnswerWith<EditData> key_curve_rewritten(const Params &params, OperatorData data, const EditData &edit,
                                         const session::View &view, const session::EditStack &) {
    const std::string op = "set_key_curve";
    const std::string bone{param_text(params, "bone")};
    if (bone.empty() || bone == "None")
        return a_refusal(edit, "set_key_curve: refusing: it has to name the bone whose key is rewritten -- a curve"
                               " belongs to one bone's own key, and an unnamed write would have no target; nothing was"
                               " done");
    const std::string channel_name{param_text(params, "channel")};
    BoneCurveChannel channel = BoneCurveChannel::TranslationX;
    if (!bone_curve_channel_from_name(channel_name, &channel))
        return a_refusal(edit, "set_key_curve: refusing: '" + channel_name + "' is not one of the four channels (" +
                                   std::string(kBoneCurveChannelNames) +
                                   ") - one channel one curve, and a key has no fifth one; nothing was done");
    const NumbersView curve = param_numbers(params, "curve");
    std::uint8_t values[4] = {0, 0, 0, 0};
    for (std::size_t i = 0; i < 4; i++) {
        const double number = curve[i];
        if (number < 0.0 || number > 255.0 || number != static_cast<double>(static_cast<long long>(number)))
            return a_refusal(edit, "set_key_curve: refusing: the curve's numbers are whole numbers in 0..255 (the VMD"
                                   " format's quantisation), and " +
                                       io::number_text(number) + " is not one of them; nothing was done");
        values[i] = static_cast<std::uint8_t>(number);
    }
    const InterpolationCurve wanted{values[0], values[1], values[2], values[3]};
    const long long frame = param_integer(params, "frame");
    ModelCells cells;
    std::string why;
    if (!model_of_this_call(params, edit, view, &cells, &why))
        return a_refusal(edit, model_refused(op, why));
    const BoneIndex index = cells.asset->skeleton.find(bone);
    if (index < 0)
        return a_refusal(edit, op + ": refusing: bone '" + bone + "' is not in model '" + cells.asset->name + "' (" +
                                   std::to_string(cells.asset->skeleton.bones.size()) +
                                   " bone(s)); a curve belongs to one of that bone's own keys and VMD tracks are"
                                   " matched by name -- nothing was written");
    if (frame < 0)
        return a_refusal(edit, op + ": refusing: frame " + std::to_string(frame) +
                                   " is negative: the timeline has no position below zero, so no key stands there --"
                                   " nothing was written");
    const BoneTrackValue *track = bone_track_named(*cells.motion, bone);
    const std::size_t at = track != nullptr ? track->keyframes.count_at(static_cast<FrameIndex>(frame)) : 0;
    if (at >= 2)
        return a_refusal(edit, op + ": refusing: bone '" + bone + "' has " + std::to_string(at) + " records at frame " +
                                   std::to_string(frame) +
                                   ". The key at this frame is AMBIGUOUS (the sampler takes the frame's first record in"
                                   " canonical order), so this operator refuses instead of picking for you -- nothing"
                                   " was written");
    if (at == 0) {
        const std::string keys =
            track == nullptr ? std::string("this track carries no key at all") : key_frames_text(track->keyframes);
        return a_refusal(edit, op + ": refusing: bone '" + bone + "' has no key at frame " + std::to_string(frame) +
                                   " (" + keys +
                                   "). A curve lives ON a key, and this operator never creates one (motion_set_key"
                                   " does that) -- nothing was written");
    }
    BoneKeyframe key = *track->keyframes.find(static_cast<FrameIndex>(frame));
    InterpolationCurve &slot = *curve_slot(key, channel);
    if (same_curve(slot, wanted))
        return a_refusal(edit, op + ": refusing: channel " + channel_name + " of bone '" + bone + "' frame " +
                                   std::to_string(frame) + " already carries exactly these four numbers (" +
                                   curve_text(wanted) +
                                   "): a curve write that changes nothing is refused whole -- it is no step of its"
                                   " own, so nothing was written and the undo stack did not grow");
    const bool had_raw_block = !key.raw_interpolation.empty();
    slot = wanted;
    key.raw_interpolation.clear();
    BoneKeyWrite write;
    write.model = cells.index;
    write.bone = bone;
    write.frame = static_cast<FrameIndex>(frame);
    write.has_key = true;
    write.key = key;
    WrittenEdit written = a_bone_key_written(edit, write);
    if (!written.landed())
        return a_refusal(edit, op + ": refusing: " + written.problem + "; nothing was written");
    write_curve_data(data, bone, static_cast<FrameIndex>(frame), channel_name, wanted, had_raw_block);
    return an_answer(std::move(written));
}

using BoneKeySetWriter = decltype(&bone_key_set);
using BoneKeyDeleteWriter = decltype(&bone_key_deleted);
using PoseWriter = decltype(&pose_pinned);
using KeyDeleteWriter = decltype(&selected_key_deleted);
using CurveWriter = decltype(&key_curve_rewritten);
static_assert(writes_of_implementation<BoneKeySetWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<BoneKeyDeleteWriter> == Writes{true, false, false});
//   The one bone-key writer whose face carries the view too: the Return lands the keys and drops the candidate it read.
static_assert(writes_of_implementation<PoseWriter> == Writes{true, true, false});
//   The delete door writes the edit data and nothing else: a deleted key leaves the view's key set where it was.
static_assert(writes_of_implementation<KeyDeleteWriter> == Writes{true, false, false});
static_assert(writes_of_implementation<CurveWriter> == Writes{true, false, false});
static_assert(!touches_state_of_implementation<BoneKeySetWriter>);
static_assert(!touches_state_of_implementation<BoneKeyDeleteWriter>);
static_assert(!touches_state_of_implementation<PoseWriter>);
static_assert(!touches_state_of_implementation<KeyDeleteWriter>);
static_assert(!touches_state_of_implementation<CurveWriter>);
}
}
