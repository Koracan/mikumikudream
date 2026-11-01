#include "session/app_session.h"

#include "core/file_ops.h"
#include "cpu_render/renderer_registry.h"
#include "eval/motion_edit.h"
#include "eval/pose_components.h"
#include "session/digest_sources.h"
#include "session/edit_seam.h"
#include "session/file_dialogs.h"
#include "session/phase_ledger.h"
#include "session/preview_modes.h"
#include "session/session_borrow.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "session/content_digest.h"
#include "session/session_decls.h"
#include "operators/progress.h"
#include "operators/registry.h"
#include "report/digest.h"

#include <cctype>
#include <cstdio>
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

AppPhysics AppSession::physics() {
    AppPhysics evidence;
    if (session_ == nullptr)
        return evidence;
    const TimelineRun &meta = session_->meta();
    evidence.has_session = true;
    evidence.profile = meta.profile;
    evidence.profile_origin = meta.profile_origin;
    evidence.substeps = meta.substeps;
    evidence.step_seconds = meta.step_seconds;
    evidence.stepper = meta.physics_advanced;
    const int frame = session_->display_frame();
    if (frame < 0)
        return evidence;
    const TimelineFrameState state = session_->frame_state(static_cast<FrameIndex>(frame));
    evidence.frame = frame;
    if (!state.present)
        return evidence;
    //   这一格读数不再顺手带出内容摘要：默认路径上一份都不算，所以那四格与 digest 是空的，
    //   "这一帧是谁"由身份回答，姿态那一格是廉价水印。
    evidence.advanced = state.physics_advanced;
    evidence.bones = state.identity.bones;
    evidence.pose_sha256 = state.pose_sha256;
    return evidence;
}

AppEvidence AppSession::evidence(std::size_t model) const {
    AppEvidence evidence;
    if (session_ == nullptr)
        return evidence;
    evidence.has_session = true;
    const Scene &scene = session_->scene();
    if (model >= scene.models.size()) {
        evidence.problem = "this scene holds " + std::to_string(scene.models.size()) +
                           " model instance(s) and this reading names none of them";
        return evidence;
    }
    const ModelInstance &instance = scene.models[model];
    evidence.model = model;
    evidence.model_identity = session_->model_identity_cell(model);
    evidence.bones = instance.skeleton().bones.size();
    const EditProductEvidence product = session_->product_evidence_now(model);
    evidence.product_ok = product.ok;
    evidence.product_bytes = product.bytes;
    evidence.product_sha256 = product.sha256;
    evidence.bone_keys = product.bone_keys;
    evidence.morph_keys = product.morph_keys;
    evidence.camera_keys = product.camera_keys;
    evidence.problem = product.problem;
    return evidence;
}

AppIkGraph AppSession::ik_graph(std::size_t model) const {
    AppIkGraph reading;
    if (session_ == nullptr)
        return reading;
    reading.has_session = true;
    //   主语是调用者点名的那一份：图、它的来源、它与这一份动作的对账都按它回答。
    const Scene &scene = session_->scene();
    if (model >= scene.models.size()) {
        reading.mismatch = "the scene holds " + std::to_string(scene.models.size()) +
                           " model instance(s) and this reading names none of them";
        return reading;
    }
    reading.has_model = true;
    reading.model = model;
    reading.model_reference = session_->model_reference(model);
    reading.model_name = scene.models[model].name;
    reading.source = session_->ik_graph_origin(model);
    const IkConstraintGraph *graph = session_->ik_graph_of(model);
    if (graph == nullptr)
        return reading;
    reading.has_graph = true;
    reading.constraints = graph->constraints.size();
    reading.derived = graph->count_with_source(IkConstraintSource::kModel);
    reading.generated = graph->count_with_source(IkConstraintSource::kController);
    reading.driven_frames = ik_constraint_graph_driven_frames(*graph, scene.models[model].motion);
    reading.sha256 = session_->ik_graph_sha256(model);
    reading.matches_model = ik_constraint_graph_matches_model(*graph, scene.models[model], reading.mismatch);
    return reading;
}

