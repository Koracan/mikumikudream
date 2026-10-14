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

using namespace mmdm::gui::timeline_detail;

namespace mmdm {
namespace gui {



//
// 目标状态怎么从一条 delta 造出来（一处定义，undo 与 redo 只差一个方向）：undo 写回 before / 删掉，redo 写回 after / 删掉。
// 撤销一次插入必须带 drop_track_if_empty：只删键会把建出来的空轨留在 bone_tracks 里，会话编辑状态摘要就回不来；
// redo 保留空轨 —— 当初那次删键也没去掉它（逐位复现那一份状态）。
UndoSubject undo_subject(const UndoEntry &entry) {
    UndoSubject subject;
    for (const EditDelta &delta : entry.deltas) {
        if (delta.kind != EditDeltaKind::BoneKey) continue;
        subject.present = true;
        subject.model = delta.bone.model;
        subject.bone = delta.bone.bone;
        subject.frame = delta.bone.frame;
        return subject;
    }
    for (const EditDelta &delta : entry.deltas) {
        if (delta.kind != EditDeltaKind::IkTakeover) continue;
        subject.present = true;
        subject.model = delta.graph.model;
        subject.bone = delta.graph.chain;
        subject.frame = delta.graph.frame;
        return subject;
    }
    return subject;
}

namespace {
BoneKeyRestore restore_target(const BoneKeyDelta &bone, bool undo) {
    BoneKeyRestore restore;
    restore.model = bone.model;
    restore.bone = bone.bone;
    restore.frame = bone.frame;
    if (undo) {
        restore.record_present = bone.had_key;
        restore.record = bone.before;
        restore.drop_track_if_empty = (!bone.had_key && bone.track_created);
    } else {
        restore.record_present = bone.has_key;
        restore.record = bone.after;
        restore.drop_track_if_empty = false;
    }
    return restore;
}

// 图那一半的恢复不看帧：依据是记录里那份整文本，逐字节回去由算子负责（对不上记录 ⇒ 算子拒绝、一个字节都不写）。
IkTakeoverRestore graph_restore_target(const IkTakeoverDelta &graph, bool undo) {
    IkTakeoverRestore restore;
    restore.model = graph.model;
    restore.frame = graph.frame;
    restore.chain = graph.chain;
    restore.graph_text = undo ? graph.graph_before : graph.graph_after;
    return restore;
}
}  // namespace

UndoOutcome TimelineSession::undo() { return redo_or_undo(true); }
UndoOutcome TimelineSession::redo() { return redo_or_undo(false); }

UndoOutcome TimelineSession::redo_or_undo(bool undo_direction) {
    UndoOutcome out;
    out.attempted = true;
    out.depth_before = undo_stack_.depth();
    out.cursor_before = undo_stack_.cursor();
    out.top_before = undo_stack_.top_serialized();

    const UndoEntry *entry = undo_direction ? undo_stack_.entry_above() : undo_stack_.entry_below();
    const std::string action = undo_direction ? "undo" : "redo";
    if (entry == nullptr) {
        out.problem = std::string("undo stack: there is nothing to ") + action + " (depth=" + std::to_string(out.depth_before) +
                      ", cursor=" + std::to_string(out.cursor_before) +
                      "). Note: what is undone is an EDIT (one gesture = one step), and scrubbing does not go on the stack - so after a scrub the stack is of course unchanged";
        out.depth_after = out.depth_before;
        out.cursor_after = out.cursor_before;
        out.top_after = out.top_before;
        return out;
    }
    out.label = entry->label;
    out.deltas = entry->deltas.size();
    const UndoSubject subject = undo_subject(*entry);
    if (subject.present) {
        out.model = subject.model;
        out.bone = subject.bone;
        out.frame = static_cast<int>(subject.frame);
    }
    out.graph_sha256_before = ik_graph_sha256();

    const std::size_t count = entry->deltas.size();
    for (std::size_t step = 0; step < count; step++) {
        const std::size_t index = undo_direction ? (count - 1 - step) : step;
        const EditDelta &delta = entry->deltas[index];
        // 两条恢复路都走算子（键 = motion_restore_record，图 = ik_takeover 的按记录恢复分支），都先读 before/after 的账：与编辑那条路同一条不变量。
        if (delta.kind == EditDeltaKind::IkTakeover) {
            const IkTakeoverRestore restore = graph_restore_target(delta.graph, undo_direction);
            const EditOutcome seam = apply_takeover_restore_request(*this, restore, nullptr);
            out.log = seam.log;
            out.graph_problem = seam.ok ? std::string() : seam.problem;
            out.graph_restored = seam.ok;
            if (!seam.ok) {
                out.problem = std::string("undo stack: ") + action + " was refused while restoring the " + std::to_string(step + 1) + "/" +
                              std::to_string(count) + "-th delta (the graph half) (operator '" +
                              seam.operator_name + "' status=" + seam.status + "): " + seam.problem +
                              ". The cursor does NOT move (this step did not happen); the ones already applied stay in the data truthfully";
                break;
            }
            if (step + 1 == count) out.ok = true;
            continue;
        }
        if (delta.kind != EditDeltaKind::BoneKey) {
            out.problem = std::string("undo stack: one delta in this transaction has a kind with no restore path (kind=") +
                          std::to_string(static_cast<int>(delta.kind)) + ")." + action +
                          " stopping here: THE ONES ALREADY APPLIED STAY IN THE DATA, and this function does not pretend to be atomic";
            break;
        }
        const BoneKeyRestore restore = restore_target(delta.bone, undo_direction);
        const EditOutcome seam = apply_restore_request(*this, restore, nullptr, &carrier_);
        out.log = seam.log;
        if (!seam.ok) {
            out.restore_problem = seam.problem;
            out.problem = std::string("undo stack: ") + action + " was refused while restoring the " + std::to_string(step + 1) + "/" +
                          std::to_string(count) + " deltas (operator '" + seam.operator_name + "' status=" +
                          seam.status + "): " + seam.problem +
                          ". The cursor does NOT move (this step did not happen); the ones already applied stay in the data truthfully";
            break;
        }
        if (step + 1 == count) out.ok = true;
    }

    if (out.ok) {
        // 撤销 = 一次编辑 ⇒ 同一条 refresh_after_edit（含 world_frame_ = -1）：世界必须从起始帧重新连续跑到目标帧，
        // 否则 seek_world 会因世界已经停在这一帧早退、交回**撤销前**的姿态。
        out.range = refresh_after_edit();
        undo_stack_.set_cursor(undo_direction ? (out.cursor_before - 1) : (out.cursor_before + 1));
    }
    out.depth_after = undo_stack_.depth();
    out.cursor_after = undo_stack_.cursor();
    out.top_after = undo_stack_.top_serialized();
    out.graph_sha256_after = ik_graph_sha256();
    log_.push_back(std::string("[INFO] timeline: ") + action + " '" + out.label + "' graph half: sha256 " +
                   (out.graph_sha256_before.empty() ? std::string("absent") : out.graph_sha256_before) + " -> " +
                   (out.graph_sha256_after.empty() ? std::string("absent") : out.graph_sha256_after) +
                   " (restored through the operator=" + (out.graph_restored ? "true" : "false") +
                   (out.graph_problem.empty() ? std::string() : (", named:" + out.graph_problem)) + ")");
    return out;
}


//
// 真实末帧 = 模型动作全部关键帧（骨/形态/IK）与场景相机轨帧号的最大值；两处共用这一个重算。
// 为什么算进相机轨：相机段与骨段在同一份 VMD 里，少算一半会让「重算之后自检闭嘴」变成假绿；全部为空 ⇒ 0。
FrameIndex TimelineSession::true_max_key_frame() const {
    // 活范围重算要扫全部键；它由编辑收尾那条路触发，与大纲重建记在同一相里。
    PhaseTimer timer(Phase::OutlineAndLiveRange);
    FrameIndex true_max = 0;
    bool any = false;
    const auto note = [&](FrameIndex frame) {
        if (!any || frame > true_max) {
            true_max = frame;
            any = true;
        }
    };
    if (!scene_.models.empty()) {
        for (const BoneTrack &track : scene_.models[0].motion.bone_tracks) {
            for (const BoneKeyframe &key : track.keyframes) note(key.frame);
        }
        for (const MorphTrack &track : scene_.models[0].motion.morph_tracks) {
            for (const MorphKeyframe &key : track.keyframes) note(key.frame);
        }
        for (const IkTrack &track : scene_.models[0].motion.ik_tracks) {
            for (const IkKeyframe &key : track.keyframes) note(key.frame);
        }
    }
    for (const CameraKeyframe &key : scene_.camera_keyframes) note(key.frame);
    return true_max;
}

// 不动 meta_.end_frame：那是「装载时读到多少」的记录，活的范围是 scene_.timeline.end（两者刻意分开，一眼看得出这个会话被编辑过）。
MotionRange TimelineSession::refresh_after_edit() {
    MotionRange range;
    range.max_frame_before = motion_end();
    range.timeline_end_before = scene_.timeline.end;

    Motion camera_motion;
    camera_motion.camera_keyframes = scene_.camera_keyframes;
    const Motion &model_motion = scene_.models.empty() ? camera_motion : scene_.models[0].motion;
    range.stale_before = stale_max_frame_warning(model_motion, camera_motion);

    const FrameIndex true_max = true_max_key_frame();

    range.max_frame_after = true_max;
    range.timeline_end_after = true_max;
    range.changed = (range.max_frame_after != range.max_frame_before ||
                     range.timeline_end_after != range.timeline_end_before);
    if (!scene_.models.empty()) scene_.models[0].motion.max_frame = true_max;
    scene_.timeline.end = true_max;
    // 这两个都是**被摘要的**字段（动作的末帧与时间轴的末帧）：真的换了才作废那份记住的摘要。
    // 换了而不作废 ⇒ 后面每一次读都会答回重算之前的那一份；没换就不作废 ⇒ 同一次编辑里那一次
    // 后面的读不该再算一遍（changed 判的就是这两个值有没有动，所以它不会漏）。
    if (range.changed) note_edit_data_may_have_changed();

    range.cache_entries_dropped = cache_.size();
    cache_.clear();
    frames_.clear();          // 同一帧的"上一次看到的摘要"同理：留着会拿编辑前的字节判 frame_mismatch
    // 动画变了，所以这一帧的字节必须重新得到 —— 但**世界从哪开始**是另一件事：
    //   · 从起始帧跑：世界作废，第 N 帧的世界必须从起始帧连续跑到 N 重新得到；
    //   · 从当前状态继续：世界留在原地（那正是这条路要留住的东西），只把"求值器手里那份还算数"作废。
    // 两条都不许交回编辑前的姿态：只作废世界（第一条）或只作废记忆（第二条）都行，**两样都不做**就会
    // 因为「世界已经停在这一帧」而一次求值都不做，于是拿编辑前的字节当编辑后的（假绿）。
    if (world_starts_over()) {
        world_frame_ = -1;
    } else {
        world_results_stale_ = true;
    }

    range.stale_after = stale_max_frame_warning(model_motion, camera_motion);
    log_.push_back("[INFO] timeline: the motion range recomputed after the edit: max_frame " +
                   std::to_string(range.max_frame_before) + " -> " + std::to_string(range.max_frame_after) +
                   "; timeline end frame " + std::to_string(range.timeline_end_before) + " -> " +
                   std::to_string(range.timeline_end_after) + "; frame cache invalidated " +
                   std::to_string(range.cache_entries_dropped) + " entries"
                   " (max_frame is a derived quantity: this function recomputes it and stores no second true value)" +
                   (range.stale_before.empty() ? "" : "; the naming before the recompute: " + range.stale_before));
    return range;
}

//

namespace {

std::size_t count_unknown_members(const ProjectDocument &doc) {
    std::size_t count = doc.unknown.size() + doc.scene_unknown.size() + doc.viewport.unknown.size() +
                        doc.session.unknown.size() + doc.graph.unknown.size();
    for (const ProjectModel &model : doc.models) count += model.unknown.size();
    return count;
}

}  // namespace

// 只保留装载时那份文档里的三样（引用 / 未知成员 / 图 blob 的 source），其余字段一律现填 —— 编辑之后的动作就在 Scene 里。
void TimelineSession::fill_project_document(const std::string &path, ProjectDocument *doc) const {
    doc->format = kProjectFormat;
    doc->fps = kTimelineFPS;
    doc->start_frame = static_cast<int>(scene_.timeline.start);
    // end_record = 装载记录，end_live = 写盘这一刻的活值；两个都只是记录，谁都不许拿它们覆盖活值。
    doc->end_record = meta_.end_frame;
    doc->end_live = static_cast<int>(scene_.timeline.end);
    doc->scene_camera_keys = scene_.camera_keyframes;
    doc->objects = scene_.objects;
    doc->gravity = scene_.physics.gravity;
    doc->viewport.camera_aspect = request_.camera_aspect;
    doc->viewport.frame = display_frame_ < 0 ? request_.start_frame : display_frame_;
    doc->session.profile = request_.profile;
    doc->session.substeps = request_.substeps;
    doc->session.frame_cache = request_.frame_cache;
    if (has_ik_graph_) {
        doc->graph.present = true;
        doc->graph.format = kProjectIkGraphFormat;
        doc->graph.source = ik_graph_source_;
        doc->graph.bytes = ik_graph_text();   // 唯一序列化器（本类不另写一份）
    } else {
        doc->graph.present = false;
        doc->graph.format.clear();
        doc->graph.source.clear();
        doc->graph.bytes.clear();
    }
    doc->models.resize(1);   // 会话是单实例形状（装载时 >1 条直接拒绝）
    ProjectModel &model = doc->models[0];
    if (model.reference.empty()) {
        model.reference = project_relative_reference(path, request_.model_path);
        model.motion_source = request_.motion_path.empty()
                                  ? std::string()
                                  : project_relative_reference(path, request_.motion_path);
    }
    if (scene_.models.empty()) return;
    model.transform = scene_.models[0].transform;
    // 内嵌的是动作本身（含 file_record / raw_name_field / raw_interpolation 那三份内部表示装不下的字节）⇒ 编辑数据逐位回到过去这件事跨存盘也成立。
    model.motion = scene_.models[0].motion;
}

bool TimelineSession::save_project(const std::string &path, ProjectEvidence *evidence) {
    if (evidence != nullptr) evidence->error.clear();
    ProjectDocument doc = project_;   // 保留：引用 / 未知成员 / blob 的 source
    fill_project_document(path, &doc);
    std::string text;
    std::string error;
    if (!project_write(doc, &text, &error)) {
        if (evidence != nullptr) evidence->error = error;
        log_.push_back(error);
        last_error_ = error;
        return false;
    }
    // 存盘不是可撤销动作：写盘前后 depth / cursor / 栈顶字节逐位不变（这里量下来，判据直接读它们）。
    const std::size_t depth_before = undo_stack_.depth();
    const std::size_t cursor_before = undo_stack_.cursor();
    const std::string top_before = undo_stack_.top_serialized();
    std::string write_error;
    const bool wrote = write_binary_file(path, text.data(), text.size(), &write_error);
    const std::size_t depth_after = undo_stack_.depth();
    const std::size_t cursor_after = undo_stack_.cursor();
    const std::string top_after = undo_stack_.top_serialized();
    if (!wrote) {
        if (evidence != nullptr) evidence->error = write_error;
        log_.push_back(write_error);
        last_error_ = write_error;
        return false;
    }
    if (evidence != nullptr) {
        evidence->saved = true;
        evidence->save_path = path;
        evidence->document_bytes = text.size();
        evidence->document_sha256 = sha256_of_text(text);
        evidence->stack_depth_before = depth_before;
        evidence->stack_depth_after = depth_after;
        evidence->stack_cursor_before = cursor_before;
        evidence->stack_cursor_after = cursor_after;
        evidence->stack_top_bytes_before = top_before.size();
        evidence->stack_top_bytes_after = top_after.size();
        evidence->stack_top_sha256_before = top_before.empty() ? std::string() : sha256_of_text(top_before);
        evidence->stack_top_sha256_after = top_after.empty() ? std::string() : sha256_of_text(top_after);
        evidence->preserved_unknown_members = count_unknown_members(doc);
        evidence->model_reference = doc.models.empty() ? std::string() : doc.models[0].reference;
        evidence->motion_reference = doc.models.empty() ? std::string() : doc.models[0].motion_source;
        evidence->graph_carrier = doc.graph.present ? project_blob_carrier(doc.graph.bytes) : "absent";
        evidence->graph_bytes = doc.graph.bytes.size();
        evidence->graph_source = doc.graph.source;
        evidence->record_end = doc.end_record;
        evidence->live_end = doc.end_live;
    }
    log_.push_back("[INFO] timeline: the project file was written: '" + path + "' " + std::to_string(text.size()) +
                   " bytes sha256=" + sha256_of_text(text) + "; the edit data is EMBEDDED (bone keys " +
                   std::to_string(scene_.models.empty() ? 0 : scene_.models[0].motion.bone_keyframe_count()) +
                   " / morph keys " +
                   std::to_string(scene_.models.empty() ? 0 : scene_.models[0].motion.morph_keyframe_count()) +
                   " / camera keys " + std::to_string(scene_.camera_keyframes.size()) + "); the graph blob " +
                   (doc.graph.present ? (std::to_string(doc.graph.bytes.size()) + " bytes (carrier " +
                                         std::string(project_blob_carrier(doc.graph.bytes)) + ")")
                                      : std::string("absent")) +
                   "; end frame: the load record end=" + std::to_string(doc.end_record) + " the live value end_live=" +
                   std::to_string(doc.end_live) +
                   "; * saving is NOT an undoable action: depth=" + std::to_string(depth_before) + " cursor=" +
                   std::to_string(cursor_before) + " top of stack " + std::to_string(top_before.size()) + " bytes sha256=" +
                   (top_before.empty() ? std::string("<no top of stack>") : sha256_of_text(top_before)) +
                   " - bit-for-bit unchanged before and after the write (the stack does NOT go into the project file) *");
    return true;
}

// 唯一编码器 reproduce_motion（与装载自检、写回缝同一份实现）—— 不是第二份草稿，也不重写编码器。
bool TimelineSession::write_motion_bytes(std::vector<std::uint8_t> *out, std::string *error) {
    if (scene_.models.empty()) {
        if (error != nullptr) *error = "the session has no model instance (no motion to encode)";
        return false;
    }
    Motion camera_motion;
    camera_motion.camera_keyframes = scene_.camera_keyframes;
    const MotionReproduction reproduction =
        reproduce_motion(scene_.models[0], camera_motion, std::vector<std::uint8_t>(),
                         UnkeyedPlacement::Anchored);
    if (!reproduction.ok) {
        if (error != nullptr) *error = "encoding the motion of the session into VMD failed:" + reproduction.error;
        return false;
    }
    for (const std::string &line : reproduction.warnings) log_.push_back("[WARN] vmd: " + line);
    *out = reproduction.bytes;
    return true;
}

ProjectEvidence TimelineSession::project_evidence() const {
    ProjectEvidence out;
    out.loaded = from_project();
    out.load_path = request_.project_load_path;
    out.load_format = project_.format;
    if (!project_.models.empty()) {
        out.model_reference = project_.models[0].reference;
        out.motion_reference = project_.models[0].motion_source;
    }
    out.record_end = project_record_end_;
    out.live_end = static_cast<int>(scene_.timeline.end);
    out.graph_source = ik_graph_source_;
    if (has_ik_graph_) {
        const std::string text = ik_graph_text();
        out.graph_bytes = text.size();
        out.graph_sha256 = ik_graph_sha256();
        out.graph_carrier = project_blob_carrier(text);
    } else {
        out.graph_carrier = "absent";
    }
    out.camera_keys = scene_.camera_keyframes.size();
    if (!scene_.models.empty()) {
        const Motion &motion = scene_.models[0].motion;
        out.bone_keys = motion.bone_keyframe_count();
        out.morph_keys = motion.morph_keyframe_count();
        for (const IkTrack &track : motion.ik_tracks) out.ik_keys += track.keyframes.size();
        for (const BoneTrack &track : motion.bone_tracks) {
            for (const BoneKeyframe &key : track.keyframes) {
                if (!key.raw_name_field.empty()) out.raw_name_fields++;
                if (!key.raw_interpolation.empty()) out.raw_interpolations++;
            }
        }
        for (const MorphTrack &track : motion.morph_tracks) {
            for (const MorphKeyframe &key : track.keyframes) {
                if (!key.raw_name_field.empty()) out.raw_name_fields++;
            }
        }
    }
    out.preserved_unknown_members = count_unknown_members(project_);
    return out;
}

MotionRange TimelineSession::shrink_last_frame_keys(std::vector<std::string> *deleted_bones,
                                                         std::string *problem) {
    if (problem != nullptr) problem->clear();
    if (deleted_bones != nullptr) deleted_bones->clear();
    if (scene_.models.empty()) {
        if (problem != nullptr) *problem = "the session has no model instance (no end frame to delete)";
        return refresh_after_edit();
    }
    const FrameIndex last = scene_.models[0].motion.max_frame;
    std::vector<std::string> names;
    for (const BoneTrack &track : scene_.models[0].motion.bone_tracks) {
        for (const BoneKeyframe &key : track.keyframes) {
            if (key.frame == last) {
                names.push_back(track.bone_name);
                break;
            }
        }
    }
    int removed = 0;
    int refused = 0;
    // 这一串删键是一次编辑行动 ⇒ 一次事务、一次一步撤销；没有这个括弧，每一条 delta 都会落到事务外（那正是「某个入口忘了开事务」的可见面）。
    EditGesture shrink_gesture(undo_stack_, "shrink-last-frame-keys");
    for (const std::string &name : names) {
        EditRequest request;
        request.kind = EditKind::Delete;
        request.frame = static_cast<int>(last);
        request.bone_name = name;
        const EditOutcome outcome = apply_edit_request(*this, request, nullptr, &carrier_);
        if (outcome.ok) {
            removed++;
            edit_records_written_++;
            if (deleted_bones != nullptr) deleted_bones->push_back(name);
        } else {
            refused++;
            if (problem != nullptr && problem->empty()) *problem = outcome.problem;
        }
    }
    const MotionRange range = refresh_after_edit();
    const std::string shrink_log = shrink_line(last, removed, refused, range);
    log_.push_back(shrink_log);
    meta_.log.push_back(shrink_log);
    return range;
}

std::string TimelineSession::shrink_line(FrameIndex last, int removed, int refused,
                                         const MotionRange &range) {
    return "[WARN] timeline: $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 is injected: the keys on the end frame (frame " +
           std::to_string(last) + ") were deleted" + std::to_string(removed) + " bone keys deleted"
           " (through the ONLY write-back seam, apply_edit_request in session/edit_seam.h)" +
           (refused != 0 ? "; another " + std::to_string(refused) + " entries were refused by the operator (named above)" : "") +
           " => the live range timeline_end " + std::to_string(range.timeline_end_before) + " -> " +
           std::to_string(range.timeline_end_after) + "; the LOAD RECORD end_frame=" +
           std::to_string(meta_.end_frame) + " was not touched by a single character (it is the diagnostic one)."
           " This is a TEST INJECTION (counter-proof (ii): make the play still stop by the load record => the case must go red),"
           " not a normal path.";
}

}  // namespace gui
}  // namespace mmdm
