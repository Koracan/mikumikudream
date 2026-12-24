module;

#include <string>
#include <vector>
#include <cstddef>
#include <iterator>
#include <string_view>
#include <utility>
#include "core/curve_eval.h"
#include "core/camera.h"
#include "core/gesture_override.h"
#include <cstdint>
#include "io/vmd_file.h"
#include <array>
#include <map>

export module mmdm.motion;

import mmdm.types;
import mmdm.math;
import mmdm.model;
import mmdm.edit;
import mmdm.text;
import mmdm.persistent;

export namespace mmdm {

struct IkBoneTransform {
    Vec3 position;
    Quat rotation;
};

struct IkLinkLimit {
    bool enabled = false;
    Vec3 lower;
    Vec3 upper;
};

struct IkConstraintLink {
    BoneIndex bone = -1;
    std::string bone_name;
    IkLinkLimit limit;
};

// 目标有三种落点：一根骨、一个控制器（按名字寻址，骨型控制器与骨同名）、一个显式的世界坐标点。
enum class IkGoalKind { kBone = 0, kController, kPoint };

// 每一条约束自报来源：从模型派生，或由控制器生成。
enum class IkConstraintSource { kModel = 0, kController };

const char *ik_goal_kind_name(IkGoalKind kind);

// 极向量是解算的一档输入，只给位置：名字到位置的解析属于调用方（约束里只有名字）。
// 没有极向量时，平面由初值里中间那一节的去向决定。
struct IkPole {
    bool has = false;
    Vec3 position;
};

// 转也是解算的一档输入：一个世界空间的增量，绕末端骨的头点把它的子树刚体转。头点不动，所以末端位置与残差
// 不受它影响；has 为假（恒等）时一根骨都不碰，逐字节相同的姿态靠的就是这一档。
struct IkTurn {
    bool has = false;
    Quat rotation;
};

struct IkConstraint {
    std::string name;
    BoneIndex end_bone = -1;
    std::string end_name;
    IkGoalKind goal_kind = IkGoalKind::kBone;
    // kBone 时是那根骨的下标；kController / kPoint 时是 -1。
    BoneIndex goal_bone = -1;
    std::string goal_bone_name;
    // kController 时是控制器自己的名字（骨型控制器与骨同名）；其他时候为空。
    std::string goal_controller;
    // kPoint 时是那个世界坐标点；其他时候是零（写出去，读回来时会被校验为空语义）。
    Vec3 goal_position;
    // 极向量是一个控制器（按名字引用），不是约束自己的语义；空 = 没有。
    std::string pole_controller;
    IkConstraintSource source = IkConstraintSource::kModel;
    std::vector<IkConstraintLink> links;
    int iteration_count = 40;

    bool has_goal_bone() const { return goal_kind == IkGoalKind::kBone && goal_bone >= 0; }
    bool has_pole() const { return !pole_controller.empty(); }
};

enum class IkSolveOutcome {
    kConverged = 0,
    kUnreachable,
    kSingularCollinear, // 共线（每节 cross 恰为 0）是刻意的零位移：一阶信息退化，盒语义不随初值漂移。

    kStalled,
    kInvalid,
};
const char *ik_solve_outcome_name(IkSolveOutcome outcome);

//  「解到了」的那一条线，单位与姿态一致（模型单位）：残差在这一格之下算收敛。内部解算器解一条链、试解读一条链、
//  以及读一份解结局的人，判的是同一个数。
inline constexpr float kIkSolvedDistance = 1.0e-5f;

struct IkLinkSolution {
    BoneIndex bone = -1;
    float angle_radians = 0.0f;
    Quat final_local;
    bool clamped = false;
    float clamp_radians = 0.0f;
    bool initial_outside_limit = false;
    Vec3 initial_euler;
    Vec3 final_euler;
};

struct IkSolveWarning {
    std::string code;
    std::string message;
};

struct IkSolveResult {
    bool ok = false;
    IkSolveOutcome outcome = IkSolveOutcome::kInvalid;
    std::vector<IkLinkSolution> links;
    Vec3 goal;
    //  作者写的目标与夹后的目标是两格：夹只发生在解算里，轨道里那一格没有被改。
    Vec3 requested_goal;
    Vec3 end_position;
    Vec3 root_position;
    float chain_length = 0.0f;
    float root_to_goal = 0.0f;
    float residual = 0.0f;
    //  末端到作者目标的距离：夹过的解算里它不为零，这一格就是「还差多远」。
    float requested_distance = 0.0f;
    bool moved = false;
    bool zero_displacement = true;
    bool initial_outside_limit = false;
    // 两节链走闭式解（没有盒子时）；迭代解这里是 false。
    bool analytic = false;
    int iterations_used = 0;
    std::vector<IkSolveWarning> warnings;