AppOutcome AppSession::ik_graph_command(AppIkGraph *reading, const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("ik_graph", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "ik_graph: there is no session yet (first File -> New Project / Import PMX . VMD)"
                          " - there is no constraint graph to report";
        last_error_ = outcome.message;
        if (reading != nullptr)
            *reading = AppIkGraph{};
        return finish_a_reading(std::move(outcome));
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "ik_graph", &outcome, &target)) {
        if (reading != nullptr)
            *reading = AppIkGraph{};
        return finish_a_reading(std::move(outcome));
    }
    const AppIkGraph found = ik_graph(target);
    if (reading != nullptr)
        *reading = found;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "ik_graph: model=" + std::to_string(found.model) + " model_name=" + quote(found.model_name) +
                      " model_reference=" + quote(found.model_reference) +
                      " constraints=" + std::to_string(found.constraints) +
                      " derived=" + std::to_string(found.derived) + " generated=" + std::to_string(found.generated) +
                      " driven_frames=" + std::to_string(found.driven_frames) + " source=" + found.source +
                      " sha256=" + found.sha256 +
                      (found.has_graph ? (" matches_model=" + std::string(found.matches_model ? "yes" : "no") +
                                          (found.mismatch.empty() ? std::string() : (" (" + found.mismatch + ")")))
                                       : std::string()) +
                      (found.has_graph ? std::string()
                                       : std::string(" (this model holds no constraint graph at all: the"
                                                     " grab-an-IK-bone gesture has nothing to take a frame over on)")) +
                      " model_identity=" + session_->model_identity_cell(found.model);
    return finish_a_reading(std::move(outcome));
}

AppControllerValue AppSession::controller_value(const std::string &name, FrameIndex frame, std::size_t model) const {
    AppControllerValue reading;
    if (session_ == nullptr)
        return reading;
    reading.has_session = true;
    const Scene &scene = session_->scene();
    if (model >= scene.models.size())
        return reading;
    reading.has_model = true;
    const ModelInstance &instance = scene.models[model];
    const ControllerReading found = read_controller_value(instance, name, frame);
    reading.kind = controller_kind_name(found.place.kind);
    reading.name = name;
    reading.frame = frame;
    reading.key = found.has_key;
    reading.value = found.value;
    reading.rotation = found.rotation;
    reading.parent = found.parent_bone;
    reading.rest = found.rest;
    reading.shadowed = found.shadowed;
    reading.motion_empty = instance.motion.empty();
    return reading;
}

