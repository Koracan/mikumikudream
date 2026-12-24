#pragma once

import mmdm.types;
import mmdm.math;
import mmdm.merkle;
import mmdm.edit;
import mmdm.model;
#include "core/evaluation_model_sources.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include "core/gesture_override.h"
#include "eval/binding_chain.h"
#include "eval/ik_readings.h"
#include "eval/ik_trial.h"
#include "eval/model_workers.h"
#include "eval/motion_sampler.h"
#include "cpu_render/material_segment.h"
#include "eval/skinning.h"

#include <cstddef>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

struct BonePose {
    Vec3 translate;
    Quat rotate;
    Vec3 anim_translate;
    Quat anim_rotate;
    Quat ik_rotate;
    Vec3 base_translate;
    Quat base_rotate;
    Vec3 append_translate;
    Quat append_rotate;
    Mat4 local;
    Mat4 world;
};

//   发布出去的那份姿态按字节比：它是一串 float、没有填充，所以"逐位没变"就是 memcmp 相等。
static_assert(sizeof(BonePose) == 64 * sizeof(float),
              "BonePose carries padding: the bitwise pose compare needs it tight");

struct EvalWarning {
    std::string code;
    std::string message;
};

//   这一拍的骨矩阵流：每骨一行 world × inverse(bind world)，第 bone_count 行是单位矩阵（它替"没有骨"那一档，
//   于是越界的骨下标在着色器与这一侧的公式里落到同一行）。它是批次里每拍真的变的那一半。
void bone_matrix_stream(const ModelAsset &asset, const std::vector<BonePose> &bones, std::vector<Mat4> *out);

struct ModelEvaluation {
    std::size_t model_index = 0;
    //   Which pose of THAT model this is (1 is its first): a publish that leaves this model's bones and morph
    //   weights bit for bit where they were does not move it, another model's publish never moves it. The
    //   assembly answers instance by instance with this number (the merged one below is their sum).
    long long pose_serial = 0;
    std::vector<BonePose> bones;
    std::vector<float> morph_weights;
    //   这一拍每个材质的颜色那几格（材质形态改写的就是它们），与 morph_weights 同一次算出来。
    std::vector<cpu_render::MaterialValues> material_values;
    std::vector<Vec3> skinned_positions;
    std::vector<Vec3> skinned_normals;
};

class SkeletonEvaluator {
  public:
    SkeletonEvaluator();
    ~SkeletonEvaluator();

    static constexpr FrameIndex kStartFrameAuto = -1;

    void set_start_frame(FrameIndex frame);
    FrameIndex start_frame() const { return start_frame_; }

    //   One batch of models, by index into the table the caller hands over. The three passes of a frame each take
    //   one, so a caller that splits a frame's models into layers runs a round per layer: inside a layer the work
    //   is still one round, between layers it is serial. A batch that names every model runs the pass a door
    //   without a batch runs, byte for byte; a batch that names none runs nothing. A pass also splits the batch by
    //   itself when a model of it hangs on another, because then the models are not independent any more: every pass
    //   runs one round per layer, in layer order, and a table that hangs nothing is one round over the whole batch.
    using ModelBatch = std::vector<std::size_t>;

    //   Which models want their skin in the SAME round as the trip after the physics write-back: a beat that
    //   needs both halves wakes the workers twice, never three times (once for the FK pass, once for the trip
    //   the physics left behind with the skin on its tail), and never once per model.
    enum class SkinTheModels { None, EveryModel, TheOneThisCallNames };

    //   One call reads the models as the caller hands them over (one row per model index), the pose table it
    //   publishes into, and the frame. None of those inputs is kept: what is kept is the state they built. The pose it
    //   leaves is the solved one: the controller half is this call's last step, not a pass a caller hangs after it.
    void evaluate(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame,
                  const GestureOverride &candidate, SkinTheModels skin = SkinTheModels::None,
                  std::size_t skin_model = 0);

    //   The FK pass over one batch of models: the state of those models kept or built, the frame sampled into
    //   them, the pass over their bones, and the pose it produced published into their rows of the channel. It is
    //   the first of the three passes a frame runs, and a frame whose models are split into batches gets the same
    //   bytes out of them as one call that names every model.
    void run_fk_pass(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame,
                     const GestureOverride &candidate, const ModelBatch &batch);

    //   The caller's half of "which models the pose cannot be taken from the resident state for": one entry
    //   per model, in model order, 1 meaning that model's pose has to be computed again (the frame the state
    //   was sampled at moved, or that model's own edit data did). An entry this list does not carry is read as
    //   1, so a caller with nothing to say asks for every model.
    void republish_after_physics(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame,
                                 const GestureOverride &candidate, const std::vector<char> &pose_moved,
                                 SkinTheModels skin = SkinTheModels::None, std::size_t skin_model = 0);

