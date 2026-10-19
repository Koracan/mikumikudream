//
//
//
#include "session/app_session.h"

#include "core/file_ops.h"
#include "cpu_render/renderer_registry.h"   // 这一版有没有那个渲染器 / 它此刻兑现得了吗（唯一答复）
#include "eval/pose_components.h"   // 那七个分量名 -> 字段按槽位取（唯一那一份声明）
#include "session/digest_sources.h"    // 摘要算子的宿主视图（三个作用域各自由谁喂字节）
#include "session/edit_seam.h"          // 点名要来的产物读数（product_evidence：那**一个**编码器）
#include "session/file_dialogs.h"      // 对话框那一族的两个类型 + "问人"那一半的签名（实现在界面层）
#include "session/phase_ledger.h"   // 分相累计：状态与日志那一相，以及会话换上来时的清零
// 预览模式那一格的缺省：会话自己那一格（初值 = 导出预览，见 AppSession）。
#include "session/preview_modes.h"
#include "session/session_borrow.h"   // 借哪一份场景由算子自己的声明决定（读的人只拿只读视图）
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "session/content_digest.h"   // 摘要算子的名字与作用域闭集（声明与实现读同一份）
#include "session/session_decls.h"    // 会话上那些动作的唯一声明表：会话账与前端记录那条分界读它
#include "operators/progress.h"
#include "operators/registry.h"
#include "report/digest.h"

#include <cctype>
#include <chrono>
#include <cstdlib>
#include <deque>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>



#include "session/app_session_internal.h"

using namespace mmdm::gui::app_session_detail;

