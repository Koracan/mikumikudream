module;

#include <cstddef>
#include <string>
#include <vector>
#include <memory>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <mutex>
#include <thread>
#include <cstdint>
#include <utility>
#include <iterator>
#include <string_view>

export module mmdm.eval;

import mmdm.types;
import mmdm.math;
import mmdm.merkle;
import mmdm.edit;
import mmdm.model;
import mmdm.motion;
import mmdm.cpu_render;
import mmdm.camera;
import mmdm.gesture_override;
import mmdm.physics;
import mmdm.pose;

export namespace mmdm {

//   One model as an evaluation call reads it, aligned with the model index: the shared asset the skeleton, the
//   morphs and the vertices come from and the motion value that call samples. A caller builds this table per call
//   out of what it owns and keeps none of it; nothing here is a copy of a key table or of a pose.
struct EvaluationModelSource {
    const ModelAsset *asset = nullptr;
    const MotionValue *motion = nullptr;
    //   The number this model carries in the edit data: a candidate pose names the model by that number, not by the
    //   slot it happens to stand in.
    int model_identity = 0;
};

}

export namespace mmdm {

//  一条被看过一眼的约束：这一帧它有没有值、解出来是什么、残差是多少、写回了哪几根骨。
struct IkApplyEntry {
    std::string constraint;
    std::string controller;
    //  Which row of the pose table this entry was solved in: one model's reading is found by its own row, never by a
    //  name another instance of the same asset happens to share.
    std::size_t model = 0;
    //  This frame the controller's own track carries a value here (a track extrapolates its two ends, so a frame
    //  between two keys has one too, which is what makes a chain solve every frame a PMX IK bone does).
    bool has_value = false;
    bool switched_off = false;
    bool applied = false;
    std::string outcome;
    float residual = 0.0f;
    //  解完之后那条链的末端在哪、目标在哪（世界坐标）：姿态与残差读的都是这两个点。
    Vec3 end;
    Vec3 goal;
    //  作者写的目标与末端到它的距离：夹只发生在解算里，这一格说的是作者拖到的那个地方。
    Vec3 requested_goal;
    float requested_distance = 0.0f;
    std::vector<std::string> bones;
    std::string problem;
};

//  求值之后、蒙皮之前那一半的读数。只解 source=kController 的那几条：
//  模型自带的链今天由求值器自己那套 PMX IK 解（同一帧不许解两遍）。
struct IkApplyReadings {
    bool ran = false;
    //   What this half paid for to say anything at all: the whole poses it copied, the samplers it built to read a
    //   controller, the controller values it sampled, and what the internal solver cost on the way (the hierarchies
    //   it built, the whole poses it copied). The solver's two cells belong to the constraints this half solved, not
    //   to the process.
    std::size_t pose_copies = 0;
    std::size_t sampler_builds = 0;
    std::size_t controller_samples = 0;
    std::size_t hierarchy_builds = 0;
    std::size_t internal_pose_copies = 0;
    std::size_t constraints = 0;
    std::size_t controller_sourced = 0;
    std::size_t without_a_value = 0;
    std::size_t switched_off = 0;
    std::size_t solved = 0;
    std::size_t refused = 0;
    //  这一帧解出来的最大残差（米）与它属于哪条约束：产品自报的那一格，与 internal_ik 的 residual 同义。
    float max_residual = 0.0f;
    std::string worst;
    std::vector<IkApplyEntry> entries;
};

//   One model's readings folded into the frame's: every count is a sum, the residual is the worst one with the
//  constraint it belongs to, and the per-constraint entries are appended.
void fold_ik_readings(const IkApplyReadings &one, IkApplyReadings *into);

//  What a reading costs the cell that holds it: the entries with the texts they carry.
long long bytes_of_ik_readings(const IkApplyReadings &readings);

}