AppOutcome AppSession::controller_value_command(AppControllerValue *reading, const std::string &name,
                                                const std::string &frame_text, const ModelAddress &model,
                                                const std::string &action) {
    AppOutcome outcome = begin("controller_value", action);
    AppControllerValue found;
    if (reading != nullptr)
        *reading = found;
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "controller_value: there is no session yet (first File -> New Project / Import PMX . VMD)"
                          " - there is no motion and no skeleton, so no name can be answered; nothing was read";
        last_error_ = outcome.message;
        return finish_a_reading(std::move(outcome));
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "controller_value", &outcome, &target))
        return finish_a_reading(std::move(outcome));
    FrameIndex frame = static_cast<FrameIndex>(session_->display_frame());
    if (frame < 0)
        frame = static_cast<FrameIndex>(session_->meta().start_frame);
    if (!frame_text.empty() && frame_text != "None") {
        long long number = 0;
        char *end = nullptr;
        number = std::strtoll(frame_text.c_str(), &end, 10);
        if (end == nullptr || *end != '\0') {
            outcome.status = "refused";
            outcome.message =
                "controller_value: the frame '" + frame_text +
                "' is not a whole number (or None for the frame this session stands on); nothing was read";
            last_error_ = outcome.message;
            return finish_a_reading(std::move(outcome));
        }
        frame = static_cast<FrameIndex>(number);
    }

    found = controller_value(name, frame, target);
    if (reading != nullptr)
        *reading = found;
    outcome.ok = true;
    outcome.status = "ok";
    const std::string rotation_text = number_text(found.rotation.x) + "," + number_text(found.rotation.y) + "," +
                                      number_text(found.rotation.z) + "," + number_text(found.rotation.w);
    outcome.message =
        std::string("controller_value: ") +
        (name.empty() ? std::string("this request named no controller (its name cell was empty or None), so the answer"
                                    " is 'missing': nothing in this model or motion answers to a name nobody named")
                      : ("'" + name + "' at frame " + std::to_string(frame) + " is " + found.kind + " (frame " +
                         std::to_string(found.frame) + ", key=" + (found.key ? "true" : "false") + ", value=(" +
                         vec3_text(found.value) + "), rotation=(" + rotation_text + "), parent='" + found.parent +
                         "', rest=(" + vec3_text(found.rest) + "), shadowed=" + (found.shadowed ? "true" : "false") +
                         ", motion_empty=" + (found.motion_empty ? "true" : "false") + ")")) +
        "; it is about " + model_cell(*session_, target) + "; this is a reading: it wrote nothing and changed nothing";
    return finish_a_reading(std::move(outcome));
}

AppOutcome AppSession::evidence_command(AppEvidence *reading, const ModelAddress &model, const std::string &action) {
    AppOutcome outcome = begin("evidence", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "evidence: there is no session yet (first File -> New Project / Import PMX . VMD)"
                          " - there is no motion to encode into a product";
        last_error_ = outcome.message;
        return finish_a_reading(std::move(outcome));
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "evidence", &outcome, &target)) {
        if (reading != nullptr)
            *reading = AppEvidence{};
        return finish_a_reading(std::move(outcome));
    }
    const AppEvidence found = evidence(target);
    if (reading != nullptr)
        *reading = found;
    if (!found.product_ok) {
        outcome.status = "refused";
        outcome.message = "evidence: the product the motion of " + model_cell(*session_, target) +
                          " encodes to right now cannot be produced (" + found.problem + "); nothing was done";
        last_error_ = outcome.message;
        return finish_a_reading(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "evidence: " + model_cell(*session_, target) + " encodes to " +
                      std::to_string(found.product_bytes) + " bytes, sha256=" + found.product_sha256 + " (" +
                      std::to_string(found.bones) + " bones, " + std::to_string(found.bone_keys) + " bone key(s), " +
                      std::to_string(found.morph_keys) + " morph key(s), " + std::to_string(found.camera_keys) +
                      " camera key(s); named by this request (a model's product carries no camera track - the"
                      " scene's track has its own door), and one version of that motion is encoded once: a version"
                      " this session has already handed over answers this request without encoding it again)";
    return finish_a_reading(std::move(outcome));
}

AppOutcome AppSession::digest_command(const std::string &scope, const std::string &frame,
                                      const std::string &start_frame, const std::string &preview, AppDigest *reading,
                                      const std::string &action) {
    AppOutcome outcome = begin("digest", action);
    AppDigest found;
    found.has_session = session_ != nullptr;
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message = "digest: there is no session yet (first File -> New Project / Import PMX . VMD)"
                          " - there are no bytes to digest";
        last_error_ = outcome.message;
        if (reading != nullptr)
            *reading = found;
        return finish_a_reading(std::move(outcome));
    }
    AppSessionDigests sources(this);
    const long long digests_before = session_->content_digests_computed();
    Params params;
    params["scope"] = scope;
    if (!frame.empty() && frame != "None")
        params["frame"] = frame;
    if (!start_frame.empty() && start_frame != "None")
        params["start_frame"] = start_frame;
    if (!preview.empty() && preview != "None")
        params["preview"] = preview;

    InteractionContext ctx;
    borrow_session_for_operator(kContentDigestOperatorName, session_.get(), &ctx);
    ctx.active_model = current_model().index;
    ctx.frame = static_cast<FrameIndex>(session_->display_frame());
    ctx.digest_sources = &sources;

    OperatorResult result;
    std::string problem;
    const CallStatus status = call_operator(kContentDigestOperatorName, params, result, Way::Invoke, &ctx, &problem);
    const bool refused = status != CallStatus::Ran || !result.ok;
    if (refused) {
        const std::string why = one_line_verdict_text(result.log);
        outcome.status = "refused";
        outcome.message = !why.empty() ? why
                                       : (problem.empty() ? ("digest: the content digest operator '" +
                                                             std::string(kContentDigestOperatorName) +
                                                             "' did not run, so no digest was computed")
                                                          : ("digest: " + problem + " (nothing was computed)"));
        last_error_ = outcome.message;
        if (reading != nullptr)
            *reading = found;
        return finish_a_reading(std::move(outcome));
    }
    found.scope = scope;
    found.value = sources.last_value();
    if (found.scope != std::string(kDigestScopeEditData)) {
        found.frame = session_->display_frame();
    }
    //   这一趟算了几份内容摘要：这一条请求自己算出来的那几份（默认路径上一份都不算，所以它是 0；
    //   点名一帧就是 1）。它不拿上一次的旧值，也不拿整个会话的累计数。
    found.content_digests = session_->content_digests_computed() - digests_before;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = one_line_verdict_text(result.log);
    if (reading != nullptr)
        *reading = found;
    return finish_a_reading(std::move(outcome));
}