namespace mmdm {
namespace gui {


//
// 全部现读会话（换过 profile 之后这里当场换一份）：没有缓存，也没有第二份拼写。
//
// **只读**：这里一次求值都不做、世界与帧号一个都不动（走 frame_state，不走 go_to）—— 它被
// 「关于」框 / 帮助输出 / 窗口探针的 [PHYSICS] 行调用，那些都是**读**；走请求那条路会让「打开关于」
// 顺带把世界重建一遍，也会把「这一帧推进过没有」这个已经算出来的结论冲掉。
AppPhysics AppSession::physics() {
    AppPhysics evidence;
    if (session_ == nullptr) return evidence;
    const TimelineRun &meta = session_->meta();
    evidence.has_session = true;
    evidence.profile = meta.profile;
    evidence.profile_origin = meta.profile_origin;
    evidence.substeps = meta.substeps;
    evidence.step_seconds = meta.step_seconds;
    evidence.stepper = meta.physics_advanced;
    const int frame = session_->display_frame();
    if (frame < 0) return evidence;
    const TimelineFrameState state = session_->frame_state(static_cast<FrameIndex>(frame));
    evidence.frame = frame;
    if (!state.present) return evidence;   // 这一帧还没有算过 ⇒ 如实说没有，不代替调用方去算
    evidence.advanced = state.frames.physics_advanced;
    evidence.bones = state.frames.bone_count;
    evidence.bone_sha256 = state.frames.bone_sha256;
    evidence.world_sha256 = state.frames.world_sha256;
    evidence.local_sha256 = state.frames.local_sha256;
    evidence.pose_sha256 = state.frames.pose_sha256;
    evidence.vertex_sha256 = state.frames.vertex_sha256;
    evidence.digest = state.frames.digest;
    return evidence;
}

// 点名要的证据：这份动作**此刻**编码出来的产物字节与它的 sha256（每次点名都真的编一遍）。
// 编辑数据那 64 位不在这条路上 —— 它是另一条点名请求（digest）的事，算它的是摘要算子：一条
// 请求答什么，谁点了名就是谁付了这笔钱。
AppEvidence AppSession::evidence() {
    AppEvidence evidence;
    if (session_ == nullptr) return evidence;
    evidence.has_session = true;
    const EditProductEvidence product = product_evidence(*session_);
    evidence.product_ok = product.ok;
    evidence.product_bytes = product.bytes;
    evidence.product_sha256 = product.sha256;
    evidence.problem = product.problem;
    return evidence;
}

// 那条算子：读数交给调用方（好让它进这一条命令自己的答案），命令日志照常留**恰好一行**。
AppOutcome AppSession::evidence_command(AppEvidence *reading, const std::string &action) {
    AppOutcome outcome = begin("evidence", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "evidence: there is no session yet (first File -> New Project / Import PMX . VMD)"
        " - there is no motion to encode into a product";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppEvidence found = evidence();
    if (reading != nullptr) *reading = found;
    if (!found.product_ok) {
        outcome.status = "refused";
        outcome.message = "evidence: the product this session's motion encodes to right now cannot be"
        " produced (" + found.problem + "); nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "evidence: this session's motion encodes to " + std::to_string(found.product_bytes) +
                      " bytes, sha256=" + found.product_sha256 +
                      " (produced because this request named it)";
    return finish(std::move(outcome));
}

//
// 点名要的摘要（算子 digest）：**由摘要算子算** —— 本仓唯一按请求算内容摘要的地方
//。这条命令自己一个字节都不喂：三个作用域各自的喂法住在 digest_sources.cpp
// 那一份宿主视图里（与今天产这三个值的是同一处代码、同一个顺序）。
//
// 它只做三件事：把声明里那四格原样交给算子、把这一次借的宿主视图挂上、把算子交回来的那 64 位
// 放进这一条命令自己的答案。**绕过算子直接调 edit_digest_now() 就是第二条缝**，所以这里的
// call_operator() 不是可有可无的一层。
AppOutcome AppSession::digest_command(const std::string &scope, const std::string &frame,
                                      const std::string &start_frame, const std::string &preview,
                                      AppDigest *reading, const std::string &action) {
    AppOutcome outcome = begin("digest", action);
    AppDigest found;
    found.has_session = session_ != nullptr;
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "digest: there is no session yet (first File -> New Project / Import PMX . VMD)"
                          " - there are no bytes to digest";
        last_error_ = outcome.message;
        if (reading != nullptr) *reading = found;
        return finish(std::move(outcome));
    }
    AppSessionDigests sources(this);
    Params params;
    params["scope"] = scope;
    //   "None"（与空串）都是"这一格没点名"：这一族既有的写法（算子 keypose 用的是同一个约定）。
    //   算子那边对它的处理与这里一致（没点名 = 用会话此刻那一份；点名了 = 钉子，对不上就拒绝）。
    if (!frame.empty() && frame != "None") params["frame"] = frame;
    if (!start_frame.empty() && start_frame != "None") params["start_frame"] = start_frame;
    if (!preview.empty() && preview != "None") params["preview"] = preview;

    //   这一次借给算子的交互上下文：会话的场景与摘要的宿主视图。借用只活到这次调用结束（sources
    //   是这条命令本地的）。**借哪一份场景问的是算子自己的声明**：摘要算子一个字节都不写，于是它
    //   拿到的只有只读视图 —— 点名要一份摘要是一条只读请求，它不涨编辑版本号，身份那一格也就不
    //   因为"中途有人求过摘要"而不同。
    InteractionContext ctx;
    borrow_session_for_operator(kContentDigestOperatorName, session_.get(), &ctx);
    ctx.active_model = 0;
    ctx.frame = static_cast<FrameIndex>(session_->display_frame());
    ctx.digest_sources = &sources;

    OperatorResult result;
    std::string problem;
    const CallStatus status = call_operator(kContentDigestOperatorName, params, result,
                                            Way::Invoke, &ctx, &problem);
    const bool refused = status != CallStatus::Ran || !result.ok;
    if (refused) {
        const std::string why = one_line_verdict_text(result.log);
        outcome.status = "refused";
        outcome.message = !why.empty()
                              ? why
                              : (problem.empty()
                                     ? ("digest: the content digest operator '" + std::string(kContentDigestOperatorName) +
                                        "' did not run, so no digest was computed")
                                     : ("digest: " + problem + " (nothing was computed)"));
        last_error_ = outcome.message;
        if (reading != nullptr) *reading = found;
        return finish(std::move(outcome));
    }
    found.scope = scope;
    found.value = sources.last_value();
    //   这一份是关于哪一帧的："某一帧"就是点名的那一帧，"视口那一批字节"是会话此刻那一帧，
    //   编辑数据与帧无关（那一格缺席）。
    if (found.scope != std::string(kDigestScopeEditData)) {
        found.frame = session_->display_frame();
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = one_line_verdict_text(result.log);
    if (reading != nullptr) *reading = found;
    return finish(std::move(outcome));
}

//
bool AppSession::reload_with_profile(const std::string &profile, std::string *error) {
    if (session_ == nullptr) {
        if (error != nullptr) *error = "there is no session yet - there is no profile to switch";
        return false;
    }
    if (session_->from_project()) {
        return load_project(project_path_, error, profile);
    }
    return load(model_path_, motion_path_, error);
}

//
// 切的是会话的 profile（切一次 = 用新 profile 重建会话）⇒ 窗口里看见的与导出的永远是同一份；失败 ⇒ 会话与这次的选择原样退回。
AppOutcome AppSession::toggle_physics(const std::string &action) {
    AppOutcome outcome = begin("toggle_physics", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "physics preview: there is no session yet (first File -> New Project / Import PMX . VMD / Open Project) - "
                          "without a session there is no profile to switch; this step changes not a single field and leaves no half product.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const TimelineRun &meta = session_->meta();
    const std::string from = meta.profile;
    const bool was_physics = meta.physics_advanced;
    const std::string target = was_physics ? std::string("none") : physics_profile_;
    const std::string previous_choice = profile_choice_;
    profile_choice_ = target;   // 会话的那**一个**选择开关（之后的装载也照它）
    std::string error;
    if (!reload_with_profile(target, &error)) {
        profile_choice_ = previous_choice;   // 失败 ⇒ 选择也退回去（不许留下"选了却没生效"的状态）
        outcome.status = "refused";
        outcome.message = "physics preview: switching the profile of the session from '" + from + "' to '" + target +
                          "' did not happen:" + error + " (the old session and this selection are kept as they were - switching the profile is a"
                          " LOAD, and a failure must leave no half session behind)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "physics preview: " + std::string(was_physics ? "off" : "on") + " - the profile of the session is '" +
                      from + "' -> '" + now.profile + "' (source " + now.profile_origin + ", substeps " +
                      std::to_string(now.substeps) + ", physics=" + std::string(now.physics ? "on" : "off") +
                      "); * the session was REALLY REBUILT (TimelineSession::open: the stepper and the evaluator are both the new profile "
                      "one) => the preview and the EXPORT use the same profile *. The cost stated plainly: a rebuild = the undo stack and the selection"
                      " are cleared and the cursor goes back to the start frame " + std::to_string(now.start_frame) + ".";
    return finish(std::move(outcome));
}

// 切这一格 = **设值**（不是取反）：名字合法就落下去，不合法就点名拒绝、什么都不做、**不退回缺省**。
// 为什么不是取反：调用方不该先知道此刻是哪一份才能说出切完是哪一份。
//
// 这一步**不算一次编辑**：不进撤销栈、不改脏、不动编辑数据一个字节，也不重建会话。但它**会**把世界
// 带到这一格该在的地方（那是这一格的意义）：切到导出 = **同步**重建 + 从起始帧连续跑到你站的这一帧
// （含预滚）—— 这条命令返回时"我在导出预览"就是真的；切回实时 = 接着那份世界继续走（不重新播种）。
// 两件事都住在会话里（世界怎么推进是它的账），这里只把读数接进这一条命令的结论。
AppOutcome AppSession::set_preview(const std::string &name, const std::string &action) {
    AppOutcome outcome = begin("set_preview", action);
    // 名字到策略的映射只有一处（world_start_point_for）：这里只问一次，答案同时就是"这个名字合法吗"。
    WorldStartPoint point = WorldStartPoint::StartFrame;
    if (!world_start_point_for(name, &point)) {
        outcome.status = "refused";
        outcome.message = "set_preview: '" + name + "' is not one of the two previews ('" + kPreviewExport +
                          "' / '" + kPreviewRealTime + "') - nothing was done and the cell is STILL '" +
                          preview_ + "' (an unknown name is refused by name; it never falls back to the default).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string from = preview_;
    // 世界那一侧先跟上，这一格才落下去：落下了而世界没跟上，就是"说是在导出预览、交出来的却是另一份"
    // —— 那正是这一族要消灭的那种读数。没有会话时没有世界可带（这一格照样落下去：装载时由它定）。
    PreviewSwitchReadings moved;
    if (session_ != nullptr) {
        moved = session_->switch_preview(point);
        if (!moved.ok) {
            outcome.status = "refused";
            outcome.message = "set_preview: the session cannot move the world to the '" + name +
                              "' preview:" + moved.problem +
                              " - the cell is STILL '" + preview_ + "' (the two must agree: a cell that says"
                              " one thing while the world is the other is exactly what must not happen).";
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
    }
    preview_ = name;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "set_preview: this session is now in the '" + name + "' preview (was '" + from +
                      "'; the world starts from " + world_start_point_text(point) + ") - " +
                      (moved.ok ? moved.text
                                : std::string("there is no session yet, so there is no world to bring along"
                                              " (the cell decides what the next load runs)")) +
                      " | it is NOT an edit: no undo-stack entry, no dirty flag, and the cell does not travel"
                      " with the project (the next load runs this preview; reopening a project returns to the default).";
    return finish(std::move(outcome));
}

//   宿主在自己启动时说的那一句（见 app_session.h）：这一台用哪个渲染器。兑现不了的名字什么都不改。
void AppSession::the_host_draws_with(const std::string &render_device) {
    if (!cpu_render::RendererRegistry::instance().why_not_available(render_device).empty()) return;
    render_device_ = render_device;
}

// 设这一格（与 set_preview 同形：设值，不是取反）。落下去之前先问渲染器表"这一版兑现得了吗"。
AppOutcome AppSession::set_render_device(const std::string &name, const std::string &action) {
    AppOutcome outcome = begin("set_render_device", action);
    const std::string from = render_device_;
    if (const std::string why = cpu_render::RendererRegistry::instance().why_not_available(name);
        !why.empty()) {
        outcome.status = "refused";
        outcome.message = "set_render_device: choosing '" + name + "' would not be honoured - " + why +
                          " - nothing was done and the cell is STILL '" + from + "'.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    render_device_ = name;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "set_render_device: this session draws its frames with '" + name + "' (was '" + from +
                      "') - it is NOT an edit (no undo-stack entry, no dirty flag) and the cell does not"
                      " travel with the project (the next run takes the default of its host again).";
    return finish(std::move(outcome));
}

// 重置物理 = 一条**会话上的动作**（人点菜单与 agent 发命令走的是同一处实现）：在当前帧重新播种（丢弃历史）、
// 接着往下走。动作的字节与它的摘要一个字节都不变、帧号不变、不进撤销栈、不改脏。
//
// **只在实时预览下做事**：导出预览里每一次"要世界的读"都是从起始帧重放出来的那一份，它没有"自己的历史"
// 可言 —— 那里点名拒绝（说清这一格此刻是什么、以及那个名字），什么都不做。
AppOutcome AppSession::reset_physics(const std::string &action) {
    AppOutcome outcome = begin("reset_physics", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "reset physics: there is no session yet (first new project / import PMX . VMD /"
                          " open project) - there is no world to reseed. Nothing was done.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (preview_ != kPreviewRealTime) {
        outcome.status = "refused";
        outcome.message = "reset physics: this session is in the '" + preview_ + "' preview and only the '" +
                          kPreviewRealTime + "' preview has a world that carries its own history - in the '" +
                          preview_ + "' preview every read that needs the world replays it from the start frame,"
                          " so there is nothing to reseed. Nothing was done (switch with set_preview('" +
                          kPreviewRealTime + "') first).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const PhysicsResetReadings reset = session_->reset_physics();
    if (!reset.ok) {
        outcome.status = "refused";
        outcome.message = "reset physics: " + reset.problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    // 三个"不变"写在结论里（它们与帧号、动作字节、撤销栈三件事各对应一格读数）。
    const AppState now = state();
    outcome.message = "reset physics: " + reset.text +
                      " | it is NOT an edit and it moves nothing else: the motion is untouched (the action"
                      " bytes and their digest are one and the same), the cursor stays at frame " +
                      std::to_string(now.frame) + ", the undo stack is untouched (depth " +
                      std::to_string(now.undo_depth) + ", cursor " + std::to_string(now.undo_cursor) + ")";
    return finish(std::move(outcome));
}

//
// 写的是这个会话的求值器在此刻那一帧算出来的每骨世界矩阵，与 CLI 的 dump_bones --format json 同一批字段、同一份数值格式 ⇒ 两条独立出口可以逐位对账。
//
// 物理判据要的是骨级的量（哪根骨、哪一帧、差多少 MMD 单位），而上传摘要只覆盖蒙皮顶点字节 —— 那件事在摘要里看不见。
//
// 一个名字两条路：无头那条路（把一个模型文件过一遍动作、逐帧写）实现在算子层那一处，两条路共用
// 这里这一个结论。交互那条路上 --model 是一根**钉子**（见下面那一格）。
AppOutcome AppSession::dump_bones(const std::string &path, const std::string &action,
                                  const std::string &model_pin) {
    AppOutcome outcome = begin("dump_bones", action);
    outcome.bones_dump_attempted = true;
    outcome.bones_dump_path = path;
    if (path.empty()) {
        outcome.status = "refused";
        outcome.message = "the bone exit wants a PRODUCT PATH (--op dump-bones:<path>) - without a path there is"
        " nothing to write; not one byte was written.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit: there is no session yet (first File -> New Project / Import PMX . VMD / Open Project)"
                                     "- without a session there is no skeleton to hand over; not one byte was written.";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_->scene().models.empty()) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit: this session has no model instance yet - there is no skeleton to hand over (import a .pmx first)"
                                     "; not one byte was written.";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    //   --model 在这一条路上是一根**钉子**，不是装饰：点名了就必须是**这个会话此刻那个模型**
    //   （省略或 None = 用它）。这一份事实只有这里看得见（这个会话是从哪个文件装起来的），而那根
    //   钉子管的是"别拿另一个模型的骨架当这个会话的答案"——所以判在一处：点名了、又不是这一个，
    //   具名拒绝并且一个字节都不写（下面的求值与写盘一步都不走）。
    if (!model_pin.empty() && the_model_pin_is_live()) {
        const std::string current_model = state().model_path;
        if (model_pin != current_model) {
            outcome.status = "refused";
            outcome.bones_dump_problem = "the bone exit " + quote(path) + ": --model names " + quote(model_pin) +
                                         ", which is not the model this session stands on (" + quote(current_model) +
                                         "); this entry writes the bones of the frame this session stands on, so a"
                                         " different model would describe a different skeleton."
                                         " Not one byte was written.";
            outcome.message = outcome.bones_dump_problem;
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
    }
    int frame = session_->display_frame();
    if (frame < 0) frame = session_->meta().start_frame;
    // 先确保求值器真的在这一帧（缓存命中而求值器在别处 ⇒ 重算），否则交出去的骨矩阵可能属于别的一帧。
    std::string problem;
    if (!session_->ensure_evaluation_at(static_cast<FrameIndex>(frame), &problem)) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit " + quote(path) + ": the session cannot reach frame " + std::to_string(frame) +
                                     ":" + problem + " (not one byte was written)";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const Scene &scene = session_->scene();
    const std::vector<ModelEvaluation> &results = session_->evaluator().results();
    const std::size_t skeleton_bones = scene.models[0].skeleton.bones.size();
    if (results.empty() || results.front().bones.size() != skeleton_bones) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit " + quote(path) + ": the evaluated result does not match the skeleton (the skeleton has " +
                                     std::to_string(skeleton_bones) + " bones, the evaluated result " +
                                     std::to_string(results.empty() ? 0 : results.front().bones.size()) +
                                     ") - that is a defect, not no-model (not one byte was written)";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::vector<BonePose> &bones = results.front().bones;
    std::string text;
    text.reserve(bones.size() * 200);
    for (std::size_t i = 0; i < bones.size(); i++) {
        text += "{\"frame\":";
        text += json::integer(frame);
        text += ",\"bone\":";
        text += json::quote(scene.models[0].skeleton.bones[i].name);
        text += ",\"idx\":";
        text += json::integer(static_cast<long long>(i));
        text += ",\"m\":[";
        for (int k = 0; k < 16; k++) {
            if (k != 0) text += ",";
            text += json::number(bones[i].world.m[k]);
        }
        text += "]}\n";
    }
    const std::string digest = sha256_of_text(text);
    const std::string part_path = path + ".part";
    std::string write_error;
    if (!write_binary_bytes(part_path, text.data(), text.size(), &write_error)) {
        std::error_code cleanup_error;
        std::filesystem::remove(std::filesystem::u8path(part_path), cleanup_error);
        outcome.status = "refused";
        outcome.message = "the bone exit " + quote(path) + ": writing to disk failed:" + write_error +
                          " (the temporary file " + quote(part_path) + " has been deleted - NO half product is left)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    std::error_code fs_error;
    std::filesystem::rename(std::filesystem::u8path(part_path), std::filesystem::u8path(path), fs_error);
    if (fs_error) {
        const std::string why = fs_error.message();
        std::filesystem::remove(std::filesystem::u8path(part_path), fs_error);
        outcome.status = "refused";
        outcome.message = "the bone exit " + quote(path) + ": renaming the temporary file into the product failed:" + why +
                          " (the temporary file has been deleted - NO half product is left)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.bones_dump_ok = true;
    outcome.bones_dump_frame = frame;
    outcome.bones_dump_bones = bones.size();
    outcome.bones_dump_bytes = text.size();
    outcome.bones_dump_sha256 = digest;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.product_summary = "the bone exit: the product " + quote(path) + " " + std::to_string(text.size()) +
                              " bytes sha256=" + digest;
    outcome.message = "the bone exit " + quote(path) + ": frame " + std::to_string(frame) + " frames," +
                      std::to_string(bones.size()) + " world matrices of the bones (the same fields as dump_bones --format json "
                      ")," + std::to_string(text.size()) + " bytes sha256=" + digest +
                      "; that frame was computed by THIS SESSION's EVALUATOR (profile='" + now.profile + "' physics=" +
                      std::string(now.physics ? "on" : "off") + " substeps=" + std::to_string(now.substeps) +
                      ") - it is exactly the skeleton this window draws right now (the same evaluated result).";
    return finish(std::move(outcome));
}

}  // namespace gui
}  // namespace mmdm