export namespace mmdm {

//   One bone of this model that hangs on a bone of another model at one frame. Which model that is, is a row of the table
//   the chain was planned for, so it can be the bone's own model.
struct BindingBone {
    BoneIndex node = -1;
    std::size_t target_model = 0;
    BoneIndex target_bone = -1;
};

//   One controller of this model that hangs on a bone at one frame: a controller is not a bone, so the cell it is read by
//   is the name its chain plan gives it.
struct BindingController {
    std::string node;
    std::size_t target_model = 0;
    BoneIndex target_bone = -1;
};

//   This frame's bone-level dependency graph over one table of models. For every bone it says the one bone whose world
//   its own world is built from - its own parent, or the bone a binding hangs it on - and it folds in the appends, the IK
//   chains the skeletons derive and the chains the chain plan generates for their controllers, so one graph answers two
//   questions: in which order this frame is evaluated, and whether one more binding would close a ring. Both the write
//   gate and the evaluation read this one graph; there is no second answer to either question.
class BindingChain {
  public:
    using ModelBatch = std::vector<std::size_t>;

    //   One bone of the whole table in this frame's order: which model, which bone of it.
    struct BonePlace {
        std::size_t model = 0;
        BoneIndex bone = -1;
    };

    //   Whether this chain is the one that table and that frame make: a frame's bindings are read once, so every pass of
    //   that frame reads one answer and no chain a reader holds goes stale under it.
    bool holds(const std::vector<EvaluationModelSource> &models, FrameIndex frame) const;

    //   Read the table and the frame. A caller that already holds each model's planned controllers hands them over (one
    //   row per model, empty for a model whose plan it does not hold); a model whose row is empty is planned here. The
    //   models listed last are the ones the caller will ask the ring question about: that question is about a node that
    //   hangs on nothing yet, so no binding of the frame names the model it stands in.
    void plan(const std::vector<EvaluationModelSource> &models, FrameIndex frame,
              const std::vector<PlannedControllers> *planned = nullptr,
              const std::vector<std::size_t> *asked_about = nullptr);
    void clear();

    FrameIndex frame() const { return frame_; }
    bool hangs_anything() const { return hangs_anything_; }
    //   Whether one of this frame's bones hangs on a bone of another model: those are the bindings that make the models
    //   one bone order, because a model can stand on a model that has not been walked yet.
    bool hangs_across_models() const { return hangs_across_models_; }
    std::size_t models() const { return table_.size(); }

    //   The bones of one model that hang, in bone order, and one cell per bone saying which of them it is (-1 when that
    //   bone hangs on nothing). The dense cell is what the world write asks on every bone of every frame.
    const std::vector<BindingBone> &hanging_bones(std::size_t model) const;
    const std::vector<int> &hanging_of_bone(std::size_t model) const;
    //   Where one controller of this model hangs, or nullptr when it hangs on nothing.
    const BindingController *hanging_controller(std::size_t model, const std::string &node) const;

    //   The layers this frame evaluates the models in, first to last: a model stands after every model it reads. Inside
    //   one layer the models are listed in this frame's bone order, by the earliest bone each of them carries.
    std::size_t layers() const { return layers_.size(); }
    const ModelBatch &layer(std::size_t at) const;

    //   The bones of one model as this frame writes them, and the whole table's bones in that order.
    const std::vector<BoneIndex> &world_order(std::size_t model) const;
    const std::vector<BonePlace> &order() const { return order_; }
    //   Where one bone stands in that order, and the bone whose world its own world is built from this frame.
    std::size_t position_of(std::size_t model, BoneIndex bone) const;
    BonePlace provider_of(std::size_t model, BoneIndex bone) const;

    //   One pass's batch as the rounds it runs in: every model of the batch in the round of its layer, one round per
    //   layer, in layer order, and inside a round in the same order the layer lists. A table that hangs nothing is one
    //   round holding the batch.
    void rounds_of(const ModelBatch &batch, std::vector<ModelBatch> *out) const;

    //   Whether binding that node of that model to that bone would close a ring this frame: the target already stands on
    //   the node, so the two would read each other.
    bool would_close_a_ring(std::size_t node_model, const std::string &node, std::size_t target_model,
                            BoneIndex target_bone) const;
    //   Every bone of every model that already stands on that node this frame, one row per model: a binding that names
    //   one of them is the binding above.
    void bones_standing_on(std::size_t node_model, const std::string &node,
                           std::vector<std::vector<BoneIndex>> *out) const;

  private:
    //   One row of the table this chain was made for: the two pointers the caller handed over and the action's own
    //   identity, because the action is a value - a write replaces it and the address it stood at can be used again.
    struct TableRow {
        const ModelAsset *asset = nullptr;
        const MotionValue *motion = nullptr;
        int model_identity = 0;
        Identity motion_identity;
    };