    //   The trip that runs after the physics write-back: the physics pose and the pass over the bones
    //   that deform after it, on the state the last evaluation left. It never re-samples the motion,
    //   never runs the FK pass and never steps the physics. False means there is no state of those models
    //   to run it on (nothing was republished).
    bool republish_physics_pass(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame);

    //   The trip above over one batch of models: the same round, the same cells, on those models alone. A frame
    //   whose models are split into batches runs one trip per batch, and what it leaves adds up to one trip over
    //   every model. This pass reads what the physics write-back left in the channel, so the batches of a split
    //   frame all run after every batch's FK pass and after that write-back. The frame is the one the bindings are
    //   read at: a bone hanging on a bone the write-back moved follows it in this trip.
    void run_physics_trip(const std::vector<EvaluationModelSource> &models, const PoseSet &poses,
                          const ModelBatch &batch, FrameIndex frame, SkinTheModels skin = SkinTheModels::None,
                          std::size_t skin_model = 0);

    //   世界读的是姿态通道，而"同一帧的姿态又算了一遍"（拖动、数值输入，含控制器那一半解完之后）这一趟不经过
    //   换帧，于是通道得由会话点名写一次：刚体写回的那几行只换"属于哪一份姿态"，其余行连位置一起换成这一趟
    //   显示的那一份。逐位已经相同的那一行一个字节也不写。
    void publish_pose_world_reads(const std::vector<EvaluationModelSource> &models, PoseSet &poses);

    //   What this evaluator has run: the FK pass (the pose work of a whole evaluation), the
    //   physics write-back, and the pass over the bones that deform after the physics.
    long long fk_passes() const;

    //   What one model of this evaluator has cost so far: the state it was built with, the sampler bound to
    //   its motion, and what the skin path wrote for it. One row per model, and the batch accessors below
    //   are the sums of these rows -- there is no second count of the same thing.
    struct ModelUsage {
        long long runtime_builds = 0;
        long long sampler_builds = 0;
        //   How many skins of this model there are, which is that model's skin serial: a reader of a skin names it
        //   by this number, and a skin the model already has does not make a second one.
        long long skins = 0;
        long long skinned_vertices = 0;
        long long skin_containers = 0;
        //   The FK passes this model ran, and the world matrices its bones were given: all of them, and the share
        //   the trip after the physics write-back wrote for it.
        long long fk_passes = 0;
        long long world_matrix_updates = 0;
        long long after_physics_world_matrix_updates = 0;
    };
    const std::vector<ModelUsage> &model_usage() const { return model_usage_; }

    //   The world matrices every beat of this evaluator wrote, and the share the trip after the physics
    //   write-back wrote: the batch cells are the sums of the rows above.
    long long world_matrix_updates() const;
    long long after_physics_world_matrix_updates() const;

    //   How many times the per-model state was built (the parent chain, the draw order, the IK chains).
    //   A trip on the same model and the same motion keeps it, so this counts builds, not beats.
    long long runtime_builds() const;
    //   How many times a sampler was bound to a motion (the names and the key tables it read).
    long long sampler_builds() const;
    //   The number of distinct poses this evaluator has published, merged over its models: it is the sum of
    //   the models' own numbers (each one in ModelEvaluation::pose_serial), so it moves when any model's pose
    //   moved and stays where it was when none did -- there is no second counter to keep in step.
    long long pose_serial() const;
    //   What the skin path has run: the vertices it wrote and the containers it had to build for them.
    long long skinned_vertices() const;
    long long skin_containers() const;
    //   How many skins this evaluator has made, which is the sum of the per-model serials above.
    long long skins() const;

    //   One model's skin: the two streams its reader reads. Both live in that model's result row, and a reader that
    //   names the pose this model was last skinned for gets those bytes back without a second pass over the
    //   vertices -- the assembly's door and the summary read this one result, so one pose is skinned once however
    //   many readers ask for it.
    struct SkinnedModel {
        const std::vector<Vec3> *positions = nullptr;
        const std::vector<Vec3> *normals = nullptr;
    };
    //   The skin of one row: kept when that row was made from the pose this model was last skinned for (the kept
    //   one is the pose and its morph weights), made and kept otherwise.
    SkinnedModel skin_of(std::size_t model_index, const ModelEvaluation &row, const ModelAsset &asset);
    //   The skin door of this evaluator: the result row of this model, skinned if the kept one is another pose's.
    void skin(const std::vector<EvaluationModelSource> &models, const PoseSet &poses, std::size_t model_index);

