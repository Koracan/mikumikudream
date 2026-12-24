module;

#include "core/env.h"
#include <algorithm>
#include <numeric>
#include <string>
#include <utility>
#include <cstdint>
#include <cstddef>
#include <vector>
#include "core/evaluation_model_sources.h"
#include <memory>
#include "core/gesture_override.h"
#include "core/pose_set.h"
#include <iterator>
#include <string_view>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include "core/curve_eval.h"
#include "core/camera.h"
#include "core/physics_stepper.h"

module mmdm.eval;

import mmdm.types;
import mmdm.math;
import mmdm.cpu_render;
import mmdm.motion;

namespace mmdm {
namespace {

//   The batch a door that names no models runs on: every row of the caller's table, in model order.
SkeletonEvaluator::ModelBatch every_model_of(std::size_t count) {
    SkeletonEvaluator::ModelBatch batch(count);
    std::iota(batch.begin(), batch.end(), std::size_t{0});
    return batch;
}

bool this_beat_skins(SkeletonEvaluator::SkinTheModels skin, std::size_t named, std::size_t index) {
    if (skin == SkeletonEvaluator::SkinTheModels::EveryModel)
        return true;
    if (skin == SkeletonEvaluator::SkinTheModels::TheOneThisCallNames)
        return index == named;
    return false;
}

}

//   The state one evaluation leaves behind: one slot per model, each the runtime built for that model. The
//   trip after the physics write-back runs on it, so each slot records which model it belongs to.
struct SkeletonEvaluator::Resident {
    std::vector<Slot> slots;

    void clear() { slots.clear(); }

    void resize(std::size_t count) { slots.resize(count); }

    //   The slot of a model whose state is gone: the sampler it sampled through was replaced.
    void drop(std::size_t index) {
        if (index < slots.size())
            slots[index] = Slot{};
    }