    bool converged() const { return outcome == IkSolveOutcome::kConverged; }
    bool unreachable() const { return outcome == IkSolveOutcome::kUnreachable; }
};

// 初值绝不参与夹取；盒外只记 warning 与标志：夹回去会让静置膝角 0 度的模型永远拖不动。

//   The draft is the pose the solve runs on and writes back into: one world transform per bone, in skeleton index
//   order. A refused constraint leaves it untouched (every check runs before the first rotation).
bool solve_internal_ik(const Skeleton &skeleton, const IkConstraint &constraint, std::vector<IkBoneTransform> &draft,
                       const IkPole &pole, const IkTurn &turn, IkSolveResult &result);

// 控制器那一格值要的那个转：值活在父骨空间里，世界空间的增量就是它按父骨当前朝向换一次基。
// 恒等（含浮点噪声量级的偏差）要的是"不驱动"，于是它落在 has 为假上。
IkTurn ik_turn_of_value(const Quat &value, const Mat4 &parent_world);

//   What the solver has paid for in this process: the skeleton hierarchies it built and the whole poses it copied.
//   A caller reports the difference it caused around its own frame.
struct IkSolveAccount {
    long long hierarchy_builds = 0;
    long long pose_copies = 0;
};
IkSolveAccount internal_ik_account();

}

export namespace mmdm {

struct IkDerivedChain {
    std::size_t ik_bone = 0;
    std::size_t target = 0;
    std::size_t links = 0;
    std::size_t limit_boxes = 0;
    int iterations = 0;
    std::string name;
};

struct IkDeriveReport {
    std::size_t ik_bones = 0;
    std::size_t constraints = 0;
    std::size_t links = 0;
    std::size_t limit_boxes = 0;
    std::vector<IkDerivedChain> chains;
};

bool ik_derive_constraints(const Skeleton &skeleton, std::vector<IkConstraint> &out, IkDeriveReport &report,
                           std::string &error);

}

export namespace mmdm {

//   The two sides an arm chain comes in: a side names the bones it is recognized by and the three names a planned chain
//   answers with, so it is a closed set here and every one of those names is spelled off the table below.
enum class ArmSide { Left, Right, kCount };

inline constexpr const char *kArmSideNames[] = {"left", "right"};
static_assert(std::size(kArmSideNames) == static_cast<std::size_t>(ArmSide::kCount));

inline const char *arm_side_name(ArmSide side) { return kArmSideNames[static_cast<std::size_t>(side)]; }

struct ArmSideNames {
    std::string constraint;
    std::string goal_controller;
    std::string pole_controller;
};

//   The three names one side's planned chain answers with: the constraint it carries and the two controllers its goal
//   and its pole stand on. A caller passes them to ik_set_key and the motion keeps them, so they are spelled once, here.
ArmSideNames arm_side_names(ArmSide side);

// 认出来的一条手臂链：链根是腕、末端是手首，肩在链之外；名字含捩的骨留在层级里，但不进链。
struct GeneratedArmChain {
    ArmSide side = ArmSide::Left;
    std::string arm_name, elbow_name, wrist_name, parent_bone;
    BoneIndex arm = -1, elbow = -1, wrist = -1;
    std::vector<std::string> twist_names;
    std::string constraint_name, goal_controller, pole_controller;
    // 两个控制器捕获在链根骨的父骨空间里的位置。
    Vec3 goal_rest, pole_rest;
    bool usable = false;
    // usable=false 时这一侧点名的理由：认不出什么、或者模型自带的东西挡住了哪一根骨。
    std::string refusal;
};

struct IkControllerPlan {
    // 看过的每一侧都在里面（可用的与点名拒绝的），所以「认不出的部位点名」有话说。
    std::vector<GeneratedArmChain> chains;
    std::vector<IkConstraint> constraints;
    std::size_t usable = 0;
};

//   Every bone one set of constraints moves by solving: the subtree below each of its links, the links themselves
//   included, ascending. Two plans that reach one bone are two writers of it, so both the refusal of a side and the
//   reading of an overlap ask this one walk.
std::vector<BoneIndex> ik_bones_under(const Skeleton &skeleton, const std::vector<IkConstraint> &constraints);

//   The same bones in the order a pose below the links is walked in: each bone before its own children, because a bone's
//   world is its parent's world times its own local. One bone named by two constraints stands here once.
std::vector<BoneIndex> ik_subtree_of(const Skeleton &skeleton, const std::vector<IkConstraint> &constraints);

// 只读模型：按标准骨名与层级认链、算极向量那一侧、拼约束与控制器（都不带键）。
// derived 是模型自己那一条派生：已经由它覆盖的骨一根都不碰。
void ik_plan_controllers(const Skeleton &skeleton, const std::vector<IkConstraint> &derived, IkControllerPlan &plan);

}