    const std::vector<ModelEvaluation> &results() const { return results_; }
    //   This frame's bindings and the bone order they make, as the pose the results carry was solved from: a reader that
    //   has to say where a node that hangs on another model stands reads it here instead of asking again.
    const BindingChain &bindings() const { return bindings_; }
    //   这一帧的控制器半：每一条控制器驱动的链这一帧解出来的是什么、残差多少、离作者的目标还差多远。它是求值的
    //   一步，所以每一扇给出姿态的门交出来的都是同一个答案，实时预览与烘焙读的也是同一段。
    const IkApplyReadings &ik_half() const { return ik_half_; }
    long long ik_half_runs() const { return ik_half_runs_; }
    //   One chain of this model's own PMX IK solved again on the pose this evaluator holds, towards a world point of the
    //   caller's own instead of the one the action puts there. The chain is solved whether or not this frame's switch
    //   turns it on, its links start from the pose their own keys give them - the start this evaluator's own solve takes -
    //   and the state is put back the way the frame left it, so the pose this evaluator hands out is the one it handed
    //   out before the call. A model whose state this evaluator does not hold answers nothing.
    IkTrialSolve trial_solve_chain(std::size_t model_index, BoneIndex ik_bone, const Vec3 &goal);
    //   The half itself, on the state the last evaluation left: every door that derives a pose ends with it, and a
    //   caller that derived the pose again (the physics write-back) runs it once more instead of paying for the pass.
    void solve_controller_half(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame,
                               const GestureOverride &candidate);
    //   The same half over one batch of models. Its readings are one row per model, and ik_half() is that table
    //   folded in model order: the half run a layer at a time answers what one call over every model answers. The
    //   channel it republishes is the whole table's either way: the world reads the channel, so one model moving
    //   makes every row of the frame read again.
    void solve_controller_half(const std::vector<EvaluationModelSource> &models, PoseSet &poses, FrameIndex frame,
                               const GestureOverride &candidate, const ModelBatch &batch);
    //   这一拍求值这份模型用的那一份采样器（求值刚跑完时它就在）：IK 半边借它读控制器值，只读，不改这一层留着的
    //   状态。空指针 = 这份模型这一拍还没被采过，调用方得自己建一份。
    const MotionSampler *sampler_of_beat(std::size_t model_index) const {
        if (model_index >= samplers_.size() || samplers_[model_index] == nullptr)
            return nullptr;
        return &samplers_[model_index]->sampler;
    }
    const std::vector<ModelEvaluation> &poses_before_write_back() const { return before_write_back_; }
    const std::vector<EvalWarning> &warnings() const { return warnings_; }
    void add_warning(const std::string &code, const std::string &message);

  private:
    //   The pose the half wrote is this model's next pose, not the one it was before: the number this row hands out
    //   moves and the skin the old pose carried goes, exactly as a pose a pass of its own moved it. A reader that keys
    //   its batch by that number (the viewport's instances do) then shows the solved bones instead of the old bytes.
    void note_pose_half_wrote(std::size_t model_index);
    FrameIndex resolve_start_frame(FrameIndex frame);
    //   The rows the per-model fan-out writes: sized before a round, so no job grows a vector another job reads
    //   (the kept skins are one of them: a skin grown inside the round would move the row a sibling thread holds).
    void reserve_per_model_rows(std::size_t models);
    //   The models' warning lines merged into the evaluator's own list: in the order the batch names them, one line
    //   per code. A door that names every model in model order then makes a beat's sequence a function of the
    //   scene, not of which worker finished first.
    void merge_warnings(const ModelBatch &batch);
    //   The bindings of this frame, read once per door call: a plan that is already this table's and this frame's is
    //   kept, so the passes of one frame read one answer and the runtimes holding it stay valid.
    void hold_the_plan(const std::vector<EvaluationModelSource> &models, FrameIndex frame);
    //   The plan each runtime of this batch reads, stamped after the plan and after a state is built or kept: a runtime
    //   is never asked to hang on a plan the door it runs under did not make.
    void stamp_bindings(const ModelBatch &batch);
    //   The bones of the models the batch names that hang on another model follow it inside the pose the controller half
    //   wrote: the half answers in the evaluation and not in the state, so the world below a hanging bone is walked there.
    bool settle_hanging_in_the_pose(const ModelBatch &batch);
    //   The FK pass over one batch, into the before-the-write-back half: one round, one job per model, and the
    //   state of those models already kept or built by the door above.
    void run_fk_round(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
                      const GestureOverride &candidate, const ModelBatch &batch);
    //   The FK pass over the batch as one walk of this frame's bone order: a bone of one model may stand on a bone of
    //   another model, so the models are not the unit this pass can run one at a time. Sampling and the local cells stay
    //   per model; the worlds, the appends and the IK chains follow the order the bindings make.
    void run_fk_pass_in_the_order(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
                                  const GestureOverride &candidate, const ModelBatch &batch);
    //   The pose each model of the batch hands to the channel: the frame the workers sampled it at, and the world
    //   matrices the pass just wrote.
    void publish_poses(const ModelBatch &batch, FrameIndex frame);
    //   Whether the trip has to build this model's pose again instead of keeping the one that is resident.
    bool fk_pass_has_to_run(std::size_t index, const PoseSet &poses, const std::vector<EvaluationModelSource> &models,
                            const GestureOverride &candidate) const;

