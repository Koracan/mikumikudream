#pragma once

import mmdm.types;
import mmdm.math;
#include "core/evaluation_model_sources.h"
#include "core/gesture_override.h"
#include "core/model_asset.h"
#include "core/pose_set.h"
#include "cpu_render/material_segment.h"
#include "eval/binding_chain.h"
#include "eval/ik_chains.h"
#include "eval/ik_trial.h"
#include "eval/motion_sampler.h"
#include "eval/skeleton_evaluator.h"

#include <cstddef>
#include <memory>
#include <string>
#include <vector>

namespace mmdm {

Vec3 world_position(const Mat4 &m);
Vec4 vec4_from_quat(const Quat &q);
Quat quat_from_vec4(const Vec4 &v);

//   Declared before the runtime: a runtime reads the world of a bone another model's slot holds.
struct Slot;

struct Runtime {
    struct BoneState {
        Vec3 base_translate;
        Quat base_rotate;
        Vec3 anim_translate;
        Quat anim_rotate;
        Vec3 append_translate;
        Quat append_rotate;
        Quat ik_rotate;
        Vec3 prev_euler;
        Vec3 translate;
        Quat rotate;
        Mat4 local;
        Mat4 world;
        Mat4 fk_local;
        bool has_physics_world = false;
        Mat4 physics_world;
        Quat physics_rotate;
        bool physics_position = true;
        Mat4 physics_local;
    };

    struct IkChain {
        BoneIndex ik_bone = -1;
        BoneIndex effector = -1;
        const BoneIk *ik = nullptr;
        std::vector<BoneIndex> links;
        std::vector<std::size_t> link_limit;
        //   The bones this chain turns when it solves: the links and the effector, which is what a caller marks as written
        //   after the chain ran.
        std::vector<BoneIndex> turned;
    };