    //   One model's chains and the controllers they name: a function of the skeleton alone, so it is kept for the life of
    //   this chain and read again by every frame instead of being planned once per frame.
    struct ChainPlanRow {
        const ModelAsset *asset = nullptr;
        std::shared_ptr<const IkChainPlan> plan;
        PlannedControllers controllers;
    };

    struct ModelRow {
        std::vector<BindingBone> bones;
        std::vector<int> of_bone;
        std::vector<BindingController> controllers;
        //   Every controller this model's graph carries a node for: the ones a binding names and the ones its chains read.
        std::vector<std::string> controller_names;
        //   This model's chains this frame, or nullptr when no binding of the frame touches that model.
        const IkChainPlan *chains = nullptr;
        //   The bone of this model one bone's world is built from, or -1 for a root and for a bone that hangs on another
        //   model's bone: that one's world comes from the model that answered before this one.
        std::vector<BoneIndex> providers;
        std::vector<BoneIndex> world_order;
    };

    void read_model(const EvaluationModelSource &source, std::size_t model);
    void plan_the_chains(const std::vector<PlannedControllers> *planned, const std::vector<std::size_t> *asked_about);
    const IkChainPlan *the_chain_plan_of(const ModelAsset &asset, const PlannedControllers *planned);
    void name_the_controllers();
    void number_the_nodes();
    void build_the_edges();
    void build_the_chain_edges(std::size_t model);
    //   One edge of this frame's graph, written the one way: "from" reads "to". The model pair it crosses, when it
    //   crosses one, is the model edge the rounds are laid out by.
    void an_edge(std::size_t from, std::size_t to, std::size_t from_model, std::size_t to_model);
    void order_the_bones();
    //   How late each model must run: the deepest bone of this frame's order it reads from another model, 0 when it reads
    //   none. A model that reads a bone another model writes stands after it inside its own layer.
    void note_what_each_model_reads();
    void order_the_models();
    std::size_t node_of_bone(std::size_t model, BoneIndex bone) const;
    std::size_t node_of_controller(std::size_t model, std::size_t at) const;
    std::size_t node_of_chain(std::size_t model, std::size_t at) const;
    std::size_t node_named(std::size_t model, const std::string &name) const;
    std::size_t controller_node_named(std::size_t model, const std::string &name) const;
    BonePlace bone_of_node(std::size_t node) const;
    std::size_t model_of_identity(int identity) const;
    static const ModelRow &no_row();
    static const std::vector<int> &no_cells();
    static const std::vector<BoneIndex> &no_bones();

    FrameIndex frame_ = 0;
    std::vector<TableRow> table_;
    std::vector<ModelRow> rows_;
    std::vector<std::size_t> bone_base_;
    std::vector<std::size_t> controller_base_;
    std::vector<std::size_t> chain_base_;
    std::size_t node_count_ = 0;
    //   The graph read backwards: who stands on this node. A ring is one walk of this.
    std::vector<std::vector<int>> standing_on_;
    std::vector<std::vector<std::size_t>> dependencies_;
    std::vector<ModelBatch> layers_;
    std::vector<BonePlace> order_;
    //   One cell per model: the deepest place in that order the model reads from another model.
    std::vector<std::size_t> reads_;
    //   The place in that order of every bone node, indexed by the node's own number.
    std::vector<std::size_t> place_of_bone_;
    //   The chain plans this chain has read, by the asset they were read from. It outlives the frame: a plan is a
    //   function of the skeleton, and a frame that touches the same models (or the same file again) reads it here.
    std::vector<ChainPlanRow> chain_plans_;
    bool hangs_anything_ = false;
    bool hangs_across_models_ = false;
};

}

export namespace mmdm {

//   The most threads one evaluator's per-model work may run on, the caller included.
constexpr int kMostModelThreads = 32;

//   $MMDM_MODEL_THREADS=<n>: how many threads the per-model work of one evaluator may run on, the caller
//   included. Absent, empty, "off", "0" and "1" are one thread: the caller alone, and not a thread is started.
//   Anything the number cannot say is one thread too (a knob that cannot be read is not a wide-open knob).
int model_threads_from_environment();

//   The threads one model's work runs on. They are started when this pool is built and they stay until it
//   goes away, so a beat pays for no thread. A round hands job(model) to them and returns when every job of
//   that round has run; the caller runs jobs too, so a scene of one model never pays for a handover.
class ModelWorkers {
  public:
    explicit ModelWorkers(int threads);
    ~ModelWorkers();
    ModelWorkers(const ModelWorkers &) = delete;
    ModelWorkers &operator=(const ModelWorkers &) = delete;