    //   What a sampler is bound to: the parsed asset by address (one shared, immutable object), the motion value it
    //   borrowed (by address, since it reads through that reference) and the action by its own identity, so an edit
    //   rebinds the sampler and a value that did not change does not.
    struct MotionIdentity {
        const ModelAsset *asset = nullptr;
        const MotionValue *held = nullptr;
        //   The action's identity is its content: a motion value is the same action whenever its bytes agree, so
        //   nothing here has to remember which table it read.
        Identity motion;

        static MotionIdentity of(const EvaluationModelSource &source);
        bool holds(const EvaluationModelSource &source) const;
    };

    struct SamplerCache {
        explicit SamplerCache(const EvaluationModelSource &source);

        MotionSampler sampler;
        MotionIdentity identity;

        bool matches(const EvaluationModelSource &source) const { return identity.holds(source); }
    };
    MotionSampler &sampler_for(std::size_t model_index, const EvaluationModelSource &source);
    std::vector<std::unique_ptr<SamplerCache>> samplers_;
    bool samplers_hold(const std::vector<EvaluationModelSource> &models) const;

    //   The state the last evaluation left (its per-model runtime). The physics-only pass runs on it, and a
    //   trip on the same models keeps it: this is where a beat stops rebuilding what it could keep.
    struct Resident;
    std::unique_ptr<Resident> resident_;
    void keep_state(const std::vector<EvaluationModelSource> &models, PoseSet &poses, const ModelBatch &batch);

    FrameIndex start_frame_ = kStartFrameAuto;
    bool start_frame_explicit_ = false;
    //   This frame's bindings, the order they make, and the rounds one pass of that frame runs.
    BindingChain bindings_;
    std::vector<ModelBatch> rounds_;
    std::vector<EvalWarning> warnings_;
    std::vector<ModelEvaluation> results_;
    std::vector<ModelEvaluation> before_write_back_;
    //   What the controller half left on the last pose this evaluator handed out, and how many times it has run in this
    //   evaluator's life. The readings are one row per model, folded in model order below: a half run a batch at a
    //   time and a half run over every model then read the same, and a model the batch does not name keeps its row
    //   for the round that does name it.
    IkApplyReadings ik_half_;
    std::vector<IkApplyReadings> ik_half_rows_;
    long long ik_half_runs_ = 0;
    //   Which result rows came from another model: every row of the table is marked when the table is resized, and
    //   the trip that rebuilds a row clears its mark. A trip over a batch leaves the other rows marked, so a frame
    //   split into batches rebuilds each row once, exactly as one trip over every model does.
    std::vector<char> rows_to_rebuild_;
    std::vector<std::vector<Vec3>> bind_origins_;
    std::vector<std::vector<Mat4>> bind_worlds_;
    std::vector<SkinScratch> skin_scratch_;
    //   One row per model index; grown by the two doors that touch a model (the sampler binding and the
    //   state build). It never shrinks: a row is what that model cost, not what is resident now.
    std::vector<ModelUsage> model_usage_;
    ModelUsage &usage_of(std::size_t model_index);

    //   The skin one model has made, and the two things it was made from: a pose (the bone matrices, one row per
    //   bone plus the identity row a width-carrying skin reads past the last bone) and that pose's morph weights. A
    //   reader that names the same two reads the bytes that model's row already carries.
    struct KeptSkin {
        bool held = false;
        long long serial = 0;
        std::size_t vertices = 0;
        const ModelAsset *asset = nullptr;
        std::size_t asset_vertices = 0;
        std::size_t asset_morphs = 0;
        std::vector<Mat4> bones;
        std::vector<float> morph_weights;
    };
    KeptSkin &kept_skin_of(std::size_t model_index);
    std::vector<KeptSkin> kept_skin_;
    //   The threads the per-model work runs on, and their account: both live as long as this evaluator does,
    //   so a beat never pays for a thread and the round/job counts belong to one reading.
    std::unique_ptr<ModelWorkers> workers_;
};

}