bool AppSession::reload_with_profile(const std::string &profile, std::string *error) {
    if (session_ == nullptr) {
        if (error != nullptr)
            *error = "there is no session yet - there is no profile to switch";
        return false;
    }
    //   换 profile 换的是求值器与步进器，不是场景：模型、动作、身份、顺序、撤销栈与选择一个都不动，
    //   所以这条路对从工程文件开出来的会话与从模型文件开出来的会话是同一条。
    if (!session_->switch_profile(profile, error))
        return false;
    session_generation_++;
    phase_totals_reset();
    resident_assembly_.forget_the_batch();
    const int start = session_->meta().start_frame;
    const int end = static_cast<int>(session_->timeline_end());
    const int cursor = session_->display_frame();
    session_->go_to(static_cast<FrameIndex>(cursor >= start && cursor <= end ? cursor : start));
    if (!session_->last_error().empty()) {
        if (error != nullptr)
            *error = session_->last_error();
        return false;
    }
    save_point_edit_version_ = session_->edit_version();
    return true;
}

AppOutcome AppSession::toggle_physics(const std::string &action) {
    AppOutcome outcome = begin("toggle_physics", action);
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.message =
            "physics preview: there is no session yet (first File -> New Project / Import PMX . VMD / Open Project) - "
            "without a session there is no profile to switch; this step changes not a single field and leaves no half product.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const TimelineRun &meta = session_->meta();
    const std::string from = meta.profile;
    const bool was_physics = meta.physics_advanced;
    const std::string target = was_physics ? std::string("none") : physics_profile_;
    const std::string previous_choice = profile_choice_;
    profile_choice_ = target;
    std::string error;
    if (!reload_with_profile(target, &error)) {
        profile_choice_ = previous_choice;
        outcome.status = "refused";
        outcome.message = "physics preview: switching the profile of the session from '" + from + "' to '" + target +
                          "' did not happen:" + error +
                          " (the old session and this selection are kept as they were - switching the profile is a"
                          " LOAD, and a failure must leave no half session behind)";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const AppState now = state();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "physics preview: " + std::string(was_physics ? "off" : "on") + " - the profile of the session is '" + from +
        "' -> '" + now.profile + "' (source " + now.profile_origin + ", substeps " + std::to_string(now.substeps) +
        ", physics=" + std::string(now.physics ? "on" : "off") +
        "); the stepper and the evaluator are both the new profile's (the preview and the EXPORT use the same"
        " profile), and the switch was made IN PLACE: the " +
        std::to_string(now.instances) +
        " model instance(s), their motions, their identities, the scene order, the undo stack (depth " +
        std::to_string(now.undo_depth) + ", cursor " + std::to_string(now.undo_cursor) +
        ") and the selection stayed exactly as they were, and the cursor stayed on frame " + std::to_string(now.frame) +
        ".";
    return finish(std::move(outcome));
}

AppOutcome AppSession::set_preview(const std::string &name, const std::string &action) {
    AppOutcome outcome = begin("set_preview", action);
    WorldStartPoint point = WorldStartPoint::StartFrame;
    if (!world_start_point_for(name, &point)) {
        outcome.status = "refused";
        outcome.message = "set_preview: '" + name + "' is not one of the two previews ('" + kPreviewExport + "' / '" +
                          kPreviewRealTime + "') - nothing was done and the cell is STILL '" + preview_ +
                          "' (an unknown name is refused by name; it never falls back to the default).";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::string from = preview_;
    PreviewSwitchReadings moved;
    if (session_ != nullptr) {
        moved = session_->switch_preview(point);
        if (!moved.ok) {
            outcome.status = "refused";
            outcome.message = "set_preview: the session cannot move the world to the '" + name +
                              "' preview:" + moved.problem + " - the cell is STILL '" + preview_ +
                              "' (the two must agree: a cell that says"
                              " one thing while the world is the other is exactly what must not happen).";
            last_error_ = outcome.message;
            return finish(std::move(outcome));
        }
    }
    preview_ = name;
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "set_preview: this session is now in the '" + name + "' preview (was '" + from + "'; the world starts from " +
        world_start_point_text(point) + ") - " +
        (moved.ok ? moved.text
                  : std::string("there is no session yet, so there is no world to bring along"
                                " (the cell decides what the next load runs)")) +
        " | it is NOT an edit: no undo-stack entry, no dirty flag, and the cell does not travel"
        " with the project (the next load runs this preview; reopening a project returns to the default).";
    return finish(std::move(outcome));
}

//   宿主在自己启动时说的那一句（见 app_session.h）：这一台用哪个渲染器。兑现不了的名字什么都不改，
//   但不许静默：那一行点名是哪个渲染器、为什么兑现不了、以及这一台留在哪一个上。
void AppSession::the_host_draws_with(const std::string &render_device) {
    const std::string why = cpu_render::RendererRegistry::instance().why_not_available(render_device);
    if (!why.empty()) {
        std::fprintf(stderr,
                     "[WARN] the host asked for the renderer '%s' and cannot honour it: %s; the session keeps"
                     " drawing with '%s'\n",
                     render_device.c_str(), why.c_str(), render_device_.c_str());
        std::fflush(stderr);
        return;
    }
    render_device_ = render_device;
}

// 设这一格（与 set_preview 同形：设值，不是取反）。落下去之前先问渲染器表"这一版兑现得了吗"。
AppOutcome AppSession::set_render_device(const std::string &name, const std::string &action) {
    AppOutcome outcome = begin("set_render_device", action);
    const std::string from = render_device_;
    if (const std::string why = cpu_render::RendererRegistry::instance().why_not_available(name); !why.empty()) {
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
                          preview_ +
                          "' preview every read that needs the world replays it from the start frame,"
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
    const AppState now = state();
    outcome.message = "reset physics: " + reset.text +
                      " | it is NOT an edit and it moves nothing else: the motion is untouched (the action"
                      " bytes and their digest are one and the same), the cursor stays at frame " +
                      std::to_string(now.frame) + ", the undo stack is untouched (depth " +
                      std::to_string(now.undo_depth) + ", cursor " + std::to_string(now.undo_cursor) + ")";
    return finish(std::move(outcome));
}

AppOutcome AppSession::dump_bones(const std::string &path, const std::string &action, const std::string &model_pin) {
    AppOutcome outcome = begin("dump_bones", action);
    outcome.bones_dump_attempted = true;
    outcome.bones_dump_path = path;
    if (path.empty()) {
        outcome.status = "refused";
        outcome.message = "the bone exit wants a PRODUCT PATH (the output= parameter of the dump_bones operator) -"
                          " without a path there is nothing to write; not one byte was written.";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_ == nullptr) {
        outcome.status = "refused";
        outcome.bones_dump_problem =
            "the bone exit: there is no session yet (first File -> New Project / Import PMX . VMD / Open Project)"
            "- without a session there is no skeleton to hand over; not one byte was written.";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (session_->scene().models.empty()) {
        outcome.status = "refused";
        outcome.bones_dump_problem =
            "the bone exit: this scene holds no model - there is no skeleton to hand over (import a .pmx first); not"
            " one byte was written.";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    if (!model_pin.empty()) {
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
    if (frame < 0)
        frame = session_->meta().start_frame;
    session_->go_to(static_cast<FrameIndex>(frame));
    if (!session_->last_error().empty()) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit " + quote(path) + ": the session cannot reach frame " +
                                     std::to_string(frame) + ":" + session_->last_error() +
                                     " (not one byte was written)";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const Scene &scene = session_->scene();
    const std::vector<ModelEvaluation> &results = session_->evaluator().results();
    const std::size_t model = current_model().index;
    if (model >= scene.models.size() || model >= results.size()) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit " + quote(path) + ": the current model index " +
                                     std::to_string(model) + " is out of range: the scene has " +
                                     std::to_string(scene.models.size()) + " model instance(s) and the evaluator " +
                                     std::to_string(results.size()) + " result(s) - not one byte was written";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const DeformSkeleton &skeleton = scene.models[model].skeleton();
    const std::size_t skeleton_bones = skeleton.bones.size();
    if (results.empty() || results[model].bones.size() != skeleton_bones) {
        outcome.status = "refused";
        outcome.bones_dump_problem = "the bone exit " + quote(path) +
                                     ": the evaluated result does not match the skeleton (the skeleton has " +
                                     std::to_string(skeleton_bones) + " bones, the evaluated result " +
                                     std::to_string(results.empty() ? 0 : results[model].bones.size()) +
                                     ") - that is a defect, not no-model (not one byte was written)";
        outcome.message = outcome.bones_dump_problem;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const std::vector<BonePose> &bones = results[model].bones;
    std::string text;
    text.reserve(bones.size() * 200);
    for (std::size_t i = 0; i < bones.size(); i++) {
        text += "{\"frame\":";
        text += json::integer(frame);
        text += ",\"bone\":";
        text += json::quote(skeleton.bones[i].name);
        text += ",\"idx\":";
        text += json::integer(static_cast<long long>(i));
        text += ",\"m\":[";
        for (int k = 0; k < 16; k++) {
            if (k != 0)
                text += ",";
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
        outcome.message = "the bone exit " + quote(path) +
                          ": renaming the temporary file into the product failed:" + why +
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
    outcome.product_summary =
        "the bone exit: the product " + quote(path) + " " + std::to_string(text.size()) + " bytes sha256=" + digest;
    outcome.message = "the bone exit " + quote(path) + ": frame " + std::to_string(frame) + " frames," +
                      std::to_string(bones.size()) +
                      " world matrices of the bones (the same fields as dump_bones --format json "
                      ")," +
                      std::to_string(text.size()) + " bytes sha256=" + digest +
                      "; that frame was computed by THIS SESSION's EVALUATOR (profile='" + now.profile +
                      "' physics=" + std::string(now.physics ? "on" : "off") +
                      " substeps=" + std::to_string(now.substeps) +
                      ") - it is exactly the skeleton this window draws right now (the same evaluated result).";
    return finish(std::move(outcome));
}

}
}
