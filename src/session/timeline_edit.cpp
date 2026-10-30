#include "session/timeline.h"

#include "core/env.h"
#include "core/physics_stepper.h"
#include "eval/motion_edit.h"
#include "eval/vmd_draft.h"
#include "session/digest_sources.h"
#include "session/phase_ledger.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "io/pmx_reader.h"
#include "io/vmd_reader.h"
#include "physics/physics_inputs.h"
#include "physics/physics_profile.h"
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

using namespace mmdm::gui::timeline_detail;

namespace mmdm {
namespace gui {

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
    const int standing_identity = model < scene_.models.size() ? scene_.models[model].identity : 0;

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
                //   场景空了就没有"落到的模型"：报一个越界下标（与"当前模型缺席"同一句），不报一个 0。
                out.landed_model =
                    scene_.models.empty() ? scene_.models.size() : std::min(appended.index, scene_.models.size() - 1);
            } else {
                std::size_t landed = 0;
                std::string append_error;
                if (!append_model(appended.model, &landed, &append_error)) {
                    out.problem = std::string("undo stack: ") + action + " was refused while putting the " +
                                  std::to_string(step + 1) + "/" + std::to_string(count) +
                                  "-th delta (an appended model) back in (" + append_error +
                                  "). The cursor does NOT move (this step did not happen); the ones already applied"
                                  " stay in the data truthfully";
                    break;
                }
                out.landed_model = landed;
            }
            note_edit_data_may_have_changed();
            if (step + 1 == count)
                out.ok = true;
            continue;
        }
        if (delta.kind == EditDeltaKind::ModelRemove) {
            const ModelRemoveDelta &taken = delta.model_remove;
            if (undo_direction) {
                const std::size_t restored = restore_the_model(taken);
                //   回来的那一份站在它原来的下标上：调用者站着的那一份排在它后面时跟着往后挪一格，否则还是它自己。
                out.landed_model = std::min(model + (model >= restored ? 1 : 0), scene_.models.size() - 1);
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
                if (scene_.models.empty())
                    out.landed_model = scene_.models.size();
                else if (model > taken.index)
                    out.landed_model = model - 1;
                else if (model == taken.index)
                    out.landed_model = std::min(taken.index, scene_.models.size() - 1);
                else
                    out.landed_model = model;
            }
            note_edit_data_may_have_changed();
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
                              std::to_string(leaving) + " (the scene holds " + std::to_string(scene_.models.size()) +
                              " model instance(s)). The cursor does NOT move (this step did not happen); the ones"
                              " already applied stay in the data truthfully";
                break;
            }
            move_the_model_slot(leaving, landing);
            note_edit_data_may_have_changed();
            cache_.clear();
            frames_.clear();
            replay_watermarks_.clear();
            //   撤销一次重排之后会话该按哪一份回答：调用者站着的那一份实例（它自己也可能被这一次挪动搬走了）。
            const std::size_t standing_after = index_of_the_model(standing_identity);
            if (standing_after < scene_.models.size())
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
            if (!apply_controller_key_restore(scene_for_write_back(), restore, restore_error)) {
                out.restore_problem = restore_error;
                out.problem = std::string("undo stack: ") + action + " was refused while restoring the " +
                              std::to_string(step + 1) + "/" + std::to_string(count) +
                              "-th delta (a controller track) (" + restore_error +
                              "). The cursor does NOT move (this step did not happen); the ones already applied"
                              " stay in the data truthfully";
                break;
            }
            note_edit_data_may_have_changed(delta.controller.model);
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
            if (!apply_ik_switch_restore(scene_for_write_back(), restore, restore_error)) {
                out.restore_problem = restore_error;
                out.problem = std::string("undo stack: ") + action + " was refused while restoring the " +
                              std::to_string(step + 1) + "/" + std::to_string(count) +
                              "-th delta (a model IK switch) (" + restore_error +
                              "). The cursor does NOT move (this step did not happen); the ones already applied"
                              " stay in the data truthfully";
                break;
            }
            note_edit_data_may_have_changed(ik.model);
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
        if (subject.present && subject.model < scene_.models.size())
            note_edit_data_may_have_changed(subject.model);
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

