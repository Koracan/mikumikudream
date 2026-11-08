#include "session/timeline.h"
#include "core/edit_data_write.h"

#include "core/env.h"
#include "core/physics_stepper.h"
#include "core/value_doors.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"
#include "session/phase_ledger.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "core/physics_profile.h"
#include "physics/physics_stepper_factory.h"
#include "report/manifest.h"
#include "report/digest.h"

#include <algorithm>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "session/timeline_internal.h"

using namespace mmdm::session::timeline_detail;

namespace mmdm {
namespace session {

UndoSubject undo_subject(const UndoEntry &entry) {
    UndoSubject subject;
    for (const EditDelta &delta : entry.deltas) {
        if (delta.kind == EditDeltaKind::MorphKey) {
            subject.present = true;
            subject.model = delta.morph.model;
            subject.morph = delta.morph.morph;
            subject.frame = delta.morph.frame;
            return subject;
        }
        if (delta.kind != EditDeltaKind::BoneKey)
            continue;
        subject.present = true;
        subject.model = delta.bone.model;
        subject.bone = delta.bone.bone;
        subject.frame = delta.bone.frame;
        return subject;
    }
    return subject;
}

namespace {
ControllerKeyRestore controller_restore_target(const ControllerKeyDelta &controller, bool undo) {
    ControllerKeyRestore restore;
    restore.model = controller.model;
    restore.name = controller.name;
    restore.track_present = undo ? controller.had_track : controller.has_track;
    restore.parent_bone = undo ? controller.parent_bone_before : controller.parent_bone_after;
    restore.rest = undo ? controller.rest_before : controller.rest_after;
    restore.frame = controller.frame;
    restore.record_present = undo ? controller.had_key : controller.has_key;
    restore.record = undo ? controller.before : controller.after;
    //   一整条轨道被丢掉的那一笔：撤销时它要带着原来的那些键回来。
    if (undo)
        restore.keys = controller.keys_before;
    return restore;
}

MorphKeyRestore morph_restore_target(const MorphKeyDelta &morph, bool undo) {
    MorphKeyRestore restore;
    restore.model = morph.model;
    restore.morph = morph.morph;
    restore.frame = morph.frame;
    if (undo) {
        restore.record_present = morph.had_key;
        restore.record = morph.before;
        restore.drop_track_if_empty = (!morph.had_key && morph.track_created);
    } else {
        restore.record_present = morph.has_key;
        restore.record = morph.after;
        restore.drop_track_if_empty = false;
    }
    return restore;
}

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

}

UndoOutcome TimelineSession::undo(std::size_t model) { return redo_or_undo(true, model); }
UndoOutcome TimelineSession::redo(std::size_t model) { return redo_or_undo(false, model); }

UndoOutcome TimelineSession::redo_or_undo(bool undo_direction, std::size_t model) {
    //   这一步把一份值改回去：它不是一笔编辑，于是这一步里撤销栈不长（否则这一步自己成了一条新记录）。
    const bool the_history_was_closed = the_history_is_closed();
    struct TheHistoryReopens {
        TimelineSession &session;
        bool was_closed;
        ~TheHistoryReopens() {
            if (!was_closed)
                session.open_the_history();
        }
    } the_history_reopens{*this, the_history_was_closed};
    close_the_history();
    UndoOutcome out;
    out.attempted = true;
    out.depth_before = undo_stack_.depth();
    out.cursor_before = undo_stack_.cursor();
    out.top_before = undo_stack_.top_serialized();

    const UndoEntry *entry = undo_direction ? undo_stack_.entry_above() : undo_stack_.entry_below();
    const std::string action = undo_direction ? "undo" : "redo";
    if (entry == nullptr) {
        out.problem =
            std::string("undo stack: there is nothing to ") + action + " (depth=" + std::to_string(out.depth_before) +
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
    out.graph_sha256_before = ik_graph_sha256(model);
    //   这一步之后的当前模型：调用者点名的那一格；撤销一次追加会把它改到还在的那一个上，
    //   撤销一次重排会让它跟着自己那一份实例换位置（下面那一条 delta 自己算）。
    out.landed_model = model;
    const ModelValue *standing = edit_.model_at(model);
    const int standing_identity = standing == nullptr ? 0 : standing->model_identity();

    const std::size_t count = entry->deltas.size();
    for (std::size_t step = 0; step < count; step++) {
        const std::size_t index = undo_direction ? (count - 1 - step) : step;
        const EditDelta &delta = entry->deltas[index];
        if (delta.kind == EditDeltaKind::ModelAppend) {
            const ModelAppendDelta &appended = delta.model_append;
            if (undo_direction) {
                std::string remove_error;
                if (!remove_the_model(appended.index, nullptr, &remove_error)) {
                    out.problem = std::string("undo stack: ") + action + " was refused while taking the " +
                                  std::to_string(step + 1) + "/" + std::to_string(count) +
                                  "-th delta (an appended model) back out (" + remove_error +
                                  "). The cursor does NOT move (this step did not happen); the ones already applied"
                                  " stay in the data truthfully";
                    break;
                }
                //   An empty value has no landed model: answer with an out of range position, not with a 0.
                out.landed_model = edit_.models() == 0 ? edit_.models() : std::min(appended.index, edit_.models() - 1);
            } else {
                std::size_t landed = 0;
                std::string append_error;
                if (!append_the_model(appended.model, &landed, nullptr, &append_error)) {
                    out.problem = std::string("undo stack: ") + action + " was refused while putting the " +
                                  std::to_string(step + 1) + "/" + std::to_string(count) +
                                  "-th delta (an appended model) back in (" + append_error +
                                  "). The cursor does NOT move (this step did not happen); the ones already applied"
                                  " stay in the data truthfully";
                    break;
                }
                out.landed_model = landed;
            }
            if (step + 1 == count)
                out.ok = true;
            continue;
        }
        if (delta.kind == EditDeltaKind::ModelRemove) {
            const ModelRemoveDelta &taken = delta.model_remove;
            if (undo_direction) {
                const std::size_t restored = restore_the_model(taken);
                //   回来的那一份站在它原来的下标上：调用者站着的那一份排在它后面时跟着往后挪一格，否则还是它自己。
                out.landed_model = std::min(model + (model >= restored ? 1 : 0), edit_.models() - 1);
            } else {
                std::string remove_error;
                if (!remove_the_model(taken.index, nullptr, &remove_error)) {
                    out.problem = std::string("undo stack: ") + action + " was refused while taking the " +
                                  std::to_string(step + 1) + "/" + std::to_string(count) +
                                  "-th delta (a model that was taken out) back out again (" + remove_error +
                                  "). The cursor does NOT move (this step did not happen); the ones already applied"
                                  " stay in the data truthfully";
                    break;
                }
                //   重做一次删除与那条手势同一句：拿走的就是站着的那一份时由同下标那一份接替（末位是前一个），
                //   否则站着的还是同一个实例，只因前面的空位往前挪一格。
                if (edit_.models() == 0)
                    out.landed_model = edit_.models();
                else if (model > taken.index)
                    out.landed_model = model - 1;
                else if (model == taken.index)
                    out.landed_model = std::min(taken.index, edit_.models() - 1);
                else
                    out.landed_model = model;
            }
            if (step + 1 == count)
                out.ok = true;
            continue;
        }
        if (delta.kind == EditDeltaKind::ModelMove) {
            const ModelMoveDelta &move = delta.model_move;
            //   这一笔说的是哪一份实例、它从哪儿挪到哪儿：撤销把它从 to 挪回 from，重做把它从 from 挪到 to。
            //   先按身份认它现在站在哪儿：记下来的位置若对不上，这一笔不是"再挪一次"就能恢复的那一份。
            const std::size_t leaving = undo_direction ? move.to : move.from;
            const std::size_t landing = undo_direction ? move.from : move.to;
            const std::size_t standing = index_of_the_model(move.identity);
            if (standing != leaving) {
                out.problem = std::string("undo stack: ") + action + " was refused while restoring the " +
                              std::to_string(step + 1) + "/" + std::to_string(count) +
                              "-th delta (a model move): the model " + model_identity_text(move.identity) +
                              " stands at position " + std::to_string(standing) + " and this record left it at " +
                              std::to_string(leaving) + " (the value holds " + std::to_string(edit_.models()) +
                              " model instance(s)). The cursor does NOT move (this step did not happen); the ones"
                              " already applied stay in the data truthfully";
                break;
            }
            move_the_model_slot(leaving, landing);
            frame_cache_.clear();
            frames_.clear();
            replay_watermarks_.clear();
            //   撤销一次重排之后会话该按哪一份回答：调用者站着的那一份实例（它自己也可能被这一次挪动搬走了）。
            const std::size_t standing_after = index_of_the_model(standing_identity);
            if (standing_after < edit_.models())
                out.landed_model = standing_after;
            if (step + 1 == count)
                out.ok = true;
            continue;
        }
        if (delta.kind == EditDeltaKind::IkGraph) {
            const IkGraphDelta &image = delta.graph_image;
            //   还原落在这一笔自己点名的那一份模型上：图绑到模型上仍按名字加骨数，落错一份当场按名拒绝。
            const std::string &text = undo_direction ? image.graph_before : image.graph_after;
            out.graph_model = image.model;
            if (text.empty()) {
                clear_ik_graph(image.model);
                out.graph_restored = true;
            } else {
                std::string graph_error;
                const std::string &source = undo_direction ? image.source_before : image.source_after;
                const std::string &origin = undo_direction ? image.origin_before : image.origin_after;
                out.graph_restored = set_ik_graph_text(image.model, text, source, origin, &graph_error);
                if (!out.graph_restored)
                    out.graph_problem = graph_error;
            }
            if (!out.graph_restored) {
                out.problem = std::string("undo stack: ") + action + " was refused while restoring the " +
                              std::to_string(step + 1) + "/" + std::to_string(count) +
                              "-th delta (the constraint graph of model " + std::to_string(image.model) +
                              ") (the session's single graph write point says:" + out.graph_problem +
                              "). The cursor does NOT move (this step did not happen)";
                break;
            }
            if (step + 1 == count)
                out.ok = true;
            continue;
        }
        if (delta.kind == EditDeltaKind::ControllerKeys) {
            const ControllerKeyRestore restore = controller_restore_target(delta.controller, undo_direction);
            std::string restore_error;
            if (!restore_the_controller_track(restore, restore_error)) {
                out.restore_problem = restore_error;
                out.problem = std::string("undo stack: ") + action + " was refused while restoring the " +
                              std::to_string(step + 1) + "/" + std::to_string(count) +
                              "-th delta (a controller track) (" + restore_error +
                              "). The cursor does NOT move (this step did not happen); the ones already applied"
                              " stay in the data truthfully";
                break;
            }
            if (step + 1 == count)
                out.ok = true;
            continue;
        }
        if (delta.kind == EditDeltaKind::IkSwitch) {
            const IkSwitchDelta &ik = delta.ik_switch;
            IkSwitchRestore restore;
            restore.model = ik.model;
            restore.bone = ik.bone;
            restore.frame = ik.frame;
            restore.record_present = undo_direction ? ik.had_key : ik.has_key;
            restore.record = undo_direction ? ik.before : ik.after;
            restore.drop_track_if_empty = (!ik.had_key && ik.track_created);
            std::string restore_error;
            if (!restore_the_ik_switch(restore, restore_error)) {
                out.restore_problem = restore_error;
                out.problem = std::string("undo stack: ") + action + " was refused while restoring the " +
                              std::to_string(step + 1) + "/" + std::to_string(count) +
                              "-th delta (a model IK switch) (" + restore_error +
                              "). The cursor does NOT move (this step did not happen); the ones already applied"
                              " stay in the data truthfully";
                break;
            }
            if (step + 1 == count)
                out.ok = true;
            continue;
        }
        if (delta.kind == EditDeltaKind::MorphKey) {
            const MorphKeyRestore restore = morph_restore_target(delta.morph, undo_direction);
            const EditOutcome seam = apply_morph_restore_request(*this, restore, &carrier_);
            out.log = seam.log;
            if (!seam.ok) {
                out.restore_problem = seam.problem;
                out.problem =
                    std::string("undo stack: ") + action + " was refused while restoring the " +
                    std::to_string(step + 1) + "/" + std::to_string(count) + "-th delta (a morph key) (operator '" +
                    seam.operator_name + "' status=" + seam.status + "): " + seam.problem +
                    ". The cursor does NOT move (this step did not happen); the ones already applied stay in the"
                    " data truthfully";
                break;
            }
            if (step + 1 == count)
                out.ok = true;
            continue;
        }
        if (delta.kind == EditDeltaKind::CameraKey) {
            const CameraKeyDelta &camera = delta.camera;
            CameraKeyRestore restore;
            restore.frame = camera.frame;
            restore.index = camera.index;
            restore.record_present = undo_direction ? camera.had_key : camera.has_key;
            restore.record = undo_direction ? camera.before : camera.after;
            //   镜头不驱动任何一根骨：撤销这一笔也不碰物理世界，与写它 / 删它那一下同一句。
            note_the_camera_track_edit(restore.frame);
            std::string restore_error;
            if (!restore_the_camera_key(restore, restore_error)) {
                out.restore_problem = restore_error;
                out.problem = std::string("undo stack: ") + action + " was refused while restoring the " +
                              std::to_string(step + 1) + "/" + std::to_string(count) +
                              "-th delta (a camera key of the scene's track) (" + restore_error +
                              "). The cursor does NOT move (this step did not happen); the ones already applied"
                              " stay in the data truthfully";
                break;
            }
            if (step + 1 == count)
                out.ok = true;
            continue;
        }
        if (delta.kind != EditDeltaKind::BoneKey) {
            out.problem =
                std::string("undo stack: one delta in this transaction has a kind with no restore path (kind=") +
                std::to_string(static_cast<int>(delta.kind)) + ")." + action +
                " stopping here: THE ONES ALREADY APPLIED STAY IN THE DATA, and this function does not pretend to be atomic";
            break;
        }
        const BoneKeyRestore restore = restore_target(delta.bone, undo_direction);
        const EditOutcome seam = apply_restore_request(*this, restore, nullptr, &carrier_);
        out.log = seam.log;
        if (!seam.ok) {
            out.restore_problem = seam.problem;
            out.problem =
                std::string("undo stack: ") + action + " was refused while restoring the " + std::to_string(step + 1) +
                "/" + std::to_string(count) + " deltas (operator '" + seam.operator_name + "' status=" + seam.status +
                "): " + seam.problem +
                ". The cursor does NOT move (this step did not happen); the ones already applied stay in the data truthfully";
            break;
        }
        if (step + 1 == count)
            out.ok = true;
    }

    if (out.ok) {
        //   这一笔动的是它自己点名的那一份模型（骨键 / 形态键 / 图）；没有点名的那几种 delta 是场景的
        //   （一份模型进、出、挪位置），它们的版本在各自那一段里由场景那一处推进。
        out.range = recompute_the_range(out.landed_model, std::string("after the ") + action, false);
        undo_stack_.set_cursor(undo_direction ? (out.cursor_before - 1) : (out.cursor_before + 1));
    }
    out.depth_after = undo_stack_.depth();
    out.cursor_after = undo_stack_.cursor();
    out.top_after = undo_stack_.top_serialized();
    out.graph_sha256_after = ik_graph_sha256(model);
    log_.push_back(std::string("[INFO] timeline: ") + action + " '" + out.label + "' graph half: sha256 " +
                   (out.graph_sha256_before.empty() ? std::string("absent") : out.graph_sha256_before) + " -> " +
                   (out.graph_sha256_after.empty() ? std::string("absent") : out.graph_sha256_after) +
                   " (restored through the graph's single write point=" + (out.graph_restored ? "true" : "false") +
                   (out.graph_problem.empty() ? std::string() : (", named:" + out.graph_problem)) + ")");
    return out;
}

//   A controller restore lands on the action it names: the value it came from is replaced, the asset half is read
//   again through the record's source path by whoever reads it next.
bool TimelineSession::restore_the_controller_track(const ControllerKeyRestore &restore, std::string &error) {
    const ModelValue *held = edit_.model_at(restore.model);
    if (held == nullptr) {
        error = "the controller restore names model " + std::to_string(restore.model) +
                " but the edit data holds no such model";
        return false;
    }
    bool ok = false;
    MotionValue next = the_motion_with_the_controller_restore(held->motion(), restore, &ok, error);
    if (!ok)
        return false;
    MotionWrite write;
    write.model = restore.model;
    write.motion = std::move(next);
    write.motion_source = held->record().motion_source();
    EditDelta delta;
    std::string problem;
    const EditData next_edit = write_the_motion(edit_, write, &delta, &problem);
    if (!problem.empty()) {
        error = problem;
        return false;
    }
    take_the_edit(next_edit, delta);
    return true;
}

bool TimelineSession::restore_the_ik_switch(const IkSwitchRestore &restore, std::string &error) {
    const ModelValue *held = edit_.model_at(restore.model);
    if (held == nullptr) {
        error = "the IK switch restore names model " + std::to_string(restore.model) +
                " but the edit data holds no such model";
        return false;
    }
    bool ok = false;
    MotionValue next = the_motion_with_the_ik_switch_restore(held->motion(), restore, &ok, error);
    if (!ok)
        return false;
    MotionWrite write;
    write.model = restore.model;
    write.motion = std::move(next);
    write.motion_source = held->record().motion_source();
    EditDelta delta;
    std::string problem;
    const EditData next_edit = write_the_motion(edit_, write, &delta, &problem);
    if (!problem.empty()) {
        error = problem;
        return false;
    }
    take_the_edit(next_edit, delta);
    return true;
}

bool TimelineSession::restore_the_camera_key(const CameraKeyRestore &restore, std::string &error) {
    //   这一步把一条记录放回它自己那个位置：记录里的下标就是它当时站的地方，按帧号重新排一遍会把
    //   文件自己的记录顺序换成另一个顺序。
    std::vector<CameraKeyframe> rows = edit_.camera_keys().to_a_sequence();
    std::size_t at = rows.size();
    for (std::size_t index = 0; index < rows.size(); index++) {
        if (rows[index].frame == restore.frame) {
            at = index;
            break;
        }
    }
    if (restore.record_present) {
        if (at < rows.size())
            rows[at] = restore.record;
        else
            rows.insert(rows.begin() + static_cast<std::ptrdiff_t>(std::min(restore.index, rows.size())),
                        restore.record);
    } else if (at < rows.size()) {
        rows.erase(rows.begin() + static_cast<std::ptrdiff_t>(at));
    } else {
        error = "the camera track has no key at frame " + std::to_string(restore.frame) +
                ", so there is nothing to take out";
        return false;
    }
    CameraTrackWrite write;
    write.keys = PersistentVector<CameraKeyframe>::from_a_sequence(rows);
    write.source = edit_.camera_source();
    EditDelta delta;
    take_the_edit(write_the_camera_track(edit_, write, &delta), delta);
    return true;
}

bool TimelineSession::append_the_model(ModelValue model, std::size_t *index, EditDelta *delta, std::string *error) {
    if (error != nullptr)
        error->clear();
    //   A value that brings no number (loading, appending) takes the pool's next one; one that brings its own (a
    //   project file, a redo) keeps it, and the pool rises to meet it, so no number is ever handed out twice.
    const EditData before = edit_;
    ModelAddWrite write;
    write.model = std::move(model);
    write.at = edit_.models();
    write.has_an_identity = write.model.model_identity() != 0;
    write.identity = write.model.model_identity();
    EditDelta delta_cell;
    std::string problem;
    const EditData landed = add_a_model(edit_, write, &delta_cell, &problem);
    if (!problem.empty()) {
        if (error != nullptr)
            *error = problem;
        return false;
    }
    take_the_edit(landed, delta_cell);
    const std::size_t at = edit_.models() - 1;
    //   Installing the graph is part of this step: a graph that does not match the model that just landed takes the
    //   model back out with it, so a refusal leaves the value exactly as it was.
    if (!install_the_graph_the_request_named(at, error)) {
        edit_ = before;
        return false;
    }
    if (index != nullptr)
        *index = at;
    if (delta != nullptr)
        *delta = delta_cell;
    return true;
}

namespace {

//   一条向量里的一项挪位置：挪的是这几条向量里的同一份实例，所以只有这一处写法。
template <typename Entry> void move_the_entry(std::vector<Entry> &entries, std::size_t from, std::size_t to) {
    if (from == to || from >= entries.size() || to >= entries.size())
        return;
    Entry held = std::move(entries[from]);
    entries.erase(entries.begin() + static_cast<std::ptrdiff_t>(from));
    entries.insert(entries.begin() + static_cast<std::ptrdiff_t>(to), std::move(held));
}

std::string identities_text(const std::vector<std::string> &order) {
    std::string out;
    for (const std::string &identity : order)
        out += (out.empty() ? "" : ",") + identity;
    return out;
}

}

void TimelineSession::move_the_model_slot(std::size_t from, std::size_t to) {
    //   The order is one leaf of the value: moving a model writes that leaf and nothing else. The delta is the
    //   caller's (the gesture that asked for the move records it, an undo already carries it).
    EditDelta delta;
    take_the_edit(move_a_model(edit_, from, to, &delta, nullptr), delta);
}

std::size_t TimelineSession::index_of_the_model(int identity) const {
    for (std::size_t index = 0; index < edit_.models(); index++) {
        const ModelValue *model = edit_.model_at(index);
        if (model != nullptr && model->model_identity() == identity)
            return index;
    }
    return edit_.models();
}

std::string TimelineSession::model_identity_cell(std::size_t index) const {
    const ModelValue *model = edit_.model_at(index);
    return model == nullptr ? std::string() : model_identity_text(model->model_identity());
}

std::vector<std::string> TimelineSession::model_order() const {
    std::vector<std::string> order;
    order.reserve(edit_.models());
    for (std::size_t index = 0; index < edit_.models(); index++)
        order.push_back(model_identity_cell(index));
    return order;
}

bool TimelineSession::move_the_model(int identity, std::size_t to, std::string *problem) {
    if (problem != nullptr)
        problem->clear();
    const auto refuse = [problem](const std::string &message) {
        if (problem != nullptr)
            *problem = message;
        return false;
    };
    const std::size_t from = index_of_the_model(identity);
    if (from >= edit_.models()) {
        return refuse("the value holds " + std::to_string(edit_.models()) + " model instance(s) (" +
                      (edit_.models() == 0 ? std::string("none") : identities_text(model_order())) +
                      ") and none of them carries the identity " + model_identity_text(identity) +
                      ": a position is not an identity, so this is refused by name instead of being read as the"
                      " model 0");
    }
    if (to >= edit_.models()) {
        return refuse("the value holds " + std::to_string(edit_.models()) +
                      " model instance(s) and only the"
                      " positions 0.." +
                      std::to_string(edit_.models() - 1) + " exist (asked for position " + std::to_string(to) + ")");
    }
    if (from == to) {
        return refuse(model_identity_text(identity) + " already stands at position " + std::to_string(to) +
                      ": a gesture that changes nothing is not a gesture, so nothing was moved and no undo entry"
                      " was made");
    }
    move_the_model_slot(from, to);
    //   The order is a world input (a model's bodies are the bodies of the position it stands at), so the world
    //   cannot write its bodies back by the old order: this frame's resident state goes and the next reader of the
    //   world rebuilds it in the new order.
    frame_cache_.clear();
    frames_.clear();
    replay_watermarks_.clear();
    if (world_starts_over())
        world_frame_ = -1;
    else
        world_results_stale_ = true;
    log_.push_back("[INFO] timeline: the model " + model_identity_text(identity) + " moved from position " +
                   std::to_string(from) + " to " + std::to_string(to) + "; the order is now " +
                   identities_text(model_order()) +
                   " (the order is edit data: one gesture, one entry; the bodies of"
                   " a model are the bodies of its position, so the world is rebuilt on the next read)");
    return true;
}

bool TimelineSession::remove_the_model(std::size_t model, ModelRemoveDelta *taken, std::string *problem) {
    if (problem != nullptr)
        problem->clear();
    const ModelValue *held = edit_.model_at(model);
    if (held == nullptr) {
        if (problem != nullptr)
            *problem = "the value holds " + std::to_string(edit_.models()) + " model instance(s), so there is no model " +
                       std::to_string(model) +
                       " to take out (an out of range index is refused by name instead of being read as the last one)";
        return false;
    }
    EditDelta delta;
    EditData next = remove_a_model(edit_, model, &delta, problem);
    if (problem != nullptr && !problem->empty())
        return false;
    if (taken != nullptr)
        *taken = delta.model_remove;
    //   一笔编辑落在写吧台上：它在一层手势里时这一步自己就进撤销栈。
    take_the_edit(std::move(next), delta);
    return true;
}

std::size_t TimelineSession::restore_the_model(const ModelRemoveDelta &taken) {
    const std::size_t index = std::min(taken.index, edit_.models());
    //   The number is neither recycled nor handed out twice: the model comes back with its own, and the pool's
    //   cursor still stands where it stood.
    ModelAddWrite write;
    write.model = taken.model;
    write.at = index;
    write.has_an_identity = true;
    write.identity = taken.model.model_identity();
    EditDelta delta;
    std::string problem;
    const EditData next = restore_a_model(edit_, write, &delta, &problem);
    if (!problem.empty())
        log_.push_back("[WARN] timeline: the model " + model_identity_text(taken.model.model_identity()) +
                       " could not be put back (" + problem + ")");
    else
        take_the_edit(next, delta);
    return index;
}

//   这两格不再是"每条命令重算一次的大算盘"：每一份动作自己那一格最后一帧就在那份值里，
//   这里只是把几份比一比，于是这一格相位账上不再有东西可读。
FrameIndex TimelineSession::true_max_key_frame(std::size_t model) const {
    const MotionValue *motion = edit_.motion_of(model);
    const FrameIndex true_max = motion == nullptr ? 0 : motion->max_frame();
    return std::max(true_max, camera_track_max_frame());
}

FrameIndex TimelineSession::camera_track_max_frame() const {
    FrameIndex last = 0;
    bool any = false;
    edit_.camera_keys().for_each([&last, &any](const CameraKeyframe &key) {
        if (!any || key.frame > last)
            last = key.frame;
        any = true;
    });
    return any ? last : 0;
}

FrameIndex TimelineSession::live_end_frame() const {
    FrameIndex live = camera_track_max_frame();
    for (std::size_t model = 0; model < edit_.models(); model++) {
        const MotionValue *motion = edit_.motion_of(model);
        if (motion != nullptr)
            live = std::max(live, motion->max_frame());
    }
    return live;
}

FrameIndex TimelineSession::timeline_end() const {
    const TimelineValue &timeline = edit_.project().timeline();
    if (timeline.end_pinned())
        return timeline.pinned_end();
    const FrameIndex start = edit_.start_frame();
    const FrameIndex live = live_end_frame();
    return live > start ? live : start;
}

MotionRange TimelineSession::refresh_after_edit(std::size_t model, bool the_edit_data_changed) {
    return recompute_the_range(model, "after the edit", the_edit_data_changed);
}

bool TimelineSession::write_the_asked_edit(const TimelineEditKey &key, std::string *problem) {
    std::size_t model = edit_.models();
    for (std::size_t index = 0; index < edit_.models() && model == edit_.models(); ++index) {
        const ModelAsset *asset = asset_of(index);
        if (asset != nullptr && asset->skeleton.find(key.bone) >= 0)
            model = index;
    }
    if (model == edit_.models()) {
        if (problem != nullptr) {
            *problem = "the bone '" + key.bone + "' this run was asked to write a key on is in none of the " +
                       std::to_string(edit_.models()) +
                       " model(s) of this session, so there is no model to write it into; nothing was done";
        }
        return false;
    }
    EditRequest edit;
    edit.model = model;
    edit.kind = EditKind::Set;
    edit.frame = static_cast<int>(key.frame);
    edit.bone_name = key.bone;
    edit.transform.translate = key.translation;
    edit.has_translation = true;
    const EditOutcome outcome = apply_edit_request(*this, edit, nullptr, &carrier_);
    if (!outcome.ok) {
        if (problem != nullptr) {
            *problem = "the key this run was asked to write (bone '" + key.bone + "', frame " +
                       std::to_string(key.frame) + ") was refused by the write-back seam (operator '" +
                       outcome.operator_name + "' status=" + outcome.status +
                       "): " + (outcome.problem.empty() ? std::string("no reason was given") : outcome.problem) +
                       "; nothing was done";
        }
        return false;
    }
    edit_records_written_++;
    refresh_after_edit(model);
    const std::string line = "[INFO] timeline: this run was asked for one key and wrote it through the write-back"
                             " seam (bone '" +
                             key.bone + "', frame " + std::to_string(key.frame) + ", model " + std::to_string(model) +
                             "); the world was judged on that edit and this frame was published again";
    log_.push_back(line);
    return true;
}

void TimelineSession::follow_the_current_model(std::size_t model) {
    const MotionRange range = recompute_the_numbers(model);
    //   换模型不是一次编辑：动作数据一个字节没变，所以帧缓存不丢、编辑版本不动（同一帧的姿态还是那一份，
    //   11 的几何格与 09 的派生量都不该因为「现在站在谁身上」而重算一遍）。只有 live range 真的换了跨度时，
    //   世界那一路的输入才是另一个，下一次 seek 自己重建。
    if (range.changed)
        world_results_stale_ = true;
    const FrameIndex end = timeline_end();
    if (display_frame_ >= 0 && static_cast<FrameIndex>(display_frame_) > end)
        stand_on(end);
}

MotionRange TimelineSession::recompute_the_range(std::size_t model, const std::string &why,
                                                 bool the_edit_data_changed) {
    MotionRange range = recompute_the_numbers(model);
    //   What this edit could take: read before the judgement, because the judgement decides whether it is taken.
    const std::size_t the_entries_it_could_take = frame_cache_.size();
    frames_.clear();
    replay_watermarks_.clear();
    //   An edit is judged only while a world stands to be kept or discarded: before the first world exists there is
    //   nothing for it to reach, so neither cell moves and the session behaves the way it always did. With physics
    //   off there is no stepper, and the pose this session evaluated is the world an edit is judged against.
    const bool a_world_stands =
        owned_stepper_ != nullptr ? world_readings().has_world : (world_frame_ >= 0 && !world_results_stale_);
    const bool it_reaches = the_edit_at_hand_reaches_the_world();
    if (a_world_stands) {
        if (it_reaches)
            ++world_edits_touched_;
        else
            ++world_edits_untouched_;
    }
    const bool reaches = !a_world_stands || it_reaches;
    if (reaches) {
        if (world_starts_over()) {
            world_frame_ = -1;
        } else {
            world_results_stale_ = true;
        }
    }
    //   An edit that reaches the world takes every entry away: the bytes of a frame are a function of the world,
    //   and the world is one for the whole scene. An edit that reaches nothing takes only the edited model's half
    //   of every entry away -- that is what the entries' own per-model keys already say, so they stay.
    const bool the_whole_entry_goes = reaches;
    if (the_whole_entry_goes)
        frame_cache_.clear();
    range.cache_entries_dropped = the_whole_entry_goes ? the_entries_it_could_take : 0;
    (void)the_edit_data_changed;
    log_.push_back("[INFO] timeline: the motion range recomputed " + why + ": model " + std::to_string(model) +
                   " max_frame " + std::to_string(range.max_frame_before) + " -> " +
                   std::to_string(range.max_frame_after) + "; timeline end frame " +
                   std::to_string(range.timeline_end_before) + " -> " + std::to_string(range.timeline_end_after) +
                   "; frame cache " +
                   (the_whole_entry_goes ? ("invalidated " + std::to_string(range.cache_entries_dropped) + " entries")
                                         : ("kept " + std::to_string(the_entries_it_could_take) + ", and model " +
                                            std::to_string(model) + "'s half of every one of them is gone")) +
                   " (max_frame is a derived quantity: this function recomputes it and stores no second true value)" +
                   "; this edit " +
                   (reaches ? "reaches the physics world, so the world is discarded and runs again from the start frame"
                            : "reaches no physics, so the world is KEPT where it stands and this frame is recomputed"
                              " and republished from it") +
                   (range.stale_before.empty() ? "" : "; the naming before the recompute: " + range.stale_before));
    //   The world still stands where it stood: what it wrote back into this frame is unchanged, so the frame is
    //   computed again on that write-back instead of on a world that ran again.
    if (!reaches && display_frame_ >= 0 && world_frame_ == display_frame_ && !world_results_stale_ &&
        republish_the_frame(static_cast<FrameIndex>(display_frame_))) {
        const FrameIndex frame = static_cast<FrameIndex>(display_frame_);
        note_the_frame_as_reached(frame, frame_identity_cells(frame), pose_watermark(),
                                  owned_stepper_ != nullptr && owned_stepper_->last_frame_advanced());
    }
    return range;
}

MotionRange TimelineSession::recompute_the_numbers(std::size_t model) {
    MotionRange range;
    range.max_frame_before = motion_end(model);
    range.timeline_end_before = timeline_end();

    const MotionValue *model_motion = edit_.motion_of(model);
    const MotionValue no_motion;
    const MotionValue &held = model_motion != nullptr ? *model_motion : no_motion;
    range.stale_before = stale_max_frame_warning(held, edit_.camera_keys().to_a_sequence());

    const FrameIndex true_max = true_max_key_frame(model);
    range.max_frame_after = true_max;
    //   The end is derived on every read, so this function stores nothing: it only says where the span stands now.
    //   A pinned end does not move; without one it is the largest key of every model and of the camera track, never
    //   earlier than the start frame.
    range.timeline_end_after = timeline_end();
    range.changed =
        (range.max_frame_after != range.max_frame_before || range.timeline_end_after != range.timeline_end_before);
    range.stale_after = stale_max_frame_warning(held, edit_.camera_keys().to_a_sequence());
    return range;
}

namespace {

std::size_t count_unknown_members(const ProjectDocument &doc) {
    std::size_t count =
        doc.unknown.size() + doc.scene_unknown.size() + doc.viewport.unknown.size() + doc.session.unknown.size();
    for (const ProjectModel &model : doc.models)
        count += model.unknown.size() + model.graph.unknown.size();
    return count;
}

std::size_t count_unknown_members(const ProjectValue &project) {
    return project.unknown().size() + project.scene_unknown().size() + project.viewport().unknown.size() +
           project.session().unknown.size() + project.transform_unknown().size() + project.timeline_unknown().size();
}

}

void TimelineSession::fill_project_document(const std::string &path, std::size_t model, ProjectDocument *doc) const {
    (void)model;
    const ProjectValue &project = edit_.project();
    doc->format = project.format().empty() ? std::string(kProjectFormat) : project.format();
    doc->fps = kTimelineFPS;
    doc->start_frame = static_cast<int>(edit_.start_frame());
    //   The two end records are the ones this session read: a save writes them back, not a recomputation of them.
    doc->end_record = project.end_record();
    doc->end_live = project.end_live();
    doc->scene_camera_keys = edit_.camera_keys().to_a_sequence();
    doc->objects = project.objects();
    doc->gravity = project.gravity();
    doc->viewport = project.viewport();
    doc->viewport.camera_aspect = request_.camera_aspect;
    doc->viewport.frame = display_frame_ < 0 ? request_.start_frame : display_frame_;
    doc->session = project.session();
    doc->session.profile = request_.profile;
    doc->session.substeps = request_.substeps;
    doc->session.frame_cache = request_.frame_cache;
    doc->unknown = project.unknown();
    doc->transform_unknown = project.transform_unknown();
    doc->timeline_unknown = project.timeline_unknown();
    doc->scene_unknown = project.scene_unknown();
    //   A save does not invent models: a value that holds none writes none.
    doc->models.resize(edit_.models());
    for (std::size_t index = 0; index < doc->models.size(); index++) {
        const ModelValue *held = edit_.model_at(index);
        ProjectModel &written = doc->models[index];
        if (held == nullptr)
            continue;
        written.identity = held->model_identity();
        written.transform = held->static_half().transform();
        written.motion = the_motion_a_draft_writes(held->motion());
        written.unknown = held->record().unknown();
        written.graph.present = held->graph().present();
        written.graph.format = written.graph.present ? std::string(kProjectIkGraphFormat) : std::string();
        written.graph.source = held->graph().source();
        written.graph.bytes = held->graph().text();
        //   The source of a model and the source of its action both come from that model's own record: a segment per
        //   model, with no "the document's segment first and the instance as the fallback" layer.
        const std::string &source = held->record().source_path();
        const std::string &motion_source = held->record().motion_source();
        written.reference = source.empty() ? std::string() : project_relative_reference(path, source);
        written.motion_source = motion_source.empty() ? std::string() : project_relative_reference(path, motion_source);
    }
}

bool TimelineSession::save_project(const std::string &path, std::size_t model, ProjectEvidence *evidence) {
    if (evidence != nullptr)
        evidence->error.clear();
    ProjectDocument doc;
    fill_project_document(path, model, &doc);
    std::string text;
    std::string error;
    if (!project_write(doc, &text, &error)) {
        if (evidence != nullptr)
            evidence->error = error;
        log_.push_back(error);
        last_error_ = error;
        return false;
    }
    const std::size_t depth_before = undo_stack_.depth();
    const std::size_t cursor_before = undo_stack_.cursor();
    const std::string top_before = undo_stack_.top_serialized();
    std::string write_error;
    const bool wrote = write_binary_file(path, text.data(), text.size(), &write_error);
    const std::size_t depth_after = undo_stack_.depth();
    const std::size_t cursor_after = undo_stack_.cursor();
    const std::string top_after = undo_stack_.top_serialized();
    if (!wrote) {
        if (evidence != nullptr)
            evidence->error = write_error;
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
        evidence->model_references.clear();
        for (const ProjectModel &written : doc.models)
            evidence->model_references.push_back(written.reference);
        evidence->motion_reference = model < doc.models.size() ? doc.models[model].motion_source : std::string();
        //   这几格说的是当前这一份模型手上那一张图（别的模型各自那一张在它自己那一段里，各有 sha）。
        const ProjectIkGraph no_graph;
        const ProjectIkGraph &current_graph = model < doc.models.size() ? doc.models[model].graph : no_graph;
        evidence->graph_carrier = current_graph.present ? project_blob_carrier(current_graph.bytes) : "absent";
        evidence->graph_bytes = current_graph.bytes.size();
        evidence->graph_source = current_graph.source;
        evidence->record_end = doc.end_record;
        evidence->live_end = doc.end_live;
    }
    log_.push_back(
        "[INFO] timeline: the project file was written: '" + path + "' " + std::to_string(text.size()) +
        " bytes sha256=" + sha256_of_text(text) + "; the edit data is EMBEDDED (bone keys " +
        std::to_string(bone_keys()) + " / morph keys " + std::to_string(morph_keys()) + " / camera keys " +
        std::to_string(edit_.camera_keys().size()) + "); the graph blob of model " + std::to_string(model) + " " +
        (model < doc.models.size() && doc.models[model].graph.present
             ? (std::to_string(doc.models[model].graph.bytes.size()) + " bytes (carrier " +
                std::string(project_blob_carrier(doc.models[model].graph.bytes)) + ")")
             : std::string("absent")) +
        "; end frame: the load record end=" + std::to_string(doc.end_record) + " the live value end_live=" +
        std::to_string(doc.end_live) + "; * saving is NOT an undoable action: depth=" + std::to_string(depth_before) +
        " cursor=" + std::to_string(cursor_before) + " top of stack " + std::to_string(top_before.size()) +
        " bytes sha256=" + (top_before.empty() ? std::string("<no top of stack>") : sha256_of_text(top_before)) +
        " - bit-for-bit unchanged before and after the write (the stack does NOT go into the project file) *");
    return true;
}

bool TimelineSession::write_motion_bytes(std::size_t model, std::vector<std::uint8_t> *out, std::string *error) {
    const ModelValue *held = edit_.model_at(model);
    const ModelAsset *asset = asset_of(model);
    if (held == nullptr || asset == nullptr) {
        if (error != nullptr)
            *error = "this session holds " + std::to_string(edit_.models()) +
                     " model(s) and the one whose motion was asked for is not one of them";
        return false;
    }
    const MotionReproduction reproduction = reproduce_motion(held->motion(), asset->name,
                                                             std::vector<CameraKeyframe>(), std::vector<std::uint8_t>());
    if (!reproduction.ok) {
        if (error != nullptr)
            *error = "encoding this model's motion into VMD failed:" + reproduction.error;
        return false;
    }
    for (const std::string &line : reproduction.warnings)
        log_.push_back("[WARN] vmd: " + line);
    *out = reproduction.bytes;
    return true;
}

bool TimelineSession::write_camera_bytes(std::vector<std::uint8_t> *out, std::string *error) {
    io::VmdFile file;
    file.version = 2;
    file.camera_keys.reserve(edit_.camera_keys().size());
    edit_.camera_keys().for_each(
        [&file](const CameraKeyframe &keyframe) { file.camera_keys.push_back(to_vmd_camera_key(keyframe)); });
    std::vector<std::string> warnings;
    std::string write_error;
    if (!io::write_vmd_bytes(file, *out, &write_error, &warnings)) {
        if (error != nullptr)
            *error = "encoding this scene's camera track into VMD failed:" + write_error;
        return false;
    }
    for (const std::string &line : warnings)
        log_.push_back("[WARN] vmd: " + line);
    return true;
}

std::string TimelineSession::model_reference(std::size_t index) const {
    const ModelValue *held = edit_.model_at(index);
    if (held == nullptr)
        return std::string();
    return held->record().reference().empty() ? held->record().source_path() : held->record().reference();
}

ProjectEvidence TimelineSession::project_evidence(std::size_t model) const {
    ProjectEvidence out;
    out.loaded = from_project();
    out.load_path = request_.project_load_path;
    out.load_format = edit_.project().format();
    for (std::size_t index = 0; index < edit_.models(); index++)
        out.model_references.push_back(model_reference(index));
    //   The action's source is the one this model's record carries; a session that was not opened from a project file
    //   has no document segment to report (a plain load writes its path on the record, not into a document).
    if (from_project() && model < edit_.models() && edit_.model_at(model) != nullptr)
        out.motion_reference = edit_.model_at(model)->record().motion_source();
    out.record_end = edit_.project().end_record();
    out.live_end = static_cast<int>(timeline_end());
    out.graph_source = ik_graph_source(model);
    if (has_ik_graph(model)) {
        const std::string text = ik_graph_text(model);
        out.graph_bytes = text.size();
        out.graph_sha256 = ik_graph_sha256(model);
        out.graph_carrier = project_blob_carrier(text);
    } else {
        out.graph_carrier = "absent";
    }
    out.camera_keys = edit_.camera_keys().size();
    if (const MotionValue *held_motion = edit_.motion_of(model)) {
        const MotionValue &motion = *held_motion;
        out.bone_keys = motion.bone_keyframe_count();
        out.morph_keys = motion.morph_keyframe_count();
        motion.ik_tracks().for_each([&out](const IkTrackValue &track) { out.ik_keys += track.keyframes.size(); });
        motion.bone_tracks().for_each([&out](const BoneTrackValue &track) {
            track.keyframes.for_each([&out](const BoneKeyframe &key) {
                if (!key.raw_name_field.empty())
                    out.raw_name_fields++;
                if (!key.raw_interpolation.empty())
                    out.raw_interpolations++;
            });
        });
        motion.morph_tracks().for_each([&out](const MorphTrackValue &track) {
            track.keyframes.for_each([&out](const MorphKeyframe &key) {
                if (!key.raw_name_field.empty())
                    out.raw_name_fields++;
            });
        });
    }
    out.preserved_unknown_members = count_unknown_members(edit_.project());
    return out;
}

}
}