export namespace mmdm {

//   One chain's subtree: the constraint it belongs to, and every bone that constraint moves, each bone before its own
//   children.
struct IkChainCovered {
    std::string constraint;
    std::vector<BoneIndex> bones;
};

//   What one model's chains are, as the two halves that make them: the constraints its own PMX IK derives, and the arm
//   chains this tool plans for it. Both halves are a function of the skeleton alone, which is what lets one cell answer
//   every call about that asset.
struct IkChainPlan {
    std::vector<IkConstraint> derived;
    IkControllerPlan generated;
    //   The overlaps this plan names instead of deciding: two chains that reach one bone, or one chain whose goal or
    //   end stands where another one moves it. Each line names the chains by the name a caller passes and the bone they
    //   meet on, because the reader of a plan is the one who has to choose which of them to switch off.
    std::vector<std::string> overlaps;
    //   The bones each constraint moves when it solves, in the order a pose below its links is walked in. It is the same
    //   kind of fact as the rest of this plan - a function of the skeleton alone - so a reader that has to walk those bones
    //   asks here instead of building a hierarchy of its own.
    std::vector<IkChainCovered> covered;
};

//   One chain as a caller names it: the model's own IK bone, or the goal controller of an arm chain this tool planned.
//   The value's home is named by the goal itself - a bone's own key or a controller's own track - so goal_home only
//   says which of the two it is.
struct IkChain {
    std::string name;
    std::string constraint;
    bool from_the_model = true;
    std::string end_bone;
    std::string goal;
    IkGoalKind goal_home = IkGoalKind::kBone;
    std::string pole;
    std::string switch_bone;
    std::vector<std::string> bones;
    std::vector<std::string> twists;
    std::string capture_bone;
    Vec3 goal_rest;
    Vec3 pole_rest;
};

//   The chains a plan carries in one list: the half the model brings, then the half this tool plans, and one line per
//   side the plan could not recognize or overlap it names.
struct IkChainList {
    std::vector<IkChain> chains;
    std::vector<std::string> refused;
};

//   The chains one skeleton carries. False when the model's own IK cannot be derived at all, with the reason; a model
//   that carries no IK of its own is an empty derived half and not a failure. An overlap between chains is not a
//   failure: the plan names it in overlaps and stays the plan every reader of that model uses.
bool ik_plan_chains(const Skeleton &skeleton, IkChainPlan &out, std::string &problem);

//   The chain that produces one bone's local rotation on one frame, whichever of the two sources it comes from: the
//   model's own PMX IK, answered by the one walk the write gate and the reading share, or an arm chain this tool planned,
//   answered by that chain's own switch and the goal value it solves towards. One judgement, because a rotation key
//   written over a driven link is the same lost edit either way. A bone no chain drives, and a frame every chain that
//   does is switched off on, are both not driving.
struct IkDrivingChain {
    bool driving = false;
    bool from_the_model = true;
    //   The name a caller passes: the model's own IK bone, or the goal controller of a planned chain.
    std::string chain;
    std::string constraint;
    //   Where that chain pulls to: the IK bone's target, or the controller the planned chain solves towards.
    std::string goal;
    //   The bone whose IK track carries this chain's switch, which is the record a caller clears with ik_set_key.
    std::string switch_bone;
};
//   The plan is the one the evaluator solves with; nullptr answers the model's own half alone, which is the whole answer
//   for a model whose chains this build cannot plan.
IkDrivingChain ik_chain_driving_at(const ModelAsset &asset, const IkChainPlan *plan, const MotionValue &motion,
                                   FrameIndex frame, BoneIndex bone);

//   Whether a chain's goal carries a value on this frame: a goal that lives on a bone always does, because a bone stands
//   somewhere on every frame; a goal that lives on a controller only while its own track carries a key, its two ends
//   extrapolated the way a PMX IK bone's position is. The controller half, the write gate and the reading ask this one
//   question, so all three agree on which frames a chain runs on.
bool an_ik_goal_carries_a_value(const MotionValue &motion, const std::string &goal, bool the_goal_is_a_bone);

//   The two halves spelled as one list: the single place a chain is named, so the reading and every later call that
//   names one chain agree.
void ik_chains_of(const IkChainPlan &plan, IkChainList &out);

//   One controller a plan names that is not a bone - a planned chain's goal or its pole - with the bone its capture
//   stands in and the point there. That point is where the controller stands until the motion writes an offset of its
//   own, so this pair is the whole answer to "which controllers this model carries, and where".
struct PlannedController {
    std::string name;
    std::string capture_bone;
    Vec3 rest;
};

using PlannedControllers = std::vector<PlannedController>;

//   The plan's non-bone controllers in plan order: each usable arm chain's goal, then its pole. A name the plan names
//   twice stands here once, because a controller is one thing whatever names it.
void planned_controllers(const IkChainPlan &plan, PlannedControllers &out);

//   The one controller of that list a name stands for; null when the plan names none, and then no other place answers
//   for it either.
const PlannedController *named_controller(const PlannedControllers &planned, const std::string &name);

//   The chain one caller's token names: a chain's own name, and when two chains share that name the constraint's name
//   picks one. False with the reason when the token names none of them or leaves a tie standing.
bool ik_resolve_chain(const IkChainList &chains, const std::string &token, std::size_t &out, std::string &error);

//   哪个控制器属于哪条链，以及它站在那条链的哪一格：目标是 false、极向量是 true。一个计划之外的控制器没有链。
const IkChain *chain_naming_controller(const IkChainList &chains, const std::string &name, bool *pole);

//   The subtree one constraint of this plan moves, walked root first; null when the plan names no such constraint.
const std::vector<BoneIndex> *ik_covered_bones(const IkChainPlan &plan, const std::string &constraint);

//   The constraint one name of this plan carries, in the half its own PMX IK derives or in the half this tool plans.
const IkConstraint *ik_constraint_named(const IkChainPlan &plan, const std::string &name);

//   一次调用点名一条链时说的那个名字：链自己的名字，两条链同名时说约束的名字。
std::string ik_chain_token(const IkChainList &chains, const IkChain &chain);

//   Whether this frame drives one chain: its switch says on and its goal stands here. The switch is the motion's own IK
//   track for the bone the chain reports, so a track with no key at all says on, and a goal that lives on a bone stands
//   on every frame. Every reader of "is this chain driven here" asks this one question.
bool ik_chain_driven_at(const IkChain &chain, const MotionValue &motion, FrameIndex frame);

//   The bone whose IK track carries one constraint's switch: the IK bone of a chain the model derives, the end bone of a
//   chain this tool planned. A chain's write and its solve read this one name, and a track with no key at all says on.
const std::string &ik_switch_bone_name(const IkConstraint &constraint);

//   The controller one constraint's goal stands on: the bone itself for a bone goal (a bone is its own controller), the
//   controller's name for a controller goal, and empty for a point goal, which has none.
std::string ik_constraint_controller_name(const IkConstraint &constraint);

}