bool TimelineSession::append_model(ModelInstance instance, std::size_t *index, std::string *error) {
    if (error != nullptr)
        error->clear();
    //   没有身份的那一份（装载 / 追加）在这里拿池发的一个号；带着身份回来的（工程文件、重做）就是它自己
    //   那一个，池跟着长到至少它，于是下发的号不会再撞上场景里已有的。
    if (instance.identity == 0)
        instance.identity = allocate_model_identity();
    raise_the_identity_cursor(instance.identity);
    instance.motion.max_frame = timeline_detail::max_motion_key_frame(instance.motion);
    scene_.models.push_back(std::move(instance));
    model_edit_versions_.push_back(0);
    const std::size_t landed = scene_.models.size() - 1;
    //   装图是这一步的一部分（见 install_the_graph_the_request_named）：对不上这份模型时，刚落进来的这一份
    //   连同它的图一起退回去，于是拒绝之后场景里一个字节都没变。
    if (!install_the_graph_the_request_named(landed, error)) {
        scene_.models.pop_back();
        model_edit_versions_.pop_back();
        return false;
    }
    if (index != nullptr)
        *index = landed;
    return true;
}

//   The one place the pool's cursor moves: a number this scene already carries raises it to at least that
//   number, and handing out the next one is the same move one step further. Nothing else writes it.
int TimelineSession::raise_the_identity_cursor(int identity) {
    identity_cursor_ = std::max(identity_cursor_, identity);
    return identity_cursor_;
}

int TimelineSession::allocate_model_identity() { return raise_the_identity_cursor(identity_cursor_ + 1); }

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
    move_the_entry(scene_.models, from, to);
    //   每一份模型自己的编辑版本跟着它自己走，不跟着位置走。
    model_edit_versions_.resize(std::max(model_edit_versions_.size(), scene_.models.size()));
    move_the_entry(model_edit_versions_, from, to);
    //   每一份模型自己那一张图住在它自己那一格：图跟着实例走，不跟着位置走。
    ik_graphs_.resize(std::max(ik_graphs_.size(), scene_.models.size()));
    move_the_entry(ik_graphs_, from, to);
    //   工程文件里那一段（它的来源引用与动作来源）也是按位置写的，于是它跟着同一份实例走；工程里没有记过模型时
    //   这一格是空的，挪它只会凭空造出几段空记录。
    if (!project_.models.empty()) {
        project_.models.resize(std::max(project_.models.size(), scene_.models.size()));
        move_the_entry(project_.models, from, to);
    }
}

std::size_t TimelineSession::index_of_the_model(int identity) const {
    for (std::size_t index = 0; index < scene_.models.size(); index++) {
        if (scene_.models[index].identity == identity)
            return index;
    }
    return scene_.models.size();
}

std::string TimelineSession::model_identity_cell(std::size_t index) const {
    if (index >= scene_.models.size())
        return std::string();
    const char *text = mmdm::environment("MMDM_MODEL_IDENTITY_FROM_POSITION");
    const bool from_the_position = text != nullptr && std::strcmp(text, "1") == 0;
    return model_identity_text(from_the_position ? static_cast<int>(index) + 1 : scene_.models[index].identity);
}

