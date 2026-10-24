#include "session/app_session.h"

#include "session/edit_seam.h"
#include "session/row_model.h"
#include "session/timeline.h"

#include <algorithm>
#include <string>

namespace mmdm {
namespace gui {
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
                            "select_key: refusing: '" + row +
                                "' is not a row identity (a row is addressed as model:0, bone:<index>, ik:<index>,"
                                " group:<display frame index>, group:ungrouped, group:morph.<category> or"
                                " morph:<index>); nothing was done");
    }
    const std::string asked = identity.text();
    if (session_ == nullptr)
        return note_refusal("select_key", action, no_session_text("select_key"));
    const RowModel model = build_row_model(session_->scene());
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
    if (!session_->move_cursor(static_cast<FrameIndex>(frame))) {
        return note_refusal("select_key", action,
                            "select_key: refusing: the cursor could not move to frame " + std::to_string(frame) + ":" +
                                session_->last_error() + "; nothing was done");
    }
    selected_key_.present = true;
    selected_key_.row = asked;
    selected_key_.frame = frame;
    AppOutcome outcome = begin("select_key", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "select_key: the key the row '" + asked + "' holds at frame " + std::to_string(frame) +
                      " is the selected key and the cursor stands on that frame (the selection is the session's own:"
                      " no undo entry, not a byte of the project file); undo stack depth " +
                      std::to_string(session_->undo_depth()) + " / cursor " + std::to_string(session_->undo_cursor());
    return finish(std::move(outcome));
}

AppOutcome AppSession::delete_key(const std::string &action) {
    if (session_ == nullptr)
        return note_refusal("delete_key", action, no_session_text("delete_key"));
    if (!selected_key_.present) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: NO KEY IS SELECTED - a key is selected by clicking its diamond in"
                            " the time view, and only that key would be deleted (never a whole bone); nothing was"
                            " done");
    }
    RowIdentity identity;
    if (!parse_row_identity(selected_key_.row, &identity)) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: the selected key names the row '" + selected_key_.row +
                                "', which is not a row identity any more; nothing was done");
    }
    const std::string asked = identity.text();
    const RowModel model = build_row_model(session_->scene());
    const Row *found = find_row(model, identity);
    if (found == nullptr || !row_holds_a_key(*found, selected_key_.frame)) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: the selected key (row '" + asked + "', frame " +
                                std::to_string(selected_key_.frame) +
                                ") is not in this session any more (the motion changed under it); nothing was done");
    }
    if (identity.kind != RowKind::Bone) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: the selected key is on the row '" + asked +
                                "', and this layer has one key writer only: motion_delete_key deletes a BONE key."
                                " Morph, camera and ik keys have no writer here, so nothing was done rather than"
                                " deleting something else");
    }
    EditRequest request;
    request.kind = EditKind::Delete;
    request.frame = selected_key_.frame;
    request.bone = identity.index;
    request.bone_name = found->name;
    const EditOutcome edit = [&] {
        //   一条删键就是一条撤销项：事务包住那一次写回，撤销一次回到原样。
        EditGesture gesture(session_->undo_stack(), "delkey");
        return apply_edit_request(*session_, request, nullptr, &session_->carrier());
    }();
    if (!edit.ok) {
        return note_refusal("delete_key", action,
                            "delete_key: refusing: the write-back seam did not delete the key (row '" + asked +
                                "', frame " + std::to_string(request.frame) + "): " + edit.problem +
                                "; nothing was written");
    }
    const MotionRange range = session_->refresh_after_edit();
    const std::string note = reevaluate_at_the_live_frame();
    selected_key_ = AppSelectedKey{};
    AppOutcome outcome = begin("delete_key", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_attempted = true;
    outcome.edit_ok = edit.ok;
    outcome.edit_wrote = edit.wrote_edit;
    outcome.edit_bone = found->name;
    outcome.edit_bone_index = identity.index;
    outcome.edit_frame = request.frame;
    outcome.edit_operator = edit.operator_name;
    outcome.edit_status = edit.status;
    outcome.message = "delete_key: the selected key (row '" + asked + "', frame " + std::to_string(request.frame) +
                      ") was deleted through the operator '" + edit.operator_name +
                      "' of the write-back seam: one key, one undo entry (undo stack depth " +
                      std::to_string(session_->undo_depth()) + " / cursor " + std::to_string(session_->undo_cursor()) +
                      ", live range " + std::to_string(range.timeline_end_before) + " -> " +
                      std::to_string(range.timeline_end_after) + ")" + note;
    return finish(std::move(outcome));
}

}
}