export namespace mmdm {

inline std::string ik_trim(const std::string &text) {
    std::size_t begin = 0, end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t' || text[begin] == '\r'))
        ++begin;
    while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t' || text[end - 1] == '\r'))
        --end;
    return text.substr(begin, end - begin);
}

}

export namespace mmdm {

//   One link a trial turned, as the solver left it: the world matrix and the local that decomposes out of it are the pair
//   a key is written from. limited says this link's own limit box moved the answer on the way, so a residual read off a
//   pose like this one is a limit's doing and not a solver's.
struct IkTrialLink {
    BoneIndex bone = -1;
    Mat4 world;
    Mat4 local;
    bool limited = false;
};

//   One chain of a model's own PMX IK solved towards a world point of the caller's own instead of the one the action puts
//   there: what it came to, how many rounds it took, and the links it turned in the order the constraint lists them.
struct IkTrialSolve {
    bool ok = false;
    std::string problem;
    IkSolveOutcome outcome = IkSolveOutcome::kInvalid;
    int loops = 0;
    std::vector<IkTrialLink> links;
};

//   How a chain that was solved by turning its links reads as an outcome. The reach is read off the goal the caller asked
//   for rather than the point a clamp pulled the solve towards; a solve that settled on its own best round is converged
//   whatever its residual is, because how far it got is the residual's answer and a limit box that stopped it says so in
//   limited; only a solve that spent every round it had without settling reads stalled.
IkSolveOutcome ik_trial_outcome(float residual, float requested_root_to_goal, float chain_length, bool settled);

}