std::vector<std::string> TimelineSession::model_order() const {
    std::vector<std::string> order;
    order.reserve(scene_.models.size());
    for (std::size_t index = 0; index < scene_.models.size(); index++)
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
    if (from >= scene_.models.size()) {
        return refuse("the scene holds " + std::to_string(scene_.models.size()) + " model instance(s) (" +
                      (scene_.models.empty() ? std::string("none") : identities_text(model_order())) +
                      ") and none of them carries the identity " + model_identity_text(identity) +
                      ": a position is not an identity, so this is refused by name instead of being read as the"
                      " model 0");
    }
    if (to >= scene_.models.size()) {
        return refuse("the scene holds " + std::to_string(scene_.models.size()) +
                      " model instance(s) and only the"
                      " positions 0.." +
                      std::to_string(scene_.models.size() - 1) + " exist (asked for position " + std::to_string(to) +
                      ")");
    }
    if (from == to) {
        return refuse(model_identity_text(identity) + " already stands at position " + std::to_string(to) +
                      ": a gesture that changes nothing is not a gesture, so nothing was moved and no undo entry"
                      " was made");
    }
    move_the_model_slot(from, to);
    note_edit_data_may_have_changed();
    //   顺序是世界输入（一份模型的刚体属于它站的那个位置），所以世界不能再按旧的位置把那几批刚体写回模型：
    //   清掉这一帧的驻留状态，让下一次要世界的读按新的顺序重建它。
    cache_.clear();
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
    if (model >= scene_.models.size()) {
        if (problem != nullptr)
            *problem = "the scene holds " + std::to_string(scene_.models.size()) +
                       " model instance(s), so there is no model " + std::to_string(model) +
                       " to take out (an out of range index is refused by name instead of being read as the last one)";
        return false;
    }
    //   三处行李跟着这一份走：实例（动作、形态权重、变换、身份）、它自己那一张图、工程文件里它那一段。
    const bool in_project = model < project_.models.size();
    const bool has_slot = model < ik_graphs_.size();
    if (taken != nullptr) {
        *taken = ModelRemoveDelta{};
        taken->index = model;
        taken->had_project_record = in_project;
        taken->had_graph_slot = has_slot;
        if (in_project) {
            taken->reference = project_.models[model].reference;
            taken->motion_source = project_.models[model].motion_source;
        }
        if (has_slot) {
            const IkGraphSlot &slot = ik_graphs_[model];
            taken->graph_text = slot.has ? ik_constraint_graph_to_text(slot.graph) : std::string();
            taken->graph_source = slot.source;
            taken->graph_origin = slot.origin;
        }
        taken->model = std::move(scene_.models[model]);
    }
    if (in_project)
        project_.models.erase(project_.models.begin() + static_cast<std::ptrdiff_t>(model));
    if (has_slot)
        ik_graphs_.erase(ik_graphs_.begin() + static_cast<std::ptrdiff_t>(model));
    scene_.models.erase(scene_.models.begin() + static_cast<std::ptrdiff_t>(model));
    if (model < model_edit_versions_.size())
        model_edit_versions_.erase(model_edit_versions_.begin() + static_cast<std::ptrdiff_t>(model));
    note_edit_data_may_have_changed();
    return true;
}

std::size_t TimelineSession::restore_the_model(const ModelRemoveDelta &taken) {
    ModelInstance instance = taken.model;
    instance.motion.max_frame = timeline_detail::max_motion_key_frame(instance.motion);
    //   身份不回收也不重发：回来的是它自己那一个号，池的游标仍是发到过的最大值。
    raise_the_identity_cursor(instance.identity);
    const std::size_t index = std::min(taken.index, scene_.models.size());
    scene_.models.insert(scene_.models.begin() + static_cast<std::ptrdiff_t>(index), std::move(instance));
    model_edit_versions_.insert(model_edit_versions_.begin() + static_cast<std::ptrdiff_t>(index), 0);
    if (taken.had_project_record) {
        ProjectModel record;
        record.identity = taken.model.identity;
        record.reference = taken.reference;
        record.motion_source = taken.motion_source;
        record.transform = taken.model.transform;
        record.motion = taken.model.motion;
        const std::size_t at = std::min(index, project_.models.size());
        project_.models.insert(project_.models.begin() + static_cast<std::ptrdiff_t>(at), std::move(record));
    }
    if (taken.had_graph_slot || !taken.graph_text.empty()) {
        const std::size_t at = std::min(index, ik_graphs_.size());
        ik_graphs_.insert(ik_graphs_.begin() + static_cast<std::ptrdiff_t>(at), IkGraphSlot{});
        if (!taken.graph_text.empty()) {
            std::string graph_error;
            //   图从唯一那个写点回来（它自己那一份按骨名与骨数对账过，回来的是逐字节同一张图）。
            if (!set_ik_graph_text(at, taken.graph_text,
                                   taken.graph_source.empty() ? std::string("undo") : taken.graph_source,
                                   taken.graph_origin, &graph_error))
                log_.push_back("[WARN] timeline: the constraint graph of the model that came back could not be"
                               " restored (" +
                               graph_error + ")");
        }
    }
    note_edit_data_may_have_changed();
    return index;
}

FrameIndex TimelineSession::true_max_key_frame(std::size_t model) const {
    PhaseTimer timer(Phase::OutlineAndLiveRange);
    FrameIndex true_max = model < scene_.models.size() ? max_motion_key_frame(scene_.models[model].motion) : 0;
    return std::max(true_max, camera_track_max_frame());
}