    const ModelAsset &asset;
    const Skeleton &skeleton;
    std::size_t model_index = 0;
    PoseChannel &pose;
    std::size_t bone_count = 0;
    std::vector<BoneIndex> parent;
    std::vector<BoneIndex> order;
    std::vector<char> is_ik_link;
    std::vector<char> is_ik_bone;
    std::vector<bool> after_physics;
    std::vector<IkChain> ik_chains;
    //   The chains a controller drives in this model: the constraints the controller half solves on every frame, and the
    //   controllers those constraints name. Both are a function of the skeleton alone, so they are planned once with the
    //   state and read on every frame after it.
    bool chains_planned = false;
    std::vector<IkConstraint> half_constraints;
    PlannedControllers half_controllers;
    std::vector<BoneState> state;
    //   这一趟 FK 算出来的那一份姿态，按姿态通道装它的那种形状（位置与四元数）留着：通道里的写回样本记着它
    //   是照着哪一份姿态算出来的，两者逐位相同就是"样本还是这一份姿态的"，否则物理骨按两者的刚性增量搬过来。
    struct ChannelPose {
        Vec3 position;
        Vec4 rotation;
    };
    std::vector<ChannelPose> fk_pose_of_this_pass;
    //   How many world matrices the pass that is running has written: a pass resets it when it starts, so the
    //   count belongs to that pass and the caller adds it to this model's row.
    long long world_writes = 0;
    //   每根骨相对它父骨的那个位移：随骨表来，不随一帧来，所以它不跟着 state 每帧清零。
    std::vector<Vec3> initial_translate;
    //   The bindings of this frame: the bones of this model that hang on a bone, one cell per bone, and the table the
    //   world above each of them stands in. A model runs after every model it hangs on, so the state this reads is this
    //   frame's and no other thread is writing it.
    const std::vector<BindingBone> *hanging = nullptr;
    const std::vector<int> *hanging_of_bone = nullptr;
    const std::vector<Slot> *slots = nullptr;
    //   The bones of this model in this frame's order: the array every world write of the frame walks.
    const std::vector<BoneIndex> *world_order = nullptr;
    //   Where each bone of this model stands in that order, and the bones this pass has already written: the two cells
    //   one rewrite of a world reads.
    std::vector<std::size_t> position_of_bone_;
    std::vector<char> moved_;
    std::vector<float> morph_weights;
    //   这一拍的材质颜色：形态权重算完之后每个材质那一格，与权重一起交给装配。
    std::vector<cpu_render::MaterialValues> material_values;
    SampledMotion sampled;
    MotionSampler &sampler;
    //   What this model said while its state was built, in the order it said it: one line per code, kept
    //   for this model alone. The evaluator merges these buffers in model order and keeps the first line
    //   under a code, so the smaller model index wins and a beat's sequence is a function of the scene, not
    //   of which worker finished first.
    std::vector<EvalWarning> warnings;
    //   Whether this state was built by the FK pass of this beat, and whether a candidate pose reached that
    //   pass: both are what the trip after the physics write-back asks before it keeps this state instead of
    //   computing the pose again.
    bool fk_pass_built_this_state = false;
    bool gesture_is_in_this_state = false;
    Runtime(std::size_t index, const ModelAsset &asset_in, PoseChannel &pose_in, MotionSampler &sampler_in);
    //   The bindings this state reads: this frame's chain and the table its models stand in.
    void hold_bindings(const BindingChain &at, const std::vector<Slot> &state_of_the_table);
    //   The bone this bone hangs on, or nullptr when it stands under its own parent.
    const BindingBone *external_of(std::size_t i) const;
    Mat4 external_world(const BindingBone &hanging) const;
    //   The world above one bone: its own parent, or - for a bone that hangs on a bone of another model this frame - the
    //   bone it hangs on as that model's pass left it.
    Mat4 parent_world_of(std::size_t i) const;
    void warn(const std::string &code, const std::string &message);
    void build();
    void prepare_frame(FrameIndex frame, const GestureOverride &candidate, int model_identity);
    void apply_morphs();
    void recompute_local(std::size_t i);
    //   这一趟 FK 跑完了：它算出来的那一份姿态就是这一份的，与发布给姿态通道的是同一批数。
    void fk_pass_ended();
    //   这一根骨的写回样本是不是照着这一份姿态算出来的：逐位相同就不搬——骨一步没动的那一格因此不换一次舍入。
    //   姿态真的变过时搬的是刚性增量，即样本的世界乘上"这一份姿态相对它那一份"的那一段。
    bool pose_travelled(std::size_t i, const BonePoseSample &sample, Mat4 *travel) const;
    void write_world(std::size_t i);
    //   The bone of this model whose world one bone's world is built from, or -1 for a root and for a bone that hangs on
    //   another model's bone: that one's world comes from the model that answered before this one.
    BoneIndex provider_of_bone(std::size_t i) const;
    void forget_what_moved();
    //   One bone's world and every world built on it, in this frame's order.
    void rewrite_from(std::size_t i);
    //   Every world of this model, in this frame's order and each written once.
    void write_the_worlds();
    //   One bone of this frame's order: the append it eats, its local, its world.
    void visit_a_bone(BoneIndex bone);
    void write_one_world(BoneIndex bone);
    //   The chain this bone's own IK answers, solved on the pose the walk above left: the bones it turned are answered to
    //   the caller so the bones standing on them are written again. Null when this bone answers no chain this frame.
    const std::vector<BoneIndex> *solve_the_ik_of(BoneIndex bone);
    //   The pass over this model's bones ended: the locals it produced are the ones the write-back captures, and the pose
    //   it produced is the one the write-back's samples belong to.
    void finish_the_fk_pass();
    //   The dirty roots: a bone the write-back wrote keeps that world, and the other arm starts where a bone deforms after
    //   the physics.
    void write_the_worlds_after_the_write_back(bool after_physics_half);
    //   The bones that hang follow the bone they hang on, one walk of this frame's order; a bone the write-back wrote
    //   stops it.
    long long settle_hanging_bones();
    //   The same walk inside the pose a door hands out, which is where the controller half answers.
    bool settle_the_pose(const std::vector<ModelEvaluation> &published, std::vector<BonePose> &bones);
    //   Whether this state still carries a physics pose: the write-back below only writes the bones its bodies
    //   drive, so a state that starts from one of those would keep the pose it carried instead of the animated one.
    bool carries_physics_pose() const;
    bool has_append(std::size_t i) const;
    void apply_append(std::size_t i);
    long long evaluate_pass(bool after_physics_pass);
    //   One link's step of a solve: whether this link's own limit box moved the answer it produced, which only a caller
    //   that reports the solve reads.
    bool solve_link(const IkChain &chain, std::size_t k, const Vec3 &goal);
    //   The pose a chain stands on with its own IK off: the links keep nothing a solve put there and the world below them
    //   follows. It is where a solve starts and where a frame that does not solve that chain stands, so a trial and the
    //   frame itself begin from the same bones.
    void the_pose_a_chain_starts_from(const IkChain &chain);
    bool solve_one_chain(const IkChain &chain, const Vec3 *goal_override, IkTrialSolve *out);
    void solve_ik_for(BoneIndex ik_bone);
    void publish_pose(FrameIndex frame);
    long long apply_physics_pose();
    //   交出去的这份姿态与上一份逐位相同吗：同一个循环里顺手判，不为它再走一遍、也不留第二份姿态。
    void collect(std::vector<BonePose> &out, bool *moved) const;
};

//   One model's slot: the runtime built for it, the model it was built on, and the pose row it writes into.
//   The identity is the same pointers and bone count the batch state used to ask about all models at once --
//   asked about this one.
struct Slot {
    std::unique_ptr<Runtime> runtime;
    const ModelAsset *asset = nullptr;
    const PoseChannel *pose = nullptr;
    std::size_t bone_count = 0;

    //   Whether this state is still the state of that model and that pose row: the asset is the one the bone table
    //   was built from, and the row is the one the pose is published into.
    bool holds(const EvaluationModelSource &source, const PoseChannel &channel) const {
        return runtime != nullptr && asset == source.asset && pose == &channel &&
               bone_count == source.asset->skeleton.bones.size();
    }
};

//   One model's pose, published into the row that model owns. The 'compare' half answers "is this the same
//   pose this model handed out before": it reads that row's previous bytes, so the two arms of the answer
//   stay in the row and no second copy of a pose exists.
void collect_one(std::size_t index, Slot &slot, const EvaluationModelSource &source, ModelEvaluation *out, bool compare,
                 bool everything_is_new, bool *moved);

//   One model's share of the FK pass: the frame is sampled into that model's state, the pass over its bones
//   runs, and the pose it produced lands in that model's row of the before-the-write-back half.
void fk_pass_of(Slot &slot, std::size_t index, const EvaluationModelSource &source, FrameIndex frame,
                const GestureOverride &gesture, ModelEvaluation *out, SkeletonEvaluator::ModelUsage &usage);

}