export namespace mmdm {

std::vector<IkBoneTransform> ik_rest_world_pose(const Skeleton &skeleton);

TextBuilder &ik_bone_label(TextBuilder &line, const Skeleton &skeleton, BoneIndex bone);

}

// 故意不判 pose.rotate != pose.anim_rotate（没有表示枠记录的骨默认 1=开）。

export namespace mmdm {

struct SampledIk;
struct SampledMotion;
class MotionSampler;

// 一条通道一条曲线。骨骼键四条（平移 x/y/z、旋转），相机键六条（注视点 x/y/z、旋转、距离、视场）；
// 形态键没有插值，不在这里。两条闭集各一份，参数表、写入点与拒绝都读同一份。
enum class BoneCurveChannel { TranslationX, TranslationY, TranslationZ, Rotation };
enum class CameraCurveChannel { LookAtX, LookAtY, LookAtZ, Rotation, Distance, Fov };

constexpr std::size_t kBoneCurveChannelCount = 4;
constexpr std::size_t kCameraCurveChannelCount = 6;

const char *bone_curve_channel_name(BoneCurveChannel channel);
const char *camera_curve_channel_name(CameraCurveChannel channel);
std::vector<std::string> bone_curve_channel_names();
std::vector<std::string> camera_curve_channel_names();

// 通道与它那条曲线的那一格只有这一处映射：读键、写键与 data 声明都从这里取。
InterpolationCurve &bone_curve_of(BoneKeyframe &key, BoneCurveChannel channel);
const InterpolationCurve &bone_curve_of(const BoneKeyframe &key, BoneCurveChannel channel);
InterpolationCurve &camera_curve_of(CameraKeyframe &key, CameraCurveChannel channel);
const InterpolationCurve &camera_curve_of(const CameraKeyframe &key, CameraCurveChannel channel);

enum class ControllerKind { Missing = 0, Bone, Controller };

struct ControllerPlace {
    ControllerKind kind = ControllerKind::Missing;
    // Bone 时是那根骨的下标；其他时候是 -1。
    BoneIndex bone = -1;
};

//   「这个名字是不是一根骨」只有这一处判定：名字同时是一根形变骨时值住在骨键里；否则它是计划认得的那个
//   非骨控制器（值住在它自己那份控制器轨道里，没写过就是零偏移），两处都问到就是 Missing。每一个按名字读写
//   一根键的地方都从这里问，因为「这个名字说的是哪一种主语」不能有第二份答案。
ControllerPlace locate_controller(const Skeleton &skeleton, const PlannedControllers &planned, const std::string &name);

struct ControllerReading {
    ControllerPlace place;
    // 这一帧有没有这个控制器自己的键（「这一帧由控制器驱动」就是它）。
    bool has_key = false;
    // 住处的值：骨型是那根骨键的平移（VMD 同义，相对静置），非骨是相对 rest 的偏移（父骨空间）。
    Vec3 value;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
    // 名字是骨、动作里又有一条同名的控制器轨道：两处来源。读的是骨键那一份，这里把它说出来。
    bool shadowed = false;
    std::string parent_bone;
    Vec3 rest;
};

//   Where this name stands, and the value it holds there. A caller that already samples this model hands that
//   sampler over instead of paying for a second one; the sample is the same bytes either way.
ControllerReading read_controller_value(const ModelAsset &asset, const MotionValue &motion,
                                        const PlannedControllers &planned, const std::string &name, FrameIndex frame,
                                        const MotionSampler *sampler = nullptr);

//   \u6a21\u578b\u81ea\u5e26 IK \u7684\u5f00\u5173\uff08Motion::ik_tracks\uff09\uff1a\u4e00\u6b21\u8bfb\u3001\u4e00\u6b21\u5199\uff0c\u90fd\u662f\u8fd9\u4e00\u4efd\u3002
struct IkSwitchReading {
    bool bone_found = false;
    bool is_ik_bone = false;
    std::string bone;
    FrameIndex frame = 0;
    bool has_key = false;
    bool enabled = true;
};

IkSwitchReading read_ik_switch(const ModelAsset &asset, const MotionValue &motion, const std::string &bone,
                               FrameIndex frame);

// 这一帧这条骨上的旋转键会被哪一条模型自带 IK 盖掉（写入者守门用的是同一处判定）；-1 = 没有。
BoneIndex ik_bone_driving(const Skeleton &skeleton, const SampledIk &switches, BoneIndex bone);

//   The same answer for one bone of one motion at one frame, read off the skeleton's own link index and that motion's
//   switches: a call about a single bone asks about that bone's links instead of filling a switch table for every bone.
BoneIndex ik_bone_driving_at(const ModelAsset &asset, const MotionValue &motion, FrameIndex frame, BoneIndex bone);

constexpr double kRotationDegenerateNorm = 1.0e-6;
bool rotation_is_degenerate(const Vec4 &q);

}

