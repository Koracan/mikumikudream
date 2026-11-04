#include "session/app_session.h"

#include "eval/motion_edit.h"
#include "session/edit_seam.h"
#include "session/row_model.h"
#include "session/timeline.h"

#include <algorithm>
#include <cstdio>
#include <string>

namespace mmdm {
namespace session {
namespace {

bool row_holds_a_key(const Row &row, int frame) {
    return std::find(row.key_frames.begin(), row.key_frames.end(), static_cast<FrameIndex>(frame)) !=
           row.key_frames.end();
}

std::string no_session_text(const char *command) {
    return std::string(command) +
           ": refusing: there is no session yet (first File -> New Project / Import PMX . VMD / Open Project), so"
           " there is no row model and no key to act on; nothing was done";
}

}

AppOutcome AppSession::select_key(const std::string &row, int frame, const std::string &action) {
    RowIdentity identity;
    if (!parse_row_identity(row, &identity)) {
        return note_refusal("select_key", action,
                            "select_key: refusing: '" + row + "' is not a row identity (" + row_identity_syntax_text() +
                                "); nothing was done");
    }
    const std::string asked = identity.text();
    if (timeline_session() == nullptr)
        return note_refusal("select_key", action, no_session_text("select_key"));
    const RowModel &model = the_row_model();
    const Row *found = find_row(model, identity);
    if (found == nullptr) {
        return note_refusal("select_key", action,
                            "select_key: refusing: there is no row '" + asked +
                                "' in this session's row model; nothing was done");
    }
    if (identity.kind == RowKind::Model || identity.kind == RowKind::Group) {
        return note_refusal("select_key", action,
                            "select_key: refusing: the row '" + asked +
                                "' is an aggregate row (the model row and the display-frame groups stand for every"
                                " key below them), so a diamond on it means 'this frame has keys', not 'this key':"
                                " the cursor moves there and no key is selected; nothing was done");
    }
    if (!row_holds_a_key(*found, frame)) {
        return note_refusal("select_key", action,
                            "select_key: refusing: the row '" + asked + "' has no key at frame " +
                                std::to_string(frame) + " (its keys are on " +
                                std::to_string(found->key_frames.size()) + " frame(s)); nothing was done");
    }
    timeline_session()->go_to(static_cast<FrameIndex>(frame));
    if (!timeline_session()->last_error().empty()) {
        return note_refusal("select_key", action,
                            "select_key: refusing: the cursor could not move to frame " + std::to_string(frame) + ":" +
                                timeline_session()->last_error() + "; nothing was done");
    }
    AppSelectedKey key = the_project_->selected_key();
    key.present = true;
    key.row = asked;
    key.frame = frame;
    the_project_->select_the_key(key);
    AppOutcome outcome = begin("select_key", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "select_key: the key the row '" + asked + "' holds at frame " + std::to_string(frame) +
                      " is the selected key and the cursor stands on that frame (the selection is the session's own:"
                      " no undo entry, not a byte of the project file); undo stack depth " +
                      std::to_string(timeline_session()->undo_depth()) + " / cursor " +
                      std::to_string(timeline_session()->undo_cursor());
    return finish(std::move(outcome));
}

AppOutcome AppSession::set_controller_value(const std::string &name, int frame, bool has_position, const Vec3 &position,
                                            bool has_rotation, const Vec4 &rotation, const ModelAddress &model,
                                            const std::string &action) {
    AppOutcome outcome = begin("set_controller_value", action);
    if (timeline_session() == nullptr || timeline_session()->scene().models.empty()) {
        outcome.status = "refused";
        outcome.message = "set_controller_value: this scene holds no model - a controller value is written into one"
                          " model's motion, and there is none here; nothing was written";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const Scene &scene = timeline_session()->scene();
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "set_controller_value", &outcome, &target))
        return finish(std::move(outcome));
    //   名字先在这里问一次（只读）：不是骨、动作里也没有这条控制器时，写入点都不碰，什么都不改。
    const ModelInstance &instance = scene.models[target];
    if (locate_controller(instance.skeleton(), instance.motion, name).kind == ControllerKind::Missing) {
        outcome.status = "refused";
        outcome.message =
            "set_controller_value: refusing to write '" + name +
            "': it is not a bone of this model and the motion holds no controller track under that name - a write"
            " never creates a controller (an empty shell nobody named is exactly what this refuses), so nothing was"
            " written and the write point was not even touched";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    InteractionContext ctx(*this);
    ctx.scene = &timeline_session()->scene_for_write_back();
    ctx.active_model = target;
    ctx.frame = static_cast<FrameIndex>(frame);
    ctx.journal = &timeline_session()->undo_stack();
    //   一条写入就是一条撤销项：骨型走骨键那一笔，非骨走控制器轨道那一笔 —— 那一条事务是口在这一次调用两头
    //   开的。
    const ControllerEditOutcome written = mmdm::set_controller_value(ctx, name, static_cast<FrameIndex>(frame),
                                                                     has_position, position, has_rotation, rotation);
    if (!written.ok) {
        outcome.status = "refused";
        outcome.message = written.message;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    const MotionRange range = timeline_session()->refresh_after_edit(target, written.changed);
    const std::string note = reevaluate_at_the_live_frame();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_attempted = true;
    outcome.edit_ok = true;
    outcome.edit_wrote = written.changed;
    outcome.edit_bone = name;
    outcome.edit_frame = frame;
    outcome.edit_status = written.place.kind == ControllerKind::Bone ? kEditOperatorSetName : "set_controller_value";
    outcome.message = written.note + " (name '" + name + "' is " + controller_kind_name(written.place.kind) + " in " +
                      model_cell(*timeline_session(), target) + ") | undo stack depth " +
                      std::to_string(timeline_session()->undo_depth()) + " / cursor " +
                      std::to_string(timeline_session()->undo_cursor()) + ", live range " +
                      std::to_string(range.timeline_end_before) + " -> " + std::to_string(range.timeline_end_after) +
                      note;
    return finish(std::move(outcome));
}

AppOutcome AppSession::set_key_curve(const std::string &bone, int frame, const std::string &channel,
                                     const InterpolationCurve &curve, const ModelAddress &model,
                                     const std::string &action) {
    AppOutcome outcome = begin("set_key_curve", action);
    char numbers[64];
    std::snprintf(numbers, sizeof(numbers), "%u,%u,%u,%u", static_cast<unsigned>(curve.x1),
                  static_cast<unsigned>(curve.y1), static_cast<unsigned>(curve.x2), static_cast<unsigned>(curve.y2));
    const std::string what =
        "write curve (" + channel + " = " + numbers + ") of bone '" + bone + "' frame " + std::to_string(frame);
    const auto refuse = [&](const std::string &why) {
        outcome.status = "refused";
        outcome.message = why;
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    };
    //   播放中整条拒绝：读的是会话自己的播放那一格（与骨、形态那两条手势读同一格）。
    if (playing()) {
        return refuse(what + ": the PLAYBACK is RUNNING - the frame a curve would land on is whichever frame the"
                             " playback has walked to by then, so it is not the frame you picked (stop the playback"
                             " first); NOTHING was written and the undo stack did not move");
    }
    if (timeline_session() == nullptr || timeline_session()->scene().models.empty()) {
        return refuse(what + ": this scene holds no model - a curve belongs to a key of one model's motion, and"
                             " there is no such key here; nothing was written");
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "set_key_curve", &outcome, &target))
        return finish(std::move(outcome));
    BoneCurveChannel parsed = BoneCurveChannel::TranslationX;
    if (!mmdm::bone_curve_channel_from_name(channel, &parsed)) {
        return refuse(what + ": '" + channel + "' is not one of the four channels (" +
                      std::string(mmdm::kBoneCurveChannelNames) +
                      "), and a key has no fifth curve - nothing was written");
    }
    InteractionContext ctx(*this);
    ctx.scene = &timeline_session()->scene_for_write_back();
    ctx.active_model = target;
    ctx.frame = static_cast<FrameIndex>(frame);
    ctx.journal = &timeline_session()->undo_stack();
    BoneKeyCurveEdit edit;
    edit.model = target;
    edit.bone = bone;
    edit.frame = static_cast<FrameIndex>(frame);
    edit.channel = parsed;
    edit.curve = curve;
    //   一条曲线就是一条撤销项：事务包住那一次写回，撤销一次把这条键作为一整条记录原样放回去（原块也在里面）。
    const mmdm::EditOutcome written = mmdm::apply_bone_key_curve(ctx, edit);
    if (!written.ok)
        return refuse(written.message);
    const MotionRange range = timeline_session()->refresh_after_edit(target, written.changed);
    const std::string note = reevaluate_at_the_live_frame();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_attempted = true;
    outcome.edit_ok = true;
    outcome.edit_wrote = written.changed;
    outcome.edit_bone = bone;
    outcome.edit_frame = frame;
    outcome.edit_status = "set_key_curve";
    outcome.message =
        written.note + " (" + model_cell(*timeline_session(), target) +
        ") | the key no longer carries its own VMD block (edited=1 = 'it carries no raw block any"
        " more'; a key whose read block already was the canonical encoding reads as edited from the start) |"
        " undo stack depth " +
        std::to_string(timeline_session()->undo_depth()) + " / cursor " +
        std::to_string(timeline_session()->undo_cursor()) + ", live range " +
        std::to_string(range.timeline_end_before) + " -> " + std::to_string(range.timeline_end_after) + note;
    return finish(std::move(outcome));
}

AppOutcome AppSession::delete_key(const std::string &action) {
    if (timeline_session() == nullptr)
        return note_refusal("delete_key", action, no_session_text("delete_key"));
    if (!selected_key().present) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: NO KEY IS SELECTED - a key is selected by clicking its diamond in"
                            " the time view, and only that key would be deleted (never a whole bone); nothing was"
                            " done");
    }
    RowIdentity identity;
    if (!parse_row_identity(selected_key().row, &identity)) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: the selected key names the row '" + selected_key().row +
                                "', which is not a row identity any more; nothing was done");
    }
    const std::string asked = identity.text();
    const RowModel &model = the_row_model();
    const Row *found = find_row(model, identity);
    if (found == nullptr || !row_holds_a_key(*found, selected_key().frame)) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: the selected key (row '" + asked + "', frame " +
                                std::to_string(selected_key().frame) +
                                ") is not in this session any more (the motion changed under it); nothing was done");
    }
    const bool a_morph = identity.kind == RowKind::Morph;
    const bool a_camera = identity.kind == RowKind::Camera;
    if (identity.kind != RowKind::Bone && !a_morph && !a_camera) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: the selected key is on the row '" + asked +
                                "', and this layer has three key writers: motion_delete_key deletes a BONE key,"
                                " motion_restore_morph_record removes a MORPH key and motion_delete_camera_key"
                                " deletes a CAMERA key. IK and controller keys have no writer here, so nothing was"
                                " done rather than deleting something else");
    }
    const int frame = selected_key().frame;
    EditOutcome edit;
    if (a_morph) {
        //   形态键的删除走的是"把这一条记录拿掉"那一处实现（撤销一次形态写入走的是同一处的另一支）：
        //   一条键一条撤销项，撤销一次把那条记录原样放回去。
        MorphKeyRestore restore;
        restore.model = current_model().index;
        restore.morph = found->name;
        restore.frame = static_cast<FrameIndex>(frame);
        restore.record_present = false;
        //   删掉一条键之后它那条轨道空了就一起拿掉：动作回到写下这条键之前的那一份，不留一条空轨道。
        restore.drop_track_if_empty = true;
        edit = apply_morph_restore_request(*timeline_session(), restore, &timeline_session()->carrier(), true);
    } else if (a_camera) {
        edit = apply_camera_delete_request(*timeline_session(), frame);
    } else {
        EditRequest request;
        request.model = current_model().index;
        request.kind = EditKind::Delete;
        request.frame = frame;
        request.bone = identity.index;
        request.bone_name = found->name;
        //   一条删键就是一条撤销项：那一条事务是口在这一次调用两头开的，撤销一次回到原样。
        edit = apply_edit_request(*timeline_session(), request, nullptr, &timeline_session()->carrier());
    }
    if (!edit.ok) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: the write-back seam did not delete the key (row '" + asked +
                                "', frame " + std::to_string(frame) + "): " + edit.problem + "; nothing was written");
    }
    //   镜头轨是场景自己的编辑数据：它不动任何一份模型的动作，所以推进的是场景那一格版本，不是某一份模型的。
    const MotionRange range =
        timeline_session()->refresh_after_edit(current_model().index, a_camera ? false : edit.wrote_edit);
    if (a_camera && edit.wrote_edit)
        timeline_session()->note_edit_data_may_have_changed();
    const std::string note = reevaluate_at_the_live_frame();
    the_project_->select_the_key(AppSelectedKey{});
    AppOutcome outcome = begin("delete_key", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_attempted = true;
    outcome.edit_ok = edit.ok;
    outcome.edit_wrote = edit.wrote_edit;
    outcome.edit_bone = (a_morph || a_camera) ? std::string() : found->name;
    outcome.edit_bone_index = (a_morph || a_camera) ? -1 : identity.index;
    outcome.edit_component = a_morph ? found->name : (a_camera ? asked : std::string());
    outcome.edit_frame = frame;
    outcome.edit_operator = edit.operator_name;
    outcome.edit_status = edit.status;
    outcome.message = "delete_key: the selected key (row '" + asked + "', frame " + std::to_string(frame) +
                      ") was deleted through the operator '" + edit.operator_name +
                      "' of the write-back seam: one key, one undo entry (undo stack depth " +
                      std::to_string(timeline_session()->undo_depth()) + " / cursor " +
                      std::to_string(timeline_session()->undo_cursor()) + ", live range " +
                      std::to_string(range.timeline_end_before) + " -> " + std::to_string(range.timeline_end_after) +
                      ")" + note;
    return finish(std::move(outcome));
}

}
}