    bool all_hold(const std::vector<EvaluationModelSource> &models, const PoseSet &poses) const {
        if (slots.size() != models.size() || poses.size() < models.size())
            return false;
        for (std::size_t i = 0; i < models.size(); i++) {
            if (!slots[i].holds(models[i], poses.at(i)))
                return false;
        }
        return true;
    }
};

SkeletonEvaluator::SkeletonEvaluator()
    : resident_(std::make_unique<Resident>()),
      workers_(std::make_unique<ModelWorkers>(model_threads_from_environment())) {}

SkeletonEvaluator::~SkeletonEvaluator() = default;

void SkeletonEvaluator::set_start_frame(FrameIndex frame) {
    start_frame_ = frame < 0 ? 0 : frame;
    start_frame_explicit_ = true;
}

FrameIndex SkeletonEvaluator::resolve_start_frame(FrameIndex frame) {
    if (start_frame_ == kStartFrameAuto || (!start_frame_explicit_ && frame < start_frame_)) {
        start_frame_ = frame;
    }
    return start_frame_;
}

void SkeletonEvaluator::add_warning(const std::string &code, const std::string &message) {
    for (const EvalWarning &existing : warnings_) {
        if (existing.code == code)
            return;
    }
    warnings_.push_back(EvalWarning{code, message});
}

MotionSampler &SkeletonEvaluator::sampler_for(std::size_t model_index, const EvaluationModelSource &source) {
    if (model_index >= samplers_.size())
        samplers_.resize(model_index + 1);
    std::unique_ptr<SamplerCache> &slot = samplers_[model_index];
    if (slot == nullptr || !slot->matches(source)) {
        //   The state that was left behind samples through that cache, and a new cache is a new sampler: THAT
        //   model's state is dropped with the sampler it points at (the other models keep theirs), and it is
        //   dropped before the cache it points at goes away.
        resident_->drop(model_index);
        slot = std::make_unique<SamplerCache>(source);
        usage_of(model_index).sampler_builds++;
    }
    return slot->sampler;
}

void SkeletonEvaluator::reserve_per_model_rows(std::size_t models) {
    if (samplers_.size() < models)
        samplers_.resize(models);
    if (skin_scratch_.size() < models)
        skin_scratch_.resize(models);
    if (kept_skin_.size() < models)
        kept_skin_.resize(models);
    if (model_usage_.size() < models)
        model_usage_.resize(models);
}

//   The models' warning lines merged into the evaluator's own list: the batch's order, one line per code. A
//   door that names every model in model order makes the smaller model index win, so a beat's sequence is a
//   function of the scene and not of which worker finished first.
void SkeletonEvaluator::merge_warnings(const ModelBatch &batch) {
    std::vector<Slot> &slots = resident_->slots;
    for (std::size_t at : batch) {
        if (at >= slots.size())
            continue;
        Slot &slot = slots[at];
        if (slot.runtime == nullptr)
            continue;
        for (const EvalWarning &warning : slot.runtime->warnings) {
            bool known = false;
            for (const EvalWarning &existing : warnings_) {
                if (existing.code == warning.code) {
                    known = true;
                    break;
                }
            }
            if (!known)
                warnings_.push_back(warning);
        }
        slot.runtime->warnings.clear();
    }
}

//   The state a trip runs on: one slot per model, each kept while it is still the state of THAT model and that
//   motion, and built only when that model's identity moved. Building one slot is the whole per-bone pass (the
//   parent chain with its loop walk, the draw order, the IK chains), so a beat that keeps a slot pays none of
//   that for it. A beat that keeps every slot wakes no worker at all.
void SkeletonEvaluator::keep_state(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                   const ModelBatch &batch) {
    reserve_per_model_rows(models.size());
    poses.resize(models.size());
    resident_->resize(models.size());
    //   The sampler of every model of the batch is asked about serially: rebinding one drops THAT model's state,
    //   and that answer decides which slots the round below has to build. A model the batch does not name keeps
    //   the sampler it has: it is bound when the round that names it runs.
    for (std::size_t index : batch) {
        if (index < models.size())
            sampler_for(index, models[index]);
    }
    std::vector<std::size_t> rebuild;
    for (std::size_t index : batch) {
        if (index < resident_->slots.size() && !resident_->slots[index].holds(models[index], poses.at(index)))
            rebuild.push_back(index);
    }
    //   A state this batch keeps reads this frame's bindings as one it builds does.
    stamp_bindings(batch);
    workers_->run(rebuild.size(), [this, &models, &poses, &rebuild](std::size_t at) {
        const std::size_t index = rebuild[at];
        Slot &slot = resident_->slots[index];
        slot.runtime =
            std::make_unique<Runtime>(index, *models[index].asset, poses.at(index), samplers_[index]->sampler);
        slot.runtime->hold_bindings(bindings_, resident_->slots);
        slot.asset = models[index].asset;
        slot.pose = &poses.at(index);
        slot.bone_count = models[index].asset->skeleton.bones.size();
        usage_of(index).runtime_builds++;
    });
    merge_warnings(batch);
}

//   This frame's bindings, read once per door call. A plan that already is this table's and this frame's is kept, so the
//   passes of one frame read one answer and a state holding that plan keeps the pointers it was stamped with.
void SkeletonEvaluator::hold_the_plan(const std::vector<EvaluationModelSource> &models, FrameIndex frame) {
    if (!bindings_.holds(models, frame))
        bindings_.plan(models, frame);
}

void SkeletonEvaluator::stamp_bindings(const ModelBatch &batch) {
    for (const std::size_t index : batch) {
        if (index < resident_->slots.size() && resident_->slots[index].runtime != nullptr)
            resident_->slots[index].runtime->hold_bindings(bindings_, resident_->slots);
    }
}

//   The bones the batch names that hang on another model follow it inside the pose the controller half wrote: a bone
//   below one of them keeps its local and follows, and a bone the write-back wrote stands where the world put it.
bool SkeletonEvaluator::settle_hanging_in_the_pose(const ModelBatch &batch) {
    bool anything_moved = false;
    for (const std::size_t index : batch) {
        if (index >= resident_->slots.size() || index >= results_.size())
            continue;
        Slot &slot = resident_->slots[index];
        if (slot.runtime == nullptr)
            continue;
        if (!slot.runtime->settle_the_pose(results_, results_[index].bones))
            continue;
        anything_moved = true;
        note_pose_half_wrote(index);
    }
    return anything_moved;
}

//   One beat's frame per model, and the skin pass on the tail of the same round: the two halves that used to
//   be woken apart share one round here, so a beat that wants both pays for two rounds (the FK pass, and the
//   trip the physics write-back leaves behind) and never for one round per model. The round is run once per layer of
//   this frame's bindings, because a layer reads the world the layers before it wrote back.
void SkeletonEvaluator::run_physics_trip(const std::vector<EvaluationModelSource> &models, const PoseSet &poses,
                                         const ModelBatch &batch, FrameIndex frame, SkinTheModels which_models,
                                         std::size_t skin_model) {
    std::vector<Slot> &slots = resident_->slots;
    if (results_.size() != slots.size()) {
        results_.resize(slots.size());
        //   A row the table did not have before is nobody's pose: every row is marked, not just the ones this
        //   trip runs, so that a frame running its models in batches rebuilds each of them once.
        rows_to_rebuild_.assign(slots.size(), 1);
    }
    hold_the_plan(models, frame);
    stamp_bindings(batch);
    bindings_.rounds_of(batch, &rounds_);
    for (const ModelBatch &round : rounds_) {
        workers_->run(round.size(), [this, &slots, &round](std::size_t at) {
            const std::size_t index = round[at];
            if (index >= slots.size() || slots[index].runtime == nullptr)
                return;
            Slot &slot = slots[index];
            ModelUsage &usage = usage_of(index);
            long long wrote = slot.runtime->apply_physics_pose();
            wrote += slot.runtime->evaluate_pass(true);
            usage.world_matrix_updates += wrote;
            usage.after_physics_world_matrix_updates += wrote;
        });
        //   The bones that hang follow the bone they hang on in one walk of this frame's bone order, and that walk is a
        //   round's own: a bone that hangs may be the bone another model of this same round hangs on.
        for (const std::size_t index : round) {
            if (index >= slots.size() || slots[index].runtime == nullptr)
                continue;
            const long long wrote = slots[index].runtime->settle_hanging_bones();
            usage_of(index).world_matrix_updates += wrote;
            usage_of(index).after_physics_world_matrix_updates += wrote;
        }
        //   What each model hands over, and its skin, read once every world of the round stands.
        workers_->run(round.size(), [this, &models, &poses, &slots, &round, which_models, skin_model](std::size_t at) {
            const std::size_t index = round[at];
            if (index >= slots.size() || slots[index].runtime == nullptr)
                return;
            const bool everything_is_new = rows_to_rebuild_[index] != 0;
            rows_to_rebuild_[index] = 0;
            collect_one(index, slots[index], models[index], &results_[index], true, everything_is_new, nullptr);
            if (this_beat_skins(which_models, skin_model, index))
                skin(models, poses, index);
        });
        merge_warnings(round);
    }
}

void SkeletonEvaluator::run_fk_pass(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame,
                                    const GestureOverride &candidate, const ModelBatch &batch) {
    bool capture_bind = bind_origins_.size() != models.size();
    if (!capture_bind) {
        for (std::size_t i = 0; i < models.size() && !capture_bind; i++) {
            if (bind_origins_[i].size() != models[i].asset->skeleton.bones.size())
                capture_bind = true;
        }
    }
    if (capture_bind) {
        bind_origins_.assign(models.size(), {});
        bind_worlds_.assign(models.size(), {});
        for (std::size_t i = 0; i < models.size(); i++) {
            bind_origins_[i].reserve(models[i].asset->skeleton.bones.size());
            for (const Bone &bone : models[i].asset->skeleton.bones)
                bind_origins_[i].push_back(bone.origin);
            bind_worlds_[i] = bind_world_matrices(bind_origins_[i]);
        }
    }

    //   One round per layer of this frame's bindings: a model that hangs on another reads that one's world, and inside a
    //   layer the models are independent again, so the work is still one round. A table that hangs nothing is one layer.
    hold_the_plan(models, frame);
    bindings_.rounds_of(batch, &rounds_);
    const bool across_models = bindings_.hangs_across_models();
    for (const ModelBatch &round : rounds_) {
        keep_state(models, poses, round);
        if (across_models)
            continue;
        run_fk_round(models, frame, candidate, round);
        publish_poses(round, frame);
    }
    if (across_models) {
        run_fk_pass_in_the_order(models, frame, candidate, batch);
        publish_poses(batch, frame);
    }
    resolve_start_frame(frame);
}

void SkeletonEvaluator::run_fk_pass_in_the_order(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
                                                 const GestureOverride &candidate, const ModelBatch &batch) {
    std::vector<Slot> &slots = resident_->slots;
    before_write_back_.resize(slots.size());
    const auto stands_in_the_batch = [&batch, &slots](std::size_t model) {
        return model < slots.size() && slots[model].runtime != nullptr &&
               std::find(batch.begin(), batch.end(), model) != batch.end();
    };
    //   The frame sampled into each model, and that model's own locals: one job per model, because neither reads a world.
    workers_->run(batch.size(), [this, &models, &slots, &batch, frame, &candidate](std::size_t at) {
        const std::size_t index = batch[at];
        if (index >= slots.size() || slots[index].runtime == nullptr)
            return;
        slots[index].runtime->prepare_frame(frame, candidate, models[index].model_identity);
        slots[index].runtime->world_writes = 0;
    });
    //   The worlds of the batch in this frame's bone order: the append a bone eats, its local, its world.
    for (const BindingChain::BonePlace &place : bindings_.order()) {
        if (!stands_in_the_batch(place.model))
            continue;
        slots[place.model].runtime->visit_a_bone(place.bone);
    }
    //   The chains, in the same order, and the bones that stand on what they turned are marked for the walk below.
    std::vector<char> moved(bindings_.order().size(), 0);
    for (const BindingChain::BonePlace &place : bindings_.order()) {
        if (!stands_in_the_batch(place.model))
            continue;
        const std::vector<BoneIndex> *turned = slots[place.model].runtime->solve_the_ik_of(place.bone);
        if (turned == nullptr)
            continue;
        for (const BoneIndex bone : *turned) {
            const std::size_t at = bindings_.position_of(place.model, bone);
            if (at < moved.size())
                moved[at] = 1;
        }
    }
    for (std::size_t at = 0; at < bindings_.order().size(); at++) {
        const BindingChain::BonePlace &place = bindings_.order()[at];
        if (!stands_in_the_batch(place.model) || moved[at] != 0)
            continue;
        const BindingChain::BonePlace above = bindings_.provider_of(place.model, place.bone);
        if (above.bone < 0)
            continue;
        const std::size_t provider = bindings_.position_of(above.model, above.bone);
        if (provider >= moved.size() || moved[provider] == 0)
            continue;
        slots[place.model].runtime->write_one_world(place.bone);
        moved[at] = 1;
    }
    //   What each model hands over: the pose this walk produced, and what it cost.
    workers_->run(batch.size(), [this, &models, &slots, &batch, &candidate](std::size_t at) {
        const std::size_t index = batch[at];
        if (index >= slots.size() || slots[index].runtime == nullptr)
            return;
        Slot &slot = slots[index];
        slot.runtime->finish_the_fk_pass();
        slot.runtime->fk_pass_built_this_state = true;
        slot.runtime->gesture_is_in_this_state = gesture_reaches_fk_pass(candidate, models[index].model_identity);
        ModelUsage &usage = usage_of(index);
        usage.fk_passes++;
        usage.world_matrix_updates += slot.runtime->world_writes;
        slot.runtime->world_writes = 0;
        collect_one(index, slot, models[index], &before_write_back_[index], false, false, nullptr);
    });
    merge_warnings(batch);
}

void SkeletonEvaluator::run_fk_round(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
                                     const GestureOverride &candidate, const ModelBatch &batch) {
    std::vector<Slot> &slots = resident_->slots;
    before_write_back_.resize(slots.size());
    workers_->run(batch.size(), [this, &models, &slots, &batch, frame, &candidate](std::size_t at) {
        const std::size_t index = batch[at];
        if (index >= slots.size())
            return;
        fk_pass_of(slots[index], index, models[index], frame, candidate, &before_write_back_[index], usage_of(index));
    });
}

void SkeletonEvaluator::publish_poses(const ModelBatch &batch, FrameIndex frame) {
    std::vector<Slot> &slots = resident_->slots;
    for (std::size_t index : batch) {
        if (index < slots.size() && slots[index].runtime != nullptr)
            slots[index].runtime->publish_pose(frame);
    }
}

void SkeletonEvaluator::evaluate(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame,
                                 const GestureOverride &candidate, SkinTheModels which_models, std::size_t skin_model) {
    const ModelBatch every_model = every_model_of(models.size());
    run_fk_pass(models, poses, frame, candidate, every_model);
    run_physics_trip(models, poses, every_model, frame, which_models, skin_model);
    solve_controller_half(models, poses, frame, candidate);
}

//   Evaluation done, skinning not yet: the chains this model's plan names are solved on this frame's pose, and the rows
//   that wrote go into the pose table's channel, which is the pose the world places its bodies on and writes back into.
//   A chain the skeleton derives carries no controller constraint, so it has nothing to solve here: the FK pass has
//   already solved it.
void SkeletonEvaluator::solve_controller_half(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                              FrameIndex frame, const GestureOverride &candidate) {
    solve_controller_half(models, poses, frame, candidate, every_model_of(models.size()));
}

IkTrialSolve SkeletonEvaluator::trial_solve_chain(std::size_t model_index, BoneIndex ik_bone, const Vec3 &goal) {
    IkTrialSolve out;
    if (model_index >= resident_->slots.size() || resident_->slots[model_index].runtime == nullptr) {
        out.problem = "this evaluator holds no pose of that model";
        return out;
    }
    Runtime &runtime = *resident_->slots[model_index].runtime;
    if (ik_bone < 0 || static_cast<std::size_t>(ik_bone) >= runtime.state.size()) {
        out.problem = "that model carries no such bone";
        return out;
    }
    std::size_t at = runtime.ik_chains.size();
    for (std::size_t candidate = 0; candidate < runtime.ik_chains.size(); candidate++) {
        if (runtime.ik_chains[candidate].ik_bone == ik_bone) {
            at = candidate;
            break;
        }
    }
    if (at == runtime.ik_chains.size()) {
        out.problem = "this model's own PMX IK carries no chain on that bone";
        return out;
    }
    const auto &chain = runtime.ik_chains[at];
    const bool was_on = runtime.sampled.ik.enabled[static_cast<std::size_t>(ik_bone)] != 0;
    if (!runtime.solve_one_chain(chain, &goal, &out))
        out.problem = "that chain has no link or no iteration to solve with";
    //   The chain goes back the way this frame left it: the frame's own solve run again answers the same bytes, and a chain
    //   this frame does not solve is put back on the pose its own keys give it.
    if (was_on)
        runtime.solve_ik_for(ik_bone);
    else
        runtime.the_pose_a_chain_starts_from(chain);
    return out;
}

void SkeletonEvaluator::solve_controller_half(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                              FrameIndex frame, const GestureOverride &candidate,
                                              const ModelBatch &batch) {
    ik_half_runs_ += 1;
    ik_half_rows_.resize(models.size());
    std::vector<Slot> &slots = resident_->slots;
    hold_the_plan(models, frame);
    stamp_bindings(batch);
    bindings_.rounds_of(batch, &rounds_);
    bool pose_moved = false;
    for (std::size_t at = 0; at < rounds_.size(); at++) {
        for (std::size_t index : rounds_[at]) {
            if (index >= slots.size() || index >= models.size())
                continue;
            //   A model this frame solves nothing for contributes nothing to the fold: the row it carried last time
            //   goes first, so a chain that stopped being solved does not answer for the ones still running.
            ik_half_rows_[index] = IkApplyReadings{};
            Slot &slot = slots[index];
            if (slot.runtime == nullptr || !slot.runtime->chains_planned || slot.runtime->half_constraints.empty())
                continue;
            const ModelAsset *asset = models[index].asset;
            const MotionValue *motion = models[index].motion;
            if (asset == nullptr || motion == nullptr || index >= results_.size())
                continue;
            //   A controller that hangs on a bone of another model stands there while this half solves: the chain it names
            //   pulls to that model's bone, and the layer it hangs on answered before this one runs.
            const HangingWorld hanging{&results_, &bindings_, index};
            IkApplyReadings one = apply_controller_ik(slot.runtime->half_constraints, models[index].model_identity,
                                                      *asset, *motion, slot.runtime->half_controllers, frame, candidate,
                                                      results_[index], sampler_of_beat(index), &hanging);
            if (!one.ran)
                continue;
            if (one.solved != 0) {
                pose_moved = true;
                note_pose_half_wrote(index);
            }
            ik_half_rows_[index] = std::move(one);
        }
        //   Every layer after this one is placed on what this one answered, before its own half reads a chain goal there.
        for (std::size_t after = at + 1; after < rounds_.size(); after++) {
            if (settle_hanging_in_the_pose(rounds_[after]))
                pose_moved = true;
        }
    }
    //   The last round has no layer after it: its own hanging bones are placed on the worlds every round left.
    for (const ModelBatch &round : rounds_) {
        if (settle_hanging_in_the_pose(round))
            pose_moved = true;
    }
    IkApplyReadings folded;
    for (const IkApplyReadings &row : ik_half_rows_) {
        if (row.ran)
            fold_ik_readings(row, &folded);
    }
    ik_half_ = std::move(folded);
    //   The channel is what the world reads, so a half that moved one model of this batch makes every row of the
    //   frame read again: a batch that ran on its own then leaves the table a call over every model leaves.
    if (pose_moved)
        publish_pose_world_reads(models, poses);
}

//   Which models cannot hand their pose over from the state the last evaluation left: the caller's own reasons
//   are in the list it passes, and these are the trip's own -- a state this pass did not build, a state that
//   still carries a physics pose, a candidate pose this pass reads or read, and a write-back of this beat.
bool SkeletonEvaluator::fk_pass_has_to_run(std::size_t index, const PoseSet &poses,
                                           const std::vector<EvaluationModelSource> &models,
                                           const GestureOverride &candidate) const {
    const Slot &slot = resident_->slots[index];
    if (slot.runtime == nullptr)
        return true;
    const Runtime &runtime = *slot.runtime;
    if (!runtime.fk_pass_built_this_state || runtime.carries_physics_pose())
        return true;
    if (runtime.gesture_is_in_this_state || gesture_reaches_fk_pass(candidate, models[index].model_identity))
        return true;
    return index < poses.size() && a_bone_of_this_model_was_written_back(poses.at(index));
}

void SkeletonEvaluator::republish_after_physics(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                                FrameIndex frame, const GestureOverride &candidate,
                                                const std::vector<char> &pose_moved, SkinTheModels which_models,
                                                std::size_t skin_model) {
    const ModelBatch every_model = every_model_of(models.size());
    hold_the_plan(models, frame);
    keep_state(models, poses, every_model);
    std::vector<Slot> &slots = resident_->slots;
    std::vector<std::size_t> recompute;
    for (std::size_t index = 0; index < slots.size(); index++) {
        const bool caller_says_so = index >= pose_moved.size() || pose_moved[index] != 0;
        if (caller_says_so || fk_pass_has_to_run(index, poses, models, candidate))
            recompute.push_back(index);
    }
    //   A frame whose bones stand on other models is walked in that one order here too: the models this call computes
    //   again are the ones a drag or a typed number moved, and their targets answer inside the same walk.
    if (bindings_.hangs_across_models()) {
        run_fk_pass_in_the_order(models, frame, candidate, recompute);
    } else {
        bindings_.rounds_of(recompute, &rounds_);
        for (const ModelBatch &round : rounds_)
            run_fk_round(models, frame, candidate, round);
    }
    run_physics_trip(models, poses, every_model, frame, which_models, skin_model);
}

//   同一帧的姿态又算了一遍，而世界读的是姿态通道：把这一趟显示的那一份写回去。刚体写回的那几行不改位置与
//   旋转（那是物理自己的答案），只把"属于哪一份姿态"换成这一趟 FK 的那一份 —— 下一趟的刚性增量才是"从世界被
//   摆过的那份姿态到现在"这一小段，而不是整段拖动。其余的行走这一趟显示的那一份（控制器那一半解完之后的）。
void SkeletonEvaluator::publish_pose_world_reads(const std::vector<EvaluationModelSource> &models, PoseSet &poses) {
    const auto same_position = [](const Vec3 &one, const Vec3 &other) {
        return one.x == other.x && one.y == other.y && one.z == other.z;
    };
    const auto same_rotation = [](const Vec4 &one, const Vec4 &other) {
        return one.x == other.x && one.y == other.y && one.z == other.z && one.w == other.w;
    };
    poses.resize(models.size());
    const std::size_t rows = results_.size() < models.size() ? results_.size() : models.size();
    for (std::size_t index = 0; index < rows; index++) {
        PoseChannel &channel = poses.at(index);
        const std::size_t bones = models[index].asset->skeleton.bones.size();
        if (!channel.aligned(bones) || results_[index].bones.size() != bones)
            continue;
        const std::vector<Runtime::ChannelPose> *belongs_to = nullptr;
        if (index < resident_->slots.size() && resident_->slots[index].runtime != nullptr &&
            resident_->slots[index].runtime->fk_pose_of_this_pass.size() == bones)
            belongs_to = &resident_->slots[index].runtime->fk_pose_of_this_pass;
        for (std::size_t bone = 0; bone < bones; bone++) {
            BonePoseSample &row = channel.bones[bone];
            if (belongs_to != nullptr) {
                const Runtime::ChannelPose &held = (*belongs_to)[bone];
                if (!same_position(row.belongs_to_position, held.position) ||
                    !same_rotation(row.belongs_to_rotation, held.rotation)) {
                    row.belongs_to_position = held.position;
                    row.belongs_to_rotation = held.rotation;
                }
            }
            if (row.physics_driven)
                continue;
            const Mat4 &shown = results_[index].bones[bone].world;
            const Vec3 position = world_position(shown);
            const Vec4 rotation = vec4_from_quat(quat_from_mat4(shown));
            if (same_position(row.position, position) && same_rotation(row.rotation, rotation))
                continue;
            row.position = position;
            row.rotation = rotation;
        }
    }
}

bool SkeletonEvaluator::republish_physics_pass(const std::vector<EvaluationModelSource> &models, PoseSet &poses,
                                               FrameIndex frame) {
    if (!resident_->all_hold(models, poses)) {
        add_warning("eval.physics_pass_without_state",
                    "the trip after the physics write-back has no state of this scene to run on (the last"
                    " evaluation was on another scene or on another set of models); nothing was republished");
        return false;
    }
    if (!samplers_hold(models)) {
        add_warning("eval.physics_pass_without_state",
                    "the motion this state was sampled from is not the motion of this scene any more (the"
                    " edit data moved); nothing was republished");
        return false;
    }
    run_physics_trip(models, poses, every_model_of(models.size()), frame);
    return true;
}

}