export namespace mmdm {

struct SampledBoneMotion {
    bool has_keys = false;
    Vec3 translate;
    Quat rotate;
};

struct SampledIk {
    std::vector<char> enabled;

    void resize(const ModelAsset &asset) { enabled.assign(asset.skeleton.bones.size(), 1); }
};

struct SampledMotion {
    std::vector<SampledBoneMotion> bones;
    std::vector<float> morph_weights;
    SampledIk ik;

    void resize(const ModelAsset &asset) {
        bones.assign(asset.skeleton.bones.size(), SampledBoneMotion{});
        morph_weights.assign(asset.morphs.size(), 0.0f);
        ik.resize(asset);
    }
};

bool ik_switch_on(const SampledIk &switches, BoneIndex ik_bone);

//   The IK switches alone: the one cell an answer about "does the model's own IK drive this bone" reads, filled from
//   the IK tracks without sampling a bone or a morph.
void ik_switches_at(const ModelAsset &asset, const MotionValue &motion, FrameIndex frame, SampledIk &out);

//   One IK track's switch at one frame; a track with no key at all says on, which is what a motion that never wrote that
//   switch means.
bool ik_switch_at(const IkTrackValue &track, FrameIndex frame);

//   One morph track's weight at one frame, off that track's own keys: the whole-pose sample and a writer that has to
//   name the weight of a frame read the same curve here.
float morph_weight_at(const MorphTrackValue &track, FrameIndex frame);

// 非骨控制器的值：与骨键同义（相对捕获位置 rest 的偏移，活在父骨的空间里）。
struct SampledController {
    bool has_keys = false;
    Vec3 offset;
    Vec4 rotation{0.0f, 0.0f, 0.0f, 1.0f};
};

// 按名字找一条控制器轨道（找不到 = nullptr）。这个名字是不是一根骨不在这里判。
const ControllerTrackValue *find_controller_track(const MotionValue &motion, const std::string &name);

// 这一帧控制器的值：读这条键自己的四条曲线（与骨采样同一处映射，也读同一份候选），平移逐通道线性、旋转 slerp，
// 两头取最近的那个键。轨道在、键一个都没有 = has_keys false 与零偏移。False = 动作里没有这条轨道。
bool sample_controller_track(const MotionValue &motion, const std::string &name, FrameIndex frame,
                             SampledController *out, const GestureOverrideCurve *candidate = nullptr);

struct ControllerWorld {
    Vec3 position;
    Quat rotation;
};

// 解到世界：捕获位置与父骨这一帧的世界变换都由调用方给（捕获骨空 = 单位阵）。
ControllerWorld controller_in_world(const Vec3 &rest, const SampledController &value, const Mat4 &parent_world);

class MotionSampler {
  public:
    //   The two things one sampling call reads: the asset the bone and morph names land on, and the motion value
    //   the keys come from. Both are borrowed, so the caller keeps them where the sampler can read them.
    MotionSampler(const ModelAsset &asset, const MotionValue &motion);