    //   The threads a round may run on, the caller included (1 = the caller alone).
    int threads() const { return threads_; }
    //   How many of them are threads of their own (0 when the caller alone does the work).
    int resident_threads() const { return static_cast<int>(helpers_.size()); }
    //   How many rounds were woken, how many per-model jobs those rounds ran, and how many threads this pool
    //   has started in all. The last one is what tells a resident pool from one that pays for its threads
    //   every round: a pool that starts a thread per round says so here.
    long long rounds() const { return rounds_; }
    long long jobs() const { return jobs_; }
    long long starts() const { return starts_; }

    //   One round: every job of this round has run when this returns. A round of one job runs on the caller.
    void run(std::size_t count, const std::function<void(std::size_t)> &job);

  private:
    void helper_loop();
    void run_on_resident_threads(std::size_t count, const std::function<void(std::size_t)> &job);

    int threads_ = 1;
    std::vector<std::thread> helpers_;
    std::mutex mutex_;
    std::condition_variable wake_;
    std::condition_variable finished_;
    const std::function<void(std::size_t)> *job_ = nullptr;
    std::size_t count_ = 0;
    std::atomic<std::size_t> next_{0};
    std::size_t running_ = 0;
    unsigned long long generation_ = 0;
    bool stopping_ = false;
    long long rounds_ = 0;
    long long jobs_ = 0;
    long long starts_ = 0;
};

}

export namespace mmdm {

//   把一条容器长到 size 那么大：容量不够的那一次才真的分配，记一笔到 grown 上。
template <typename T> void grow_to(std::vector<T> &buffer, std::size_t size, long long *grown) {
    if (buffer.capacity() < size) {
        buffer.reserve(size);
        (*grown)++;
    }
    if (buffer.size() < size)
        buffer.resize(size);
}

//   一份资产的静置网格（那一半不变的东西）：每顶点八格的位置 / 法线 / uv、每顶点一条蒙皮属性，以及形态的
//   顶点偏移表。它只由资产的顶点与形态决定，所以按资产造一次、按资产共享；每拍变的那一半不在这里。
struct SkinMesh {
    std::vector<float> rest;
    std::vector<float> attributes;
    std::vector<float> morph_hits;
    std::size_t vertex_count = 0;
    //   这份网格是从哪一份资产读出来的：那头一个指针与两个计数就是那份资产在它站着这段时间里的身份。
    const void *vertices = nullptr;
    std::size_t morphs = 0;

    std::size_t morph_hit_count() const {
        return morph_hits.size() / static_cast<std::size_t>(cpu_render::kMorphHitFloats);
    }
    bool read_from(const ModelAsset &asset) const {
        return vertex_count == asset.vertices.size() && morphs == asset.morphs.size() &&
               vertices == static_cast<const void *>(asset.vertices.data());
    }
    long long bytes() const {
        return static_cast<long long>((rest.size() + attributes.size() + morph_hits.size()) * sizeof(float));
    }
};

//   把一份资产的顶点与形态读成那一条静置网格（位置 / 法线 / uv、蒙皮属性、形态偏移表）。
void build_skin_mesh(const ModelAsset &asset, SkinMesh *mesh);

//   一条蒙皮路径上的暂存：容器归调用方，所以同一份模型连蒙两拍只有第一拍要新建容器。grown 由调用方
//   在开拍时清成 0，之后每一次分配加一。
struct SkinScratch {
    std::vector<Mat4> worlds;
    SkinMesh mesh;
    long long grown = 0;
};

//   那份资产的静置网格：暂存里那一份不是从那头读出来的，就现读一次——于是同一份资产只读一次。
const SkinMesh &the_skin_mesh_of(const ModelAsset &asset, SkinScratch *scratch);

//   worlds 是这一拍的骨矩阵流（每骨一行 world × inverse(bind world)）；蒙皮读的就是它。mesh 是那份资产的静置网格，
//   与 worlds 无关，所以它只按资产读一次。
//   only 给出时只写它列出来的那几个顶点（空表就不写一个；两个容器原样留着，长度是调用方的事）：一个顶点挨不着
//   别人，于是这与"整份蒙一遍"逐位相同，省下的只是没动的那几万个顶点。
void skin_vertices(const SkinMesh &mesh, const std::vector<Mat4> &worlds, const std::vector<float> &morph_weights,
                   std::vector<Vec3> &out_positions, std::vector<Vec3> &out_normals,
                   const std::vector<std::uint32_t> *only = nullptr);

// 两次舍入不互为逆运算（single-leg-ik 实测 1.49011612e-08）。

std::vector<Mat4> bind_world_matrices(const std::vector<Vec3> &bind_origins);

}

