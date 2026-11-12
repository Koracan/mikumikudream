#include "session/app_session.h"
#include "session/readings.h"
#include "session/the_answer.h"
#include "session/session_borrow.h"

#include "eval/motion_edit.h"
#include "session/edit_seam.h"
#include "session/row_model.h"
#include "session/timeline.h"
#include "session_next/view_write.h"

#include <algorithm>
#include <cstdio>
#include <string>

namespace mmdm {
namespace session {
AppOutcome AppSession::select_key(const std::string &row, int frame, const std::string &action) {
    RowIdentity identity;
    if (!parse_row_identity(row, &identity)) {
        return note_refusal("select_key", action,
                            "select_key: refusing: '" + row + "' is not a row identity (" + row_identity_syntax_text() +
                                "); nothing was done");
    }
    const std::string asked = identity.text();
    const RowModel &model = the_row_model(*this);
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
    const TimelineFrameSample reached =
        timeline_session().go_to(static_cast<FrameIndex>(frame), timeline_session().the_start_point_of_the_preview());
    if (!reached.problem.empty()) {
        return note_refusal("select_key", action,
                            "select_key: refusing: the cursor could not move to frame " + std::to_string(frame) + ":" +
                                reached.problem + "; nothing was done");
    }
    Selection selection = timeline_session().view().selection();
    selection.key = SelectedKey{true, asked, frame};
    timeline_session().take_the_view(write_the_selection(timeline_session().view(), selection));
    AppOutcome outcome = begin("select_key", action);
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message = "select_key: the key the row '" + asked + "' holds at frame " + std::to_string(frame) +
                      " is the selected key and the cursor stands on that frame (the selection is the session's own:"
                      " no undo entry, not a byte of the project file); undo stack depth " +
                      std::to_string(timeline_session().undo_depth()) + " / cursor " +
                      std::to_string(timeline_session().undo_cursor());
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

AppOutcome AppSession::set_controller_value(const std::string &name, int frame, bool has_position, const Vec3 &position,
                                            bool has_rotation, const Vec4 &rotation, const ModelAddress &model,
                                            const std::string &action) {
    AppOutcome outcome = begin("set_controller_value", action);
    if (timeline_session().models() == 0) {
        outcome.status = "refused";
        outcome.message = "set_controller_value: this scene holds no model - a controller value is written into one"
                          " model's motion, and there is none here; nothing was written";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    const EditData &edit = timeline_session().edit();
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "set_controller_value", &outcome, &target))
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    //   名字先在这里问一次（只读）：不是骨、动作里也没有这条控制器时，写入点都不碰，什么都不改。
    const ModelAsset &instance = *timeline_session().asset_of(target);
    if (locate_controller(instance.skeleton, edit.model_at(target)->motion(), name).kind == ControllerKind::Missing) {
        outcome.status = "refused";
        outcome.message =
            "set_controller_value: refusing to write '" + name +
            "': it is not a bone of this model and the motion holds no controller track under that name - a write"
            " never creates a controller (an empty shell nobody named is exactly what this refuses), so nothing was"
            " written and the write point was not even touched";
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    WritingContext ctx(*this);
    ctx.read.active_model = target;
    const FrameIndex live_before = timeline_session().timeline_end();
    borrow_session_for_operator("set_controller_value", timeline_session(), ctx);
    //   一条写入就是一条撤销项：骨型走骨键那一笔，非骨走控制器轨道那一笔 —— 那一条事务是口在这一次调用两头
    //   开的。
    ControllerEditOutcome written = mmdm::set_controller_value(ctx, name, static_cast<FrameIndex>(frame), has_position,
                                                               position, has_rotation, rotation);
    if (!written.ok) {
        outcome.status = "refused";
        outcome.message = written.message;
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    }
    written.the_edit.land(timeline_session());
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_attempted = true;
    outcome.edit_ok = true;
    outcome.edit_wrote = written.changed;
    outcome.edit_bone = name;
    outcome.edit_frame = frame;
    outcome.edit_status = written.place.kind == ControllerKind::Bone ? bone_key_edit_operator_name(BoneKeyEditKind::Set)
                                                                     : "set_controller_value";
    outcome.message = written.note + " (name '" + name + "' is " + controller_kind_name(written.place.kind) + " in " +
                      model_cell(timeline_session(), target) + ") | undo stack depth " +
                      std::to_string(timeline_session().undo_depth()) + " / cursor " +
                      std::to_string(timeline_session().undo_cursor()) + ", live range " + std::to_string(live_before) +
                      " -> " + std::to_string(timeline_session().timeline_end());
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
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
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    };
    //   播放中整条拒绝：读的是会话自己的播放那一格（与骨、形态那两条手势读同一格）。
    if (playing()) {
        return refuse(what + ": the PLAYBACK is RUNNING - the frame a curve would land on is whichever frame the"
                             " playback has walked to by then, so it is not the frame you picked (stop the playback"
                             " first); NOTHING was written and the undo stack did not move");
    }
    if (timeline_session().models() == 0) {
        return refuse(what + ": this scene holds no model - a curve belongs to a key of one model's motion, and"
                             " there is no such key here; nothing was written");
    }
    std::size_t target = 0;
    if (!the_model_this_call_names(model, "set_key_curve", &outcome, &target))
        return finish(std::move(outcome), the_state(*this), &the_verdict_);
    BoneCurveChannel parsed = BoneCurveChannel::TranslationX;
    if (!mmdm::bone_curve_channel_from_name(channel, &parsed)) {
        return refuse(what + ": '" + channel + "' is not one of the four channels (" +
                      std::string(mmdm::kBoneCurveChannelNames) +
                      "), and a key has no fifth curve - nothing was written");
    }
    WritingContext ctx(*this);
    ctx.read.active_model = target;
    const FrameIndex live_before = timeline_session().timeline_end();
    borrow_session_for_operator("set_key_curve", timeline_session(), ctx);
    BoneKeyCurveEdit edit;
    edit.model = target;
    edit.bone = bone;
    edit.frame = static_cast<FrameIndex>(frame);
    edit.channel = parsed;
    edit.curve = curve;
    //   一条曲线就是一条撤销项：事务包住那一次写回，撤销一次把这条键作为一整条记录原样放回去（原块也在里面）。
    mmdm::EditOutcome written = mmdm::apply_bone_key_curve(ctx, edit);
    if (!written.ok)
        return refuse(written.message);
    written.the_edit.land(timeline_session());
    outcome.ok = true;
    outcome.status = "ok";
    outcome.edit_attempted = true;
    outcome.edit_ok = true;
    outcome.edit_wrote = written.changed;
    outcome.edit_bone = bone;
    outcome.edit_frame = frame;
    outcome.edit_status = "set_key_curve";
    outcome.message =
        written.note + " (" + model_cell(timeline_session(), target) +
        ") | the key no longer carries its own VMD block (edited=1 = 'it carries no raw block any"
        " more'; a key whose read block already was the canonical encoding reads as edited from the start) |"
        " undo stack depth " +
        std::to_string(timeline_session().undo_depth()) + " / cursor " +
        std::to_string(timeline_session().undo_cursor()) + ", live range " + std::to_string(live_before) + " -> " +
        std::to_string(timeline_session().timeline_end());
    return finish(std::move(outcome), the_state(*this), &the_verdict_);
}

}
}
