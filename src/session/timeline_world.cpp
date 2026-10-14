//
#include "session/timeline.h"

#include "core/physics_stepper.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"   // 点名要一份编辑数据摘要（经摘要算子：本仓唯一按请求算内容摘要的地方）
#include "session/phase_ledger.h"   // 分相累计（谁会出现在读数里由那八个相位名说完）
#include "io/json_writer.h"
#include "io/nanoem_support.h"   // io::read_binary_file（读源动作的**原始字节**：自检的判据那一半）
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"   // profile_source_sha256：会话交给导出的那个摘要只有这一处实现
#include "report/digest.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>


#include "session/timeline_internal.h"

namespace mmdm {
namespace gui {

// 这一对函数就是那条缝的全部：**从名字到答案**只有这里做一次，答案之后只被读。
// 不认识的名字**不**退回缺省（拼错一个字母就静默按导出预览跑，是最坏的一种帮忙）：返 false，
// 由调用方点名拒绝、什么都不做。
bool world_start_point_for(const std::string &preview, WorldStartPoint *out) {
    if (preview == kPreviewExport) {
        if (out != nullptr) *out = WorldStartPoint::StartFrame;
        return true;
    }
    if (preview == kPreviewRealTime) {
        if (out != nullptr) *out = WorldStartPoint::CurrentState;
        return true;
    }
    return false;
}

std::string world_start_point_text(WorldStartPoint point) {
    return point == WorldStartPoint::CurrentState ? std::string("current-state") : std::string("start-frame");
}

// 重建理由的人话：读数与日志都读它，不读枚举、也不读散文。
std::string world_rebuild_reason_text(WorldRebuildReason reason) {
    switch (reason) {
    case WorldRebuildReason::FrameRewound: return std::string("frame-rewound");
    case WorldRebuildReason::InputsChanged: return std::string("world-inputs-changed");
    case WorldRebuildReason::SameFrameRerun: return std::string("same-frame-rerun");
    case WorldRebuildReason::None: break;
    }
    return std::string("none");
}

namespace {

// 反证开关（**只有反证会设它**）：$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT 点名三条重建判定中的一条，
// 这一条就当场失效。
//
// 为什么必须是开关而不是"改坏了再编译"：判定住在产品代码里，改坏再编译只能证明"改坏了会红"，不能证明
// 判据分辨得出来；开关让同一个二进制上**只有一条**判定失效，于是正控与反证读的是同一份代码、同一条
// 读数。没设 / 不认识的取值 = 三条全有效（一个拼错的开关不许悄悄改变世界的组成）。
WorldRebuildReason weakened_rebuild_judgment() {
    const char *text = std::getenv("MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT");
    if (text == nullptr) return WorldRebuildReason::None;
    const std::string name(text);
    if (name == "frame-rewound") return WorldRebuildReason::FrameRewound;
    if (name == "world-inputs-changed") return WorldRebuildReason::InputsChanged;
    if (name == "same-frame-rerun") return WorldRebuildReason::SameFrameRerun;
    return WorldRebuildReason::None;
}

}  // namespace

ExportWorldPolicy::ExportWorldPolicy(WorldStartPoint start)
    : start_(start), weakened_(weakened_rebuild_judgment()) {}

// 三条重建判定（导出预览那一侧的唯一一份实现）。步进器只交读数（core/physics_stepper.h 的
// PhysicsWorldReadings），判定与"请求重建"都在这里 —— 谁把它们搬回物理层，同一条缝就有两处答案。
WorldRebuildReason ExportWorldPolicy::rebuild_reason(const PhysicsStepper &stepper, FrameIndex target,
                                                    std::uint64_t wanted_inputs_digest) const {
    const PhysicsWorldReadings readings = stepper.readings();
    // 世界还没站到任何一帧上（还没建起来）：建世界是步进器自己的事，不是"重建"的判定。
    if (readings.world_frame < 0) return WorldRebuildReason::None;
    WorldRebuildReason reason = WorldRebuildReason::None;
    // ① 帧号倒回去了。**世界的起点是当前状态时不算**：往回擦是世界自己接着走，把它当回溯就是每次
    //    往回擦都白扔一次世界状态 —— 而那正是那条路要留住的东西。
    if (starts_over() && target < readings.world_frame) {
        reason = WorldRebuildReason::FrameRewound;
    } else if (wanted_inputs_digest != readings.built_inputs_digest) {
        // ② 世界输入水印换了（同一帧号换 profile / N / 重力 / 实例摆位）。没有起点条件：两种都算 ——
        //    拿着上一份输入的动量继续跑，读的人看不出自己拿到的不是他要的那个世界。
        reason = WorldRebuildReason::InputsChanged;
    } else if (target == readings.world_frame && readings.steps != readings.steps_at_frame_begin) {
        // ③ 同一帧号再来一次，而世界已经走过 substep：世界带着历史，重跑不可能逐位相同。
        //    反过来：世界一步都没走 ⇒ 不重建（"再要一次同一帧"本身不是回溯）。
        reason = WorldRebuildReason::SameFrameRerun;
    }
    // 反证开关：只让点名的那一条失效（判据的正控与反证因此读的是同一份代码）。
    if (reason != WorldRebuildReason::None && reason == weakened_) return WorldRebuildReason::None;
    return reason;
}

WorldRebuildReason ExportWorldPolicy::apply(PhysicsStepper &stepper, Scene &scene, FrameIndex target,
                                            std::uint64_t wanted_inputs_digest) {
    const WorldRebuildReason reason = rebuild_reason(stepper, target, wanted_inputs_digest);
    if (reason == WorldRebuildReason::None) return reason;
    const PhysicsWorldReadings before = stepper.readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = before.world_frame;                 // 重建之前世界停在哪一帧
    note.previous_inputs_digest = before.built_inputs_digest; // 旧世界是哪一份输入建起来的
    note.wanted_inputs_digest = wanted_inputs_digest;         // 这一次要的是哪一份
    // 显式请求：步进器不自己判"要不要"，它只执行被告知的那个决定。
    stepper.request_rebuild(target, note);
    return reason;
}


// 测试注入（判据的开关，不是产品行为）：在点名的帧上换一处世界输入，让「世界输入水印换了必须
// 重建」这条判定在导出预览这条路上真的可达。生产路径上换一处世界输入 = 换一次会话，所以它不可达 ——
// 没有这条缝，那条判定只有文字判据、没有会红的反证。
//
// 只认点名的那几个名字：不认识的取值一律按没设处理（不许悄悄改变世界的组成）。
void TimelineSession::apply_world_input_injection(FrameIndex frame) {
    if (inject_world_input_frame_ < 0 || frame != inject_world_input_frame_) return;
    if (injected_world_input_) return;
    injected_world_input_ = true;
    if (inject_world_input_mode_ == "none") return;
    PhysicsWorldInputSwap swap;
    if (inject_world_input_mode_ == "gravity") {
        swap.has_gravity = true;
        swap.gravity = world_profile_.gravity;
        swap.gravity.y += 20.0f;
        world_profile_.gravity = swap.gravity;
    } else if (inject_world_input_mode_ == "profile-identity") {
        swap.has_profile_identity = true;
        swap.profile_identity = world_profile_.name + "+injected";
        world_profile_.name = swap.profile_identity;
    } else {
        return;
    }
    owned_stepper_->inject_world_inputs(swap);
    log_.push_back("[WARN] timeline: $MMDM_TIMELINE_INJECT_WORLD_INPUT=" + inject_world_input_mode_ +
                   " is injected at frame " + std::to_string(frame) +
                   ": ONE world input of this session is deliberately changed, so the export policy must see a"
                   " different world-input watermark and rebuild the world. This is a TEST INJECTION"
                   " (counter-proof of the world-input rebuild judgment), not a normal path.");
}

// 世界种子的暂态（预滚两段）：世界的起点那**一个**答案在这里变成两段长度。为什么只有这一处：
// 「导出那份从起始帧的姿态起、跑完预滚」与「实时那份不带暂态」是这两份预览的定义，而定义只有一处；
// 交给物理层的只有两段长度，所以 physics/ 与 core/ 里一个模式名都不需要出现。
//
// 它**不进**世界输入水印（physics/physics_inputs.h 里写了为什么）：那两段是"这一份 profile 说世界该
// 怎么种"的属性，而"这一次建法带不带暂态"是每条策略的建法常数。混进水印会让"切到导出再切回实时"
// 之后的第一次点名读看见"输入换了"而重建世界 —— 那正好打红"切回实时接着那份世界继续走"。
SeedPreroll seed_preroll_for(WorldStartPoint start, const PhysicsProfile &profile) {
    SeedPreroll seed;
    if (start == WorldStartPoint::StartFrame) {
        seed.blend_steps = profile.preroll.blend_steps;
        seed.hold_steps = profile.preroll.hold_steps;
    }
    return seed;
}

// 把这一次的种子暂态交给步进器（0/0 = 不带）。没有步进器（profile none）时没有世界可建，什么都不用说。
void TimelineSession::apply_seed_preroll() {
    if (owned_stepper_ == nullptr) return;
    const SeedPreroll seed = seed_preroll_for(world_policy_.start(), world_profile_);
    owned_stepper_->set_seed_preroll(seed.blend_steps, seed.hold_steps);
}

std::uint64_t TimelineSession::wanted_world_inputs_digest() const {
    // 没有物理世界（profile none）时没有水印可比：空步进器的读数里那一格恒为 0，这里也答 0 ——
    // 两把尺子都不存在时不许造一个"看起来比过了"的数出来。
    if (owned_stepper_ == nullptr) return 0;
    return physics_world_digest(resolve_physics_inputs(world_profile_, request_.substeps), scene_);
}

WorldRebuildReason TimelineSession::advance_world_policy(FrameIndex seed_frame) {
    if (owned_stepper_ == nullptr) return WorldRebuildReason::None;
    apply_world_input_injection(seed_frame);
    // 先说明"这一次建世界带不带种子的暂态"，再让策略判要不要建：步进器在下一次 begin_frame 里
    // 用到的就是刚刚交下来的那两段（第一条帧上世界还不存在时建起来的那一次也一样）。
    apply_seed_preroll();
    const WorldRebuildReason reason =
        world_policy_.apply(*owned_stepper_, scene_, seed_frame, wanted_world_inputs_digest());
    // 那条缝上流过的请求数（读数用）：apply() 真的请求了才 +1（None = 没有请求，什么都没流过去）。
    if (reason != WorldRebuildReason::None) rebuild_requests_++;
    return reason;
}

//   切换这一格落到**世界**那一侧。两件事分开写，因为它们对世界做的是两件不同的事：
//
//   * 切到导出（世界的起点 = 起始帧）：世界作废（world_frame_ = -1），然后走 seek_world 那条**既有**
//     的重放路 —— 那是"从起始帧连续跑到目标帧"的唯一实现。重建本身不是在这里判的：重放的第一帧上，
//     导出策略照它那三条判定看见"帧号倒回去了"（旧世界还在那一帧上，而这一趟从起始帧开始），于是
//     自己显式请求重建。谁要是把那个判定抄到这里，同一条缝就有两处答案。
//   * 切回实时（世界的起点 = 当前状态）：**什么都不做** —— 世界带着它此刻的状态继续走。切回来不是
//     重建、也不是回退；那正是这条路要留住的东西。
//
//   两样**记账**跟着换：帧缓存的那些答案与"每一帧最后一次看到的摘要"，它们的前提都是"这一帧的字节
//   只由帧号决定"（只有导出那份成立）。换过世界那一份之后，同一个帧号给出另一份字节是**正当的**，
//   留着旧账会把正当的读数判成故障（frame_mismatch）或交回上一份世界的字节。
PreviewSwitchReadings TimelineSession::switch_preview(WorldStartPoint point) {
    PreviewSwitchReadings readings;
    readings.to = world_start_point_text(point);
    readings.from = world_start_point_text(world_policy_.start());
    if (evaluator_ == nullptr) {
        readings.problem = "[FAIL] timeline: there is no session to switch the preview of (open it first)";
        return readings;
    }
    const FrameIndex frame =
        static_cast<FrameIndex>(display_frame_ >= 0 ? display_frame_ : request_.start_frame);
    if (!frame_in_live_range(frame)) {
        readings.problem = out_of_range_text(frame);
        return readings;
    }
    readings.frame = frame;
    readings.has_world = owned_stepper_ != nullptr;
    readings.world_existed_before = world_frame_ >= 0;
    readings.world_frame_before = world_frame_;
    readings.evaluations_before = evaluations_;
    readings.rewinds_before = rewinds_;
    const long long requests_before = rebuild_requests_;
    if (owned_stepper_ != nullptr) readings.steps_before = owned_stepper_->readings().steps;

    // 答案换成新的那一个：这一行之后 world_starts_over() 说的就是新答案（回溯那一支、编辑之后那一支
    // 与帧缓存的取舍问的都是它）。
    world_policy_ = ExportWorldPolicy(point);
    meta_.world_start = world_start_point_text(point);
    // 换了世界那一份 ⇒ "每一帧最后一次看到的字节"那份记账不再属于这一份（它的前提是帧号决定字节）。
    frames_.clear();

    if (point == WorldStartPoint::StartFrame) {
        // 按帧号作答的那些答案属于**上一份**世界：清掉它们，然后走重放那条路（重建由策略请求）。
        cache_.clear();
        world_frame_ = -1;
        world_results_stale_ = false;
        const TimelineFrameSample &sample = go_to(frame);
        if (!last_error_.empty()) {
            readings.problem = last_error_;
            return readings;
        }
        readings.replayed = true;
        readings.replay_from = static_cast<FrameIndex>(request_.start_frame);
        readings.replay_to = frame;
        readings.rebuild_reason = sample.world_rebuild_reason;
    }

    readings.world_frame_after = world_frame_;
    readings.evaluations_after = evaluations_;
    readings.rewinds_after = rewinds_;
    readings.rebuild_requests = rebuild_requests_ - requests_before;
    readings.rebuilt = readings.rebuild_requests > 0;
    if (owned_stepper_ != nullptr) readings.steps_after = owned_stepper_->readings().steps;
    readings.ok = true;
    readings.text =
        std::string(point == WorldStartPoint::StartFrame
                        ? "the world was REBUILT synchronously and ran continuously from the start frame " +
                              std::to_string(request_.start_frame) + " to frame " + std::to_string(frame) +
                              " (the pre-roll is part of that world's seed)"
                        : "the world was KEPT (it carries the state it has: nothing was reseeded, nothing was"
                          " replayed, the world frame did not move)") +
        " | world_rebuilt=" + (readings.rebuilt ? "1" : "0") +
        " rebuild_requests=" + std::to_string(readings.rebuild_requests) +
        " rebuild_reason=" + readings.rebuild_reason +
        " replayed=" + (readings.replayed
                            ? (std::to_string(readings.replay_from) + "->" + std::to_string(readings.replay_to))
                            : std::string("none")) +
        " world_frame=" + std::to_string(readings.world_frame_before) + "->" +
        std::to_string(readings.world_frame_after) +
        " stepper_steps=" + std::to_string(readings.steps_before) + "->" +
        std::to_string(readings.steps_after) +
        " evaluations=" + std::to_string(readings.evaluations_before) + "->" +
        std::to_string(readings.evaluations_after) +
        " rewinds=" + std::to_string(readings.rewinds_before) + "->" +
        std::to_string(readings.rewinds_after) +
        " has_world=" + (readings.has_world ? "1" : "0") +
        " world_start=" + readings.to;
    log_.push_back("[INFO] timeline: preview switch (world start " + readings.from + " -> " + readings.to + "): " +
                   readings.text);
    return readings;
}

//   重置物理：在**游标那一帧**重新播种（丢弃历史）、接着往下走。**不改动作、不改帧号、不进撤销栈**。
//
//   为什么是**游标**那一帧，而不是"世界碰巧停在哪一帧"：会话此刻站在哪一帧才是"当前帧"，而世界可能
//   落在后头（只挪了游标、还没点名要过读 —— 那种时候游标 5、世界 0）。用户按这一下要的是"从我现在看的
//   这一帧重新开始"，所以种子取的是**游标那一帧发布的姿态**：请求记在游标那一帧上，紧接着的那一次求值
//   把那一帧的姿态发布出来，请求就在那一次 begin_frame 里执行 —— 中间那些帧一帧都不跑（不重放 0..F）。
//
//   世界还没站到任何一帧上（world_frame_ < 0，还没建过）时照同一个规矩种：那一下就是"在这一帧把世界
//   建起来"，没有历史可丢，读数里 world_frame=-1->F 如实说出来。没有世界可建（profile none）照旧具名拒绝。
//
//   它是**一条显式重建请求**流过那条缝：这里不判"要不要重建"（那是导出策略的回答），只是有人点名要了
//   这一次。请求在**下一次 begin_frame** 执行（世界的种子是求值器为那一帧发布的姿态，早一步读到的是
//   上一帧留在通道里的那一份）；紧接着那一次求值就把这一帧走完 —— 于是"接着往下走"是这一条命令里
//   真的发生的事，不是一句承诺。
//
//   种子带不带暂态也在这条命令里说一次（apply_seed_preroll）：实时那份**不跑预滚**，所以重置那一趟重建
//   从这一帧的姿态起、一个预滚子步都不跑（步数账落到 N，不是 220+N）。
//
//   这一笔工时算在**实时世界自己那一拍**（Phase::RealTimeWorldAdvance）上，不算在"重放"那一相里：
//   这里没有从起始帧重放任何东西（游标没动、起始帧没参与），记成重放会让读那一相的人以为又重放了一遍。
PhysicsResetReadings TimelineSession::reset_physics() {
    PhysicsResetReadings readings;
    if (evaluator_ == nullptr) {
        readings.problem = "[FAIL] timeline: there is no session to reset the physics of (open it first)";
        return readings;
    }
    if (owned_stepper_ == nullptr) {
        readings.problem = "this session has no physics world at all (profile 'none' -> an empty stepper):"
                           " there is nothing to reseed. Nothing was done.";
        return readings;
    }
    // 在哪一帧重新播种 = **游标那一帧**（会话此刻站着的那一帧）。世界落后时它就是"把世界带到你看着的
    // 这一帧、在这一帧新种下"，而不是在世界碰巧停着的那一帧上种。
    const FrameIndex frame = static_cast<FrameIndex>(display_frame_ >= 0 ? display_frame_ : request_.start_frame);
    if (!frame_in_live_range(frame)) {
        readings.problem = out_of_range_text(frame);
        return readings;
    }
    readings.frame = frame;
    readings.world_frame_before = world_frame_;
    readings.evaluations_before = evaluations_;
    readings.steps_before = owned_stepper_->readings().steps;

    // 这一次建世界**不带种子的暂态**（实时那一份的规矩）：同一个答案 seed_preroll_for，物理层不知道有模式。
    apply_seed_preroll();

    // 那一条请求（显式、带它自己核得过来的事实）：
    const PhysicsWorldReadings before = owned_stepper_->readings();
    PhysicsWorldRebuildNote note;
    note.previous_frame = before.world_frame;                  // 重建之前世界停在哪一帧
    note.previous_inputs_digest = before.built_inputs_digest;   // 旧世界是哪一份输入建起来的
    note.wanted_inputs_digest = wanted_world_inputs_digest();   // 这一次要的是哪一份
    owned_stepper_->request_rebuild(frame, note);
    readings.requests = true;
    rebuild_requests_++;
    readings.rebuild_requests = 1;

    // 这一笔工时与常驻那一拍记在同一相里（都是"实时世界自己的推进"，都不是重放）。
    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        evaluator_->evaluate(scene_, frame);   // 请求在这里执行（种子 = 这一帧发布的姿态），并照常走完这一帧
        evaluations_++;
        // 新世界的那一份结果是另一次求出来的 ⇒ 身份走一格。这一笔里**不算**这一帧的内容摘要：
        // 重新播种本身不是一次"有人要看那 64 位"，谁要谁点名。
        content_sequence_++;
    }
    world_frame_ = static_cast<int>(frame);
    world_results_stale_ = false;
    // 其余帧那份"最后一次看到的字节"属于**被丢掉的那个世界**；
    // 这一帧的这一份由紧接着的点名现算 —— 这里没有人在要它。
    frames_.clear();
    readings.world_frame_after = world_frame_;
    readings.evaluations_after = evaluations_;
    readings.requests_total = rebuild_requests_;
    readings.steps_after = owned_stepper_->readings().steps;
    readings.ok = true;
    readings.text = "the world was DISCARDED and reseeded at frame " + std::to_string(frame) +
                    " (from that frame's own pose - the frame the session stands on, frame number unchanged)" +
                    " and it carried on: this frame's physics was taken on that frame again" +
                    " | reseeded_at=" + std::to_string(frame) +
                    " rebuild_requests=" + std::to_string(readings.rebuild_requests) +
                    " requests_total=" + std::to_string(readings.requests_total) +
                    " world_frame=" + std::to_string(readings.world_frame_before) + "->" +
                    std::to_string(readings.world_frame_after) +
                    " stepper_steps=" + std::to_string(readings.steps_before) + "->" +
                    std::to_string(readings.steps_after) +
                    " evaluations=" + std::to_string(readings.evaluations_before) + "->" +
                    std::to_string(readings.evaluations_after) +
                    " world_start=" + world_start_point_text(world_policy_.start());
    log_.push_back("[INFO] timeline: reset physics: " + readings.text);
    return readings;
}

bool TimelineSession::world_stands_on_the_cursor() const {
    // 四个条件缺一不可：没有物理世界（profile none）就没有东西可以推；没有模型就没有世界；
    // 世界不站在游标那一帧上时接着走的是**另一帧**（那是把世界拖到你没在看的地方，不是常驻）；
    // 而"求值器手里那份还算数"被作废过（一次编辑之后 —— refresh_after_edit 写下的那一格）时也不许推：
    // 常驻那条口子绝不能与那一格打架。它的修法是**点名要一次读**（那一次读按导出策略把世界在同一帧上
    // 重新种下来），而不是让常驻把那一帧悄悄继续走一遍。
    return owned_stepper_ != nullptr && !scene_.models.empty() && world_frame_ >= 0 &&
           world_frame_ == display_frame_ && !world_results_stale_;
}

// 实时预览那一侧的常驻推进：一帧的物理量，走完把这一帧的结果重新算出来。它是"**一次续走**"那一半；
// 「一次点名」那一半由窗口做（这一拍的世界要交给窗口，移交本来就按需、而且有计数可读）。
//
// 为什么步长与 N 直接用 meta_ 里那两个数：它们就是装载时交给求值器与步进器的那一份（resolve_physics_inputs
// 的答案），所以"步长只能是 1/(30*N)"在这一处不是重新算一遍，而是**同一份**；越界的步长仍然由步进器
// 那条既有的守卫（bad-step-seconds）挡下，这里不许另立一条尺子。
//
// 为什么**不**顺手更新 frames_（"这一帧最后一次看到的摘要"）：那要走 digest_frame()，而它记在
// 求值重放那一相里 —— 常驻那一笔的耗时必须有自己的名字，不许被记成重放（那条结论会被这一笔污染）。
// 要画的那批字节由**点名**那一步（窗口的装配）现算并自己记账，两条路各自成立。
bool TimelineSession::continue_the_world_one_beat() {
    if (!world_stands_on_the_cursor()) return false;
    const FrameIndex frame = static_cast<FrameIndex>(world_frame_);
    bool advanced = false;
    {
        PhaseTimer timer(Phase::RealTimeWorldAdvance);
        owned_stepper_->continue_substeps(scene_, meta_.substeps, meta_.step_seconds);
        advanced = owned_stepper_->last_frame_advanced();
        if (advanced) {
            // 世界刚把结果写进姿态通道，而画的人读的是 results()：这一笔把它重新算出来。
            evaluator_->republish_after_physics(scene_, frame);
            //   这一拍走出来的字节就是这一批，身份跟着走一格 —— 不写这一格，窗口那边会读到
            //   "还是刚交过来的那一批"，于是画的是上一拍的几何（那是静默的旧画面，不是省下来的时间）。
            //   这一拍**一个摘要都不算**：帧摘要（0.66 MB / 那几个哈希）已经不在常驻这一拍的产品路径上，
            //   谁要它就自己点名（点名的那条入口付它自己那一份）。
            content_sequence_++;
            // 走到这里"求值器手里那份"本来就是算数的（上面那一格为真才轮到这一拍）：这一句只是把
            // 这一拍走完之后的结论写清楚 —— 手里这份就是这一刻算出来的那一份。
            world_results_stale_ = false;
        }
    }
    return advanced;
}

bool TimelineSession::seek_world(FrameIndex target, TimelineFrameSample *sample) {
    const FrameIndex start = static_cast<FrameIndex>(request_.start_frame);
    const FrameIndex phys_before = static_cast<FrameIndex>(world_frame_);
    const bool backwards = world_frame_ != -1 && target < world_frame_;
    // 世界要不要从头再来：答案只有一处给（open() 判过一次），这里只是问它。
    const bool starts_over = world_starts_over();
    FrameIndex from = start;
    if (world_frame_ == -1) {
        from = start;   // 第一次：世界还没建起来，从**起始帧**开始连续跑
    } else if (target > world_frame_) {
        from = static_cast<FrameIndex>(world_frame_ + 1);
    } else if (target == world_frame_) {
        // 世界已经停在这一帧，而求值器手里那份是**编辑前**算出来的 ⇒ 重算这一帧（世界不动、不重建）。
        from = target;
    } else if (starts_over) {
        // 往回擦是「重建 + 连续跑到该帧」：求值器把帧号倒回去之后，物理步进器的 begin_frame 会自己 reset_world() + build()（world-rewound）—— 用它，不绕开它。
        // 不许只算这一帧、也不许把世界留在后头。
        from = start;
        log_.push_back("[INFO] timeline: scrubbing backwards (the world is at " + std::to_string(world_frame_) +
                            " frames, the target " + std::to_string(target) + "): the physics world is REBUILT from the start frame (" +
                            std::to_string(start) + ") and runs continuously to the target frame");
    } else {
        // 实时预览：世界带着此刻的状态继续走，往回擦也不重置它 —— 只算目标这一帧（一次求值）。
        // 不记回溯、也不重建：这一段的历史正是这条路要留住的东西。
        from = target;
    }
    if (world_frame_ == target && !world_results_stale_) {
        if (sample != nullptr) {
            sample->phys_world_frame = phys_before;
            sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        }
        return true;
    }
    {
        // 计时只盖住**真的跑起来**的那一段：世界已经停在目标帧时上面就返回了，那种一次求值都没有的
        // 调用不该记成一次重放。
        PhaseTimer timer(Phase::EvaluationReplay);
        for (FrameIndex frame = from; frame <= target; frame++) {
            // 策略先判再请求：步进器不自己判"要不要重建"，三条判定都在 world_policy_ 里。
            // 判据用的是步进器交出来的读数，请求走 request_rebuild（显式、带理由）。
            const WorldRebuildReason rebuilt = advance_world_policy(frame);
            if (rebuilt != WorldRebuildReason::None) {
                rewinds_++;
                log_.push_back("[INFO] timeline: the physics world was rebuilt at frame " +
                               std::to_string(frame) + " (" + world_rebuild_reason_text(rebuilt) + ")");
                if (sample != nullptr) sample->world_rebuild_reason = world_rebuild_reason_text(rebuilt);
            }
            evaluator_->evaluate(scene_, frame);
            evaluations_++;
        }
    }
    // 求值器手里那份结果换了 ⇒ 身份也换一格（这一批字节已经不是上一批了）。
    content_sequence_++;
    const bool was_backwards = backwards;
    world_frame_ = target;
    // 手里那份结果现在真的是这一帧算出来的了。
    world_results_stale_ = false;
    // 世界重建了没有，只看报告里的**标志**：拿英文散文做子串匹配会把「改一句话」变成「改结论」。
    // 「往回擦了却没重建」只在世界的起点是起始帧时才是故障：实时预览里往回擦**本来就不重建**，
    // 那时世界继续带着上一段的历史走正是这条路的意义 —— 对那条路发这条警告就是把正常当故障。
    if (was_backwards && starts_over && owned_stepper_ != nullptr) {
        if (!owned_stepper_->report().world_rewound) {
            note_warning("timeline.rewind_not_reported",
                         "scrubbed back to frame " + std::to_string(target) + ", but the physics stepper did NOT report "
                         "world-rewound - the world may keep running with the history of the previous segment (the rebuild-from-the-start-frame"
                         " required by ADR-0009 did not happen). The retroactive byte acceptance for the same frame is in the frame_mismatch below.");
        } else if (sample != nullptr) {
            sample->rewound = true;
        }
    }
    if (sample != nullptr) {
        sample->phys_world_frame = phys_before;
        sample->world_frame_after = static_cast<FrameIndex>(world_frame_);
        sample->physics_advanced = owned_stepper_ != nullptr && owned_stepper_->last_frame_advanced();
    }
    return true;
}

}  // namespace gui
}  // namespace mmdm