export namespace mmdm {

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

export namespace mmdm {

//   Where the nodes of one model stand when they hang on a bone of another model: the world of that bone, read off the
//   pose a caller passes - the evaluation the half answers in, so a chain a layer later than the model it hangs on
//   starts from what that model's half already wrote. A node that hangs on nothing is read the way it always was.
struct HangingWorld {
    const std::vector<ModelEvaluation> *published = nullptr;
    const BindingChain *plan = nullptr;
    std::size_t model = 0;

    //   The bindings one pose table carries: the plan is the one that table was solved from, so a caller holding both
    //   names them once here and reads every node it has in hand off that answer.
    static HangingWorld of(const std::vector<ModelEvaluation> &published, const SkeletonEvaluator &machine,
                           std::size_t model);

    //   The world one controller stands in, by the name its chain plan gives it.
    bool world_of_controller(const std::string &node, Mat4 *out) const;
    //   The world one bone stands in, by its index. Both answer "the bone it hangs on", and both say false for a node
    //   this frame hangs on nothing - the read and the write side of a value ask these two and nothing else.
    bool world_of_bone(BoneIndex bone, Mat4 *out) const;
};

//  「这一帧的目标在哪」只有一处：控制器名 -> 世界位置。手势候选压过键（拖动期间画面跟的是手上那一份），
//  非骨控制器按捕获骨的世界变换把它捕获的 rest 与键上的偏移搬到世界，骨型控制器就是那根骨的头。
//  A candidate pose names the model it belongs to by the number the edit data gives it, not by the slot it happens to
//  stand in: that number is what the two doors below take, and a slot passed here would silently drop the candidate.
//   A controller that hangs on a bone of another model stands in that bone's space, so a caller that has this frame's
//   bindings in hand passes them and reads the one answer the pose itself was solved from; nullptr reads the controller
//   where its own capture bone puts it.
bool controller_world_position(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                               const PlannedControllers &planned, const std::vector<BonePose> &bones, FrameIndex frame,
                               const GestureOverride &candidate, const std::string &name, Vec3 *out,
                               IkTurn *out_turn = nullptr, const HangingWorld *hanging = nullptr);

inline bool controller_world_position(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                                      const PlannedControllers &planned, const ModelEvaluation &evaluation,
                                      FrameIndex frame, const GestureOverride &candidate, const std::string &name,
                                      Vec3 *out, IkTurn *out_turn = nullptr, const HangingWorld *hanging = nullptr) {
    return controller_world_position(model_identity, asset, motion, planned, evaluation.bones, frame, candidate, name,
                                     out, out_turn, hanging);
}

//   一条链的目标（或极向量）住在哪：骨键里，还是它自己的一条控制器轨道里。捕获骨与捕获位置是计划那一份，
//   这一格只是把它带到写的那一侧去（读的那一侧读 read_controller_value 的同一份）。
struct IkValuePlace {
    bool in_a_bone = false;
    std::string name;
    std::string capture_bone;
    Vec3 rest;
};

//   让这个住处的世界点落在给定点上要写的值（骨键的平移 / 控制器键的偏移）：controller_world_position 的逆，
//   与它并排，两个方向不会各算一套。住处所在的那个空间由同一个读者回答：挂在别的模型的骨上时它站在那根骨上，
//   于是它自己的 rest 偏移（捕获骨的捕获位置、骨相对父骨的位移）不进这一格——零偏移就贴在父骨上。
bool ik_value_landing_at(const ModelAsset &asset, const ModelEvaluation &evaluation, const IkValuePlace &place,
                         const Vec3 &world, Vec3 *out, std::string &error, const HangingWorld *hanging = nullptr);

//   Where a value written in that place puts its controller: ik_value_landing_at the other way round, in the same space
//   and with the same rest term, so a point that is written out and read back lands on the point it started from.
bool ik_value_world_of(const ModelAsset &asset, const ModelEvaluation &evaluation, const IkValuePlace &place,
                       const Vec3 &value, Vec3 *out, std::string &error, const HangingWorld *hanging = nullptr);

//   The half of a frame the controller's chains drive: every constraint a controller sources, whose goal carries a
//   value on this frame (its track extrapolates both ends, so a frame between two keys has one) and whose switch is on,
//   is solved on the pose. The links it turned get the world matrix the solver answered, the local that decomposes out
//   of it, and that local's translation and rotation - the cells a key writes - so every reader of the bone, the
//   picture and the bake alike, reads the chain.
//   The sampler is the evaluator's own (the one the beat already samples this model with); nullptr means this frame has
//   none to borrow, and the half then builds one and says so in its sampler_builds cell.
IkApplyReadings apply_controller_ik(const std::vector<IkConstraint> &constraints, int model_identity,
                                    const ModelAsset &asset, const MotionValue &motion,
                                    const PlannedControllers &planned, FrameIndex frame,
                                    const GestureOverride &candidate, ModelEvaluation &evaluation,
                                    const MotionSampler *sampler, const HangingWorld *hanging = nullptr);

}

export namespace mmdm {

//  「画面这一份姿势成为目标」的那两格换算。控制器那一格值要的转是 ik_turn_of_value 的逆：一个值带着的转是它按父骨当前
//  朝向换到世界的那一份增量，所以「让末端停在画面这个朝向上」的那个世界增量要换回值所在的那个空间才写得进去。
Quat ik_value_of_turn(const Quat &turn, const Mat4 &parent_world);

//  这一帧这条链的位置解算自己会做掉多少转：姿态是链起始的那一份（链在这一帧还没有值时它就是画面这一份），目标是末端此刻
//  站的那个点，转不施加。目标那一格写进这个转的逆，链的解算就一根骨也不动地停在画面这一份朝向上。
//  解不出这条链时返回 false，理由写进 problem：那一帧本来就一个字都写不下去。
bool ik_turn_keeping_the_shown_pose(int model_identity, const ModelAsset &asset, const MotionValue &motion,
                                    const PlannedControllers &planned, const IkConstraint &constraint,
                                    const ModelEvaluation &pose, FrameIndex frame, const Vec3 &goal, Quat *out,
                                    std::string &problem, const HangingWorld *hanging = nullptr);

}

export namespace mmdm {

struct AppendSourcePose {
    Vec3 anim_translate;
    Quat anim_rotate;
    Vec3 base_translate;
    Quat base_rotate;
    Vec3 initial_translate;
    Vec3 append_translate;
    Quat append_rotate;
    Quat ik_rotate;
    bool parent_has_append = false;
    bool parent_is_ik_link = false;
};

bool eats_append(const Skeleton &skeleton, std::size_t bone);

Vec3 append_translate_from(const AppendSourcePose &parent, const BoneAppend &append);

Quat append_rotate_from(const AppendSourcePose &parent, const BoneAppend &append);

}

export namespace mmdm {

//   The ten cells of the scene camera's framing: the three look-at, the four rotation, the distance, the field of view
//   and the perspective switch. This is their closed set: the gesture calls name them, the panel keeps a cell for each,
//   and a parameter declaration spells the value list from the names below.
enum class CameraComponent {
    LookAtX,
    LookAtY,
    LookAtZ,
    RotationX,
    RotationY,
    RotationZ,
    RotationW,
    Distance,
    Fov,
    Perspective,
    kCount,
};

inline constexpr const char *kCameraComponentNames[] = {
    "camera_look_at_x", "camera_look_at_y", "camera_look_at_z", "camera_rx",  "camera_ry",
    "camera_rz",        "camera_rw",        "camera_distance",  "camera_fov", "camera_perspective",
};
static_assert(std::size(kCameraComponentNames) == static_cast<std::size_t>(CameraComponent::kCount));

inline const char *camera_component_name(CameraComponent component) {
    return kCameraComponentNames[static_cast<std::size_t>(component)];
}

bool camera_component_from(std::string_view text, CameraComponent *out);

//   The index of a cell inside the numbers it is one of: three look-at cells and four rotation cells. The distance, the
//   field of view and the switch are one number each and stand on no axis.
int camera_component_axis(CameraComponent component);

//   The one cell a number does not spell: the perspective switch is on or off.
inline bool camera_component_is_a_switch(CameraComponent component) {
    return component == CameraComponent::Perspective;
}

//  把一个数写进这一帧的取景。这一层只说数据层的语言：旋转是 x,y,z,w 四元数、距离是负数、视场角是整数度。
//  不是有限数、带小数的视场角、以及不是开/关的透视都在这里按名拒绝（problem 点名那一格）。
void set_camera_component(CameraParameters *camera, CameraComponent component, double value, std::string *problem);

}

export namespace mmdm {

//   Whether two poses carry the same numbers in the shape a pose channel holds them: a write-back's sample remembers the
//   pose it was taken from, and the same bytes are the same pose.
bool the_same_pose(const Vec3 &position, const Vec4 &rotation, const Vec3 &other_position, const Vec4 &other_rotation);

//   The world one bone of a pose table stands in, or the identity when that pose table carries no such bone.
Mat4 a_world_in_the_pose(const std::vector<ModelEvaluation> &published, const BindingBone &on);

//   The halves of a candidate pose the FK pass reads: its bone and its morph entries. A controller entry is read by the
//   half that runs after the evaluation, so it never makes this pass run again.
bool gesture_reaches_fk_pass(const GestureOverride &gesture, int model_identity);

//   Whether this beat's physics wrote this model back at all: the pose channel carries a driven sample for the bones the
//   bodies of this model moved.
bool a_bone_of_this_model_was_written_back(const PoseChannel &channel);

}

// 键空间值是消费者反解出的局部量；IK 不进这条式子（消费者自己解），要折进键的调用方先拿不含 IK 的 local。

export namespace mmdm {

//  一个局部量 -> 它代表的那一格键。调用方手里那一份 local 没经过求值器（烘焙的每一帧）时走这一对。
Quat key_space_rotation(const Quat &local, const Quat &append, const Quat &base);

Vec3 key_space_translate(const Vec3 &local, const Vec3 &base_translate, const Vec3 &append_translate);

//  一条姿态 -> 它代表的那一格键：求值器把作者写的那个数留在姿态自己的那一格上（挂着外部父的节点也一样，那一格
//  是它在父骨空间里的偏移），所以这一对读那一格而不重算。重算要走减法，而减法拿不回同一个浮点数，写下去的键就
//  会和作者写的那个数差一截；空间换了就换那一格所在的空间，不靠第三个减项。
Vec3 key_space_translate(const BonePose &pose);
Quat key_space_rotation(const BonePose &pose);

}

export namespace mmdm {

//   这一拍的材质颜色：资产里那几格的静置值，按资产里形态的先后被权重不为零的材质形态改写，一个材质一格。
//   两种运算就是 PMX 的那两个数（乘算把一格从 1 挪到它给的那个值，加算在它上面加它给的那个值乘权重）。
//   weights 是求值算完组形态之后的那一份：材质形态读的就是它。
void material_values_of(const ModelAsset &asset, const std::vector<float> &weights,
                        std::vector<cpu_render::MaterialValues> *out);

}

export namespace mmdm {

//   The seven cells a pose is held on, in the VMD's own order: the translation's three and then the rotation's four. A
//   cell's value is its slot in the vector it writes.
enum class PoseComponent { Px, Py, Pz, Rx, Ry, Rz, Rw, kCount };

inline constexpr const char *kPoseComponentNames[] = {"px", "py", "pz", "rx", "ry", "rz", "rw"};
static_assert(std::size(kPoseComponentNames) == static_cast<std::size_t>(PoseComponent::kCount));

inline const char *pose_component_name(PoseComponent component) {
    return kPoseComponentNames[static_cast<std::size_t>(component)];
}

bool pose_component_from(std::string_view text, PoseComponent *out);

//   The three translation cells come first, so the four rotation cells are the ones from Rx on.
inline constexpr std::size_t kPoseTranslationComponents = 3;

inline bool pose_component_is_a_rotation(PoseComponent component) {
    return static_cast<std::size_t>(component) >= kPoseTranslationComponents;
}

//   The index of a cell inside the three numbers or the four it is one of.
inline int pose_component_axis(PoseComponent component) {
    const std::size_t slot = static_cast<std::size_t>(component);
    return static_cast<int>(pose_component_is_a_rotation(component) ? slot - kPoseTranslationComponents : slot);
}

}

export namespace mmdm {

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

export namespace mmdm {

//   The composition of one world, one row per model index: the asset that model's bones and bodies come from, the motion
//   that drives it, where it stands and the number the edit data carries. It is what the world reads and not editing
//   data, so each edit data composes a different table per world.
using WorldTable = std::vector<EvaluationModelSource>;

//   One bone the world's write-back wrote: the model it stands in, the bone, and the sample the world left there.
struct WorldWrittenRow {
    std::size_t model = 0;
    std::size_t bone = 0;
    BonePoseSample sample;
};

//   One world in hand: its table, the table one physics call reads out of it (derived here once, so a walk of a thousand
//   frames composes its world once), the world itself, the pose channel they exchange and the gesture candidate a
//   derivation reads. The machine is the bones' own: a caller that keeps one sets it here before the first frame, and one
//   that lets a store build another for another profile sets it as that store derives the pose.
struct WorldInHand {
    WorldTable table;
    std::vector<PhysicsModelSource> physics;
    PhysicsStepper &stepper;
    PoseSet &poses;
    SkeletonEvaluator *machine = nullptr;
    GestureOverride candidate;
    long long rigid_bodies = 0;
};

WorldInHand a_world_in_hand(WorldTable table, PhysicsStepper &stepper, PoseSet &poses,
                            const GestureOverride &candidate);

//   What one walk cost and what it was made of: the frames it walked, the substeps it pushed, and the models and rigid
//   bodies its table carried.
struct WorldWalkResult {
    long long frames = 0;
    long long substeps = 0;
    long long models = 0;
    long long rigid_bodies = 0;
};

//   One walk of one world: the two ends of the run, the frames the caller keeps from, the profile and the substep count
//   one frame steps by, and the three moments a caller takes part in. The pose of a frame enters the channel first (the
//   world places its bodies on it), the frame is then settled, and the reader is handed every walked frame with what the
//   settlement found. Only the frames at or after keep_from are kept, and a frame before it is walked for the world it
//   carries and never for its own value.
struct WorldWalk {
    WorldInHand *world = nullptr;
    const PhysicsProfile *profile = nullptr;
    int substeps = 1;
    FrameIndex first = 0;
    FrameIndex last = 0;
    FrameIndex keep_from = 0;
    std::function<void(FrameIndex)> pose_of_frame;
    std::function<void(FrameIndex, bool, const std::vector<WorldWrittenRow> &)> frame_is_walked;
    std::function<void(FrameIndex)> keep_frame;
};

WorldWalkResult walk_the_world(const WorldWalk &walk);

//   The settlement of one walked frame, once the world has stepped it: the world has written its answer back into the
//   channel, the pose of the frame is derived again from that answer - by the cheap pass, and by the whole trip over the
//   models when that pass has no state of theirs to run on - and rows receives the rows that write-back wrote. False: no
//   step was taken, so rows are left as they were and nothing of that frame was settled. True with no rows: the world
//   wrote nothing back, and the frame's pose stays the animation one.
bool settle_the_world_frame(const WorldInHand &world, FrameIndex frame, std::vector<WorldWrittenRow> &rows);

//   The pose of the frame the world's write-back left behind, derived again from it. A caller that folded those rows back
//   onto a pose it derived again for that frame runs this instead of the whole settlement.
void republish_after_write_back(SkeletonEvaluator &machine, const WorldTable &table, PoseSet &poses, FrameIndex frame,
                                const GestureOverride &candidate);

//   The pose a settled frame hands out: the controller half is the last step of every derivation of a pose, so a caller
//   that takes the pose here and a caller whose store takes it later read one answer. Taking it is what runs the half.
const std::vector<ModelEvaluation> &frame_pose_handed_out(const WorldInHand &world, FrameIndex frame);

}