    //   The whole pose: every track the motion carries is sampled.
    void sample(FrameIndex frame, SampledMotion &out) const;

    //   One bone: only the track that carries that bone is sampled.
    SampledBoneMotion bone_at(FrameIndex frame, BoneIndex bone) const;

    //   The curves one candidate key gives, taken as a copy for the samples this sampler hands out. It is not part of
    //   what a sampler is built from, so a candidate that moves reads through the sampler the beat already has.
    void hold_curves(const GestureOverrideCurve &curves) { curves_ = curves; }

    //   The candidate curve one row's key gives, or nothing: the one judge of which draft belongs to which name, so a
    //   bone's sample and a controller's ask the same cell.
    const GestureOverrideCurve *curves_of(const std::string &name) const {
        return curves_.holds() && !curves_.on_camera && curves_.name == name ? &curves_ : nullptr;
    }

  private:
    const ModelAsset &asset_;
    const MotionValue &motion_;
    GestureOverrideCurve curves_;
    std::vector<int> bone_track_bone_;
    std::vector<int> morph_track_morph_;
};

struct SampledCamera {
    bool has_keys = false;
    CameraParameters camera;
};

//   The camera key pair's own six curves, with the channels a candidate key gives put in their place.
SampledCamera sample_camera(const PersistentKeyMap<CameraKeyframe> &keys, FrameIndex frame,
                            const GestureOverrideCurve *curves = nullptr);

}

export namespace mmdm {

//   The record stream one motion value writes: one list per class, each already in the value's own order (frame
//   ascending, and the records of one frame in the order the value carries them), so the writer adds no order of
//   its own and an edit history cannot reach the bytes.
struct VmdDraft {
    std::string model_name;
    std::vector<io::VmdBoneKey> bone_keys;
    std::vector<io::VmdMorphKey> morph_keys;
    std::vector<io::VmdCameraKey> camera_keys;
    std::map<FrameIndex, std::vector<std::pair<std::string, bool>>> ik_frames;

    io::VmdFile to_vmd_file() const;
};

io::VmdBezier to_vmd_curve(const InterpolationCurve &curve);

//   一块镜头键落字节只有这一处拼法：写一份动作的镜头轨与只导镜头轨那一道门读的是同一个它。
io::VmdCameraKey to_vmd_camera_key(const CameraKeyframe &keyframe, const Vec3 &hint);

//   A track's keys as VMD records: each key's euler is decomposed against the one before it, so the numbers keep the
//   branch they were read from instead of jumping when a turn crosses a half-turn.
std::vector<io::VmdCameraKey> camera_keys_as_vmd(const std::vector<CameraKeyframe> &camera_keys);

constexpr std::size_t kCurveChannelCount = 4;
using KeyCurveBytes = std::array<std::uint8_t, 4>;
using KeyCurves = std::array<KeyCurveBytes, kCurveChannelCount>;

constexpr KeyCurves kDefaultInsertedKeyCurves = {
    {{20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}, {20, 20, 107, 107}}};

KeyCurves curves_of_key(const io::VmdBoneKey &key);
void set_curves(io::VmdBoneKey &key, const KeyCurves &curves);
KeyCurves curves_of_key(const BoneKeyframe &key);
void set_curves(BoneKeyframe &key, const KeyCurves &curves);

//   One motion value, the name the file carries for the model it moves, and the camera track that rides along in
//   the same file: everything the record stream is a function of.
VmdDraft draft_from_motion(const MotionValue &motion, const std::string &model_name,
                           const std::vector<CameraKeyframe> &camera_keys);

}