FrameIndex TimelineSession::camera_track_max_frame() const {
    FrameIndex true_max = 0;
    for (const CameraKeyframe &key : scene_.camera_keyframes)
        true_max = std::max(true_max, key.frame);
    return true_max;
}

FrameIndex TimelineSession::live_end_frame() const {
    PhaseTimer timer(Phase::OutlineAndLiveRange);
    FrameIndex live = camera_track_max_frame();
    for (const ModelInstance &instance : scene_.models)
        live = std::max(live, max_motion_key_frame(instance.motion));
    return live;
}

MotionRange TimelineSession::refresh_after_edit(std::size_t model, bool the_edit_data_changed) {
    return recompute_the_range(model, "after the edit", the_edit_data_changed);
}

bool TimelineSession::write_the_asked_edit(const TimelineEditKey &key, std::string *problem) {
    std::size_t model = scene_.models.size();
    for (std::size_t index = 0; index < scene_.models.size() && model == scene_.models.size(); ++index) {
        if (scene_.models[index].skeleton().find(key.bone) >= 0)
            model = index;
    }
    if (model == scene_.models.size()) {
        if (problem != nullptr) {
            *problem = "the bone '" + key.bone + "' this run was asked to write a key on is in none of the " +
                       std::to_string(scene_.models.size()) +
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
    meta_.log.push_back(line);
    return true;
}

void TimelineSession::follow_the_current_model(std::size_t model) {
    const MotionRange range = recompute_the_numbers(model);
    //   换模型不是一次编辑：动作数据一个字节没变，所以帧缓存不丢、编辑版本不动（同一帧的姿态还是那一份，
    //   11 的几何格与 09 的派生量都不该因为「现在站在谁身上」而重算一遍）。只有 live range 真的换了跨度时，
    //   世界那一路的输入才是另一个，下一次 seek 自己重建。
    if (range.changed)
        world_results_stale_ = true;
    const FrameIndex end = scene_.timeline.end;
    if (display_frame_ >= 0 && static_cast<FrameIndex>(display_frame_) > end)
        stand_on(end, CursorMove::TheUserNamedIt);
}

MotionRange TimelineSession::recompute_the_range(std::size_t model, const std::string &why,
                                                 bool the_edit_data_changed) {
    MotionRange range = recompute_the_numbers(model);
    //   What this edit could take: read before the judgement, because the judgement decides whether it is taken.
    const std::size_t the_entries_it_could_take = cache_.size();
    frames_.clear();
    replay_watermarks_.clear();
    //   An edit is judged only while a world stands to be kept or discarded: before the first world exists there is
    //   nothing for it to reach, so neither cell moves and the session behaves the way it always did.
    const bool a_world_stands = owned_stepper_ != nullptr && world_readings().has_world;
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
    const bool the_whole_entry_goes = reaches || the_frame_cache_forgets_the_whole_entry();
    if (the_whole_entry_goes)
        cache_.clear();
    range.cache_entries_dropped = the_whole_entry_goes ? the_entries_it_could_take : 0;
    if (the_edit_data_changed)
        note_edit_data_may_have_changed(model);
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
    range.timeline_end_before = scene_.timeline.end;

    Motion camera_motion;
    camera_motion.camera_keyframes = scene_.camera_keyframes;
    const bool has_model = model < scene_.models.size();
    const Motion &model_motion = has_model ? scene_.models[model].motion : camera_motion;
    range.stale_before = stale_max_frame_warning(model_motion, camera_motion);

    const FrameIndex true_max = true_max_key_frame(model);
    const FrameIndex live_end = live_end_frame();

    range.max_frame_after = true_max;
    //   末尾与装载这份工程时走同一处（live_end_frame）：全部实例的键与镜头轨里最大的那一帧，不是"当前那一份"，
    //   于是换当前模型改不动它，删掉最长那一份的末尾键才让它缩。
    //   钉住的末尾是会话自己那一格；没有钉住时也不早于起始帧（从第 100000 帧开始的会话不是负长度的一段）。
    range.timeline_end_after = end_pinned_ ? scene_.timeline.end : std::max(live_end, scene_.timeline.start);
    range.changed =
        (range.max_frame_after != range.max_frame_before || range.timeline_end_after != range.timeline_end_before);
    if (has_model)
        scene_.models[model].motion.max_frame = true_max;
    if (!end_pinned_)
        scene_.timeline.end = range.timeline_end_after;
    range.stale_after = stale_max_frame_warning(model_motion, camera_motion);
    return range;
}

namespace {

//   反证用的那一句"空就补一份"：只有测试注入把它打开时，存盘才会为一份空场景凭空补出一份模型
//   （这正是从前那套行为，往返那条判据必须因此变红）。正常路径上它恒为假。
bool the_save_pads_an_empty_scene() {
    const char *text = mmdm::environment("MMDM_PROJECT_PAD_AN_EMPTY_SCENE");
    return text != nullptr && std::strcmp(text, "1") == 0;
}

std::size_t count_unknown_members(const ProjectDocument &doc) {
    std::size_t count =
        doc.unknown.size() + doc.scene_unknown.size() + doc.viewport.unknown.size() + doc.session.unknown.size();
    for (const ProjectModel &model : doc.models)
        count += model.unknown.size() + model.graph.unknown.size();
    return count;
}

}

void TimelineSession::fill_project_document(const std::string &path, std::size_t model, ProjectDocument *doc) const {
    doc->format = kProjectFormat;
    doc->fps = kTimelineFPS;
    doc->start_frame = static_cast<int>(scene_.timeline.start);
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
    //   0 份就写 0 份：存盘不发明模型（"空就补一份"只在注入下为了反证还存在）。
    doc->models.resize(scene_.models.empty() && the_save_pads_an_empty_scene() ? 1 : scene_.models.size());
    for (std::size_t index = 0; index < doc->models.size(); index++) {
        ProjectModel &written = doc->models[index];
        if (index < scene_.models.size()) {
            written.identity = scene_.models[index].identity;
            written.transform = scene_.models[index].transform;
            written.motion = scene_.models[index].motion;
            written.graph.present = has_ik_graph(index);
            written.graph.format = written.graph.present ? std::string(kProjectIkGraphFormat) : std::string();
            written.graph.source = written.graph.present ? ik_graph_source(index) : std::string();
            written.graph.bytes = written.graph.present ? ik_graph_text(index) : std::string();
        }
        //   每一份的来源与它动作的来源都从那一份实例上取：一段模型一个来源，没有"第 0 份替别人说话"，
        //   也没有"工程那一段优先、实例兜底"这一层。
        const std::string source = index < scene_.models.size() ? scene_.models[index].source_path : std::string();
        const std::string motion_source =
            index < scene_.models.size() ? scene_.models[index].motion_source : std::string();
        //   一份来源为空的模型（只有注入里那句"空就补一份"会造出来）不拿空路径去算相对路径。
        written.reference = source.empty() ? std::string() : project_relative_reference(path, source);
        written.motion_source = motion_source.empty() ? std::string() : project_relative_reference(path, motion_source);
    }
}

bool TimelineSession::save_project(const std::string &path, std::size_t model, ProjectEvidence *evidence) {
    if (evidence != nullptr)
        evidence->error.clear();
    ProjectDocument doc = project_;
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
        std::to_string(scene_bone_keys()) + " / morph keys " + std::to_string(scene_morph_keys()) + " / camera keys " +
        std::to_string(scene_.camera_keyframes.size()) + "); the graph blob of model " + std::to_string(model) + " " +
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
    if (model >= scene_.models.size()) {
        if (error != nullptr)
            *error = "this scene holds " + std::to_string(scene_.models.size()) +
                     " model instance(s) and the one whose motion was asked for is not one of them";
        return false;
    }
    const MotionReproduction reproduction =
        reproduce_motion(scene_.models[model], Motion(), std::vector<std::uint8_t>(), UnkeyedPlacement::Anchored);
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
    file.camera_keys.reserve(scene_.camera_keyframes.size());
    for (const CameraKeyframe &keyframe : scene_.camera_keyframes)
        file.camera_keys.push_back(to_vmd_camera_key(keyframe));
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
    if (index < project_.models.size())
        return project_.models[index].reference;
    if (index < scene_.models.size())
        return scene_.models[index].source_path;
    return std::string();
}

ProjectEvidence TimelineSession::project_evidence(std::size_t model) const {
    ProjectEvidence out;
    out.loaded = from_project();
    out.load_path = request_.project_load_path;
    out.load_format = project_.format;
    for (const ProjectModel &loaded : project_.models)
        out.model_references.push_back(loaded.reference);
    //   动作来源与下面的键数都是「当前模型那一份」的：工程里写下的那一段，或者读进来的那个文件。
    if (model < project_.models.size())
        out.motion_reference = project_.models[model].motion_source;
    out.record_end = project_record_end_;
    out.live_end = static_cast<int>(scene_.timeline.end);
    out.graph_source = ik_graph_source(model);
    if (has_ik_graph(model)) {
        const std::string text = ik_graph_text(model);
        out.graph_bytes = text.size();
        out.graph_sha256 = ik_graph_sha256(model);
        out.graph_carrier = project_blob_carrier(text);
    } else {
        out.graph_carrier = "absent";
    }
    out.camera_keys = scene_.camera_keyframes.size();
    if (model < scene_.models.size()) {
        const Motion &motion = scene_.models[model].motion;
        out.bone_keys = motion.bone_keyframe_count();
        out.morph_keys = motion.morph_keyframe_count();
        for (const IkTrack &track : motion.ik_tracks)
            out.ik_keys += track.keyframes.size();
        for (const BoneTrack &track : motion.bone_tracks) {
            for (const BoneKeyframe &key : track.keyframes) {
                if (!key.raw_name_field.empty())
                    out.raw_name_fields++;
                if (!key.raw_interpolation.empty())
                    out.raw_interpolations++;
            }
        }
        for (const MorphTrack &track : motion.morph_tracks) {
            for (const MorphKeyframe &key : track.keyframes) {
                if (!key.raw_name_field.empty())
                    out.raw_name_fields++;
            }
        }
    }
    out.preserved_unknown_members = count_unknown_members(project_);
    return out;
}

MotionRange TimelineSession::shrink_last_frame_keys(std::size_t model, std::vector<std::string> *deleted_bones,
                                                    std::string *problem) {
    if (problem != nullptr)
        problem->clear();
    if (deleted_bones != nullptr)
        deleted_bones->clear();
    if (model >= scene_.models.size()) {
        if (problem != nullptr)
            *problem = "the session has no model instance (no end frame to delete)";
        return refresh_after_edit(model);
    }
    const FrameIndex last = scene_.models[model].motion.max_frame;
    std::vector<std::string> names;
    for (const BoneTrack &track : scene_.models[model].motion.bone_tracks) {
        for (const BoneKeyframe &key : track.keyframes) {
            if (key.frame == last) {
                names.push_back(track.bone_name);
                break;
            }
        }
    }
    int removed = 0;
    int refused = 0;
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
            if (deleted_bones != nullptr)
                deleted_bones->push_back(name);
        } else {
            refused++;
            if (problem != nullptr && problem->empty())
                *problem = outcome.problem;
        }
    }
    //   This one edit names as many bones as the frame held: no single note speaks for it.
    the_edit_being_refreshed_ = PhysicsEditTouch{};
    const MotionRange range = refresh_after_edit(model);
    const std::string shrink_log = shrink_line(last, removed, refused, range);
    log_.push_back(shrink_log);
    meta_.log.push_back(shrink_log);
    return range;
}

std::string TimelineSession::shrink_line(FrameIndex last, int removed, int refused, const MotionRange &range) {
    return "[WARN] timeline: $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 is injected: the keys on the end frame (frame " +
           std::to_string(last) + ") were deleted" + std::to_string(removed) +
           " bone keys deleted"
           " (through the ONLY write-back seam, apply_edit_request in session/edit_seam.h)" +
           (refused != 0
                ? "; another " + std::to_string(refused) + " entries were refused by the operator (named above)"
                : "") +
           " => the live range timeline_end " + std::to_string(range.timeline_end_before) + " -> " +
           std::to_string(range.timeline_end_after) + "; the LOAD RECORD end_frame=" + std::to_string(meta_.end_frame) +
           " was not touched by a single character (it is the diagnostic one)."
           " This is a TEST INJECTION (counter-proof (ii): make the play still stop by the load record => the case must go red),"
           " not a normal path.";
}

}
}
