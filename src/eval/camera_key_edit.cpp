#include "eval/camera_key_edit.h"
#include "core/edit_data_write.h"

#include "eval/camera_edit.h"

#include <algorithm>
#include <string>
#include <vector>

namespace mmdm {
namespace {

std::string frames_text(const PersistentVector<CameraKeyframe> &track, std::size_t cap = 16) {
    if (track.empty())
        return "the track holds no key at all";
    std::vector<FrameIndex> frames;
    track.for_each([&frames](const CameraKeyframe &key) { frames.push_back(key.frame); });
    std::string text;
    for (std::size_t i = 0; i < frames.size() && i < cap; i++) {
        if (i != 0)
            text += ", ";
        text += std::to_string(frames[i]);
    }
    if (frames.size() > cap)
        text += ", ... (" + std::to_string(frames.size() - cap) + " more)";
    return text;
}

std::string neighbours_text(const PersistentVector<CameraKeyframe> &track, FrameIndex frame) {
    //   这一条轨是一串记录：左右两层邻居就是扫一遍拿到的那两个帧号。
    FrameIndex previous = -1;
    FrameIndex next = -1;
    track.for_each([&previous, &next, frame](const CameraKeyframe &key) {
        if (key.frame <= frame && (previous < 0 || key.frame > previous))
            previous = key.frame;
        if (key.frame > frame && (next < 0 || key.frame < next))
            next = key.frame;
    });
    return std::string("the nearest frames are ") +
           (previous >= 0 ? std::to_string(previous) : std::string("(none below)")) + " and " +
           (next >= 0 ? std::to_string(next) : std::string("(none above)"));
}

OperatorResult fail(const std::string &message) {
    OperatorResult result;
    result.ok = false;
    result.log.push_back(log_line(LogLevel::Fail, message));
    return result;
}

OperatorResult run_camera_delete_invoke(const Params &params, InteractionContext &ctx) {
    const std::string op = kCameraKeyDeleteOperatorName;
    OperatorResult result;
    int frame = 0;
    if (const std::string bad = param_integer(params, op, "frame", &frame); !bad.empty())
        return fail(bad);
    const EditOutcome outcome = apply_camera_key_delete(ctx, static_cast<FrameIndex>(frame));
    if (!outcome.ok)
        return fail(outcome.message);
    result.changed_edit_data = outcome.changed;
    const CameraKeyframe &removed = outcome.delta.camera.before;
    result.log.push_back(log_line(LogLevel::Info, op + ": frame=" + std::to_string(frame) +
                                                      " index=" + std::to_string(outcome.delta.camera.index) + " " +
                                                      camera_key_text(removed) + " kind=removed"));
    if (!outcome.note.empty())
        result.log.push_back(log_line(LogLevel::Info, outcome.note));
    result.log.push_back(log_line(LogLevel::Ok, op + " (interactive entry)"));
    ctx.writable_session.note_what_this_call_did(op, result);
    return result;
}

}

EditOutcome apply_camera_key_delete(InteractionContext &ctx, FrameIndex frame) {
    EditOutcome out;
    const std::string op = kCameraKeyDeleteOperatorName;
    const auto refuse = [&](const std::string &text) {
        out.ok = false;
        out.refused = true;
        out.changed = false;
        out.message = text;
        return out;
    };
    if (ctx.edit == nullptr) {
        return refuse(op + ": the interactive context carries no edit data (ctx.edit == nullptr), so there is nothing"
                           " to delete -- refusing instead of exiting 0 on a deletion that never happened");
    }
    if (frame < 0) {
        return refuse(op + ": frame " + std::to_string(frame) +
                      " is negative: the camera track has no position below zero -- nothing was written");
    }
    const PersistentVector<CameraKeyframe> &track = ctx.edit->camera_keys();
    std::size_t at = 0;
    {
        const std::vector<CameraKeyframe> rows = track.to_a_sequence();
        for (const CameraKeyframe &key : rows) {
            if (key.frame == frame)
                at++;
        }
    }
    if (at == 0) {
        return refuse(op + ": this session's camera track has no key at frame " + std::to_string(frame) + " (" +
                      std::to_string(track.size()) + " key(s) at frames " + frames_text(track) + "; " +
                      neighbours_text(track, frame) +
                      "), so there is nothing to delete -- refusing instead of exiting 0 on a deletion that never"
                      " happened");
    }
    if (at > 1) {
        std::string indices;
        for (std::size_t i = 0; i < at; i++) {
            if (i != 0)
                indices += ", ";
            indices += std::to_string(i);
        }
        return refuse(op + ": the camera track holds " + std::to_string(at) + " records at frame " +
                      std::to_string(frame) + " (indices " + indices +
                      "). The key at this frame is AMBIGUOUS: the sampler silently picks one of them, so this"
                      " operator refuses instead of picking for you -- nothing was written");
    }
    CameraKeyWrite write;
    write.frame = frame;
    write.has_key = false;
    std::string problem;
    std::size_t removed = 0;
    EditData next = write_a_camera_key(*ctx.edit, write, &out.delta, &removed, &problem);
    if (!problem.empty())
        return refuse(op + ": " + problem);
    ctx.writable_session.take_the_edit(std::move(next), out.delta);
    out.ok = true;
    out.changed = true;
    out.note = op + ": the session camera track lost its key at frame " + std::to_string(frame) + " (it stood at" +
               " index " + std::to_string(out.delta.camera.index) + " and carried " +
               camera_key_text(out.delta.camera.before) + "); the track now holds " +
               std::to_string(ctx.edit->camera_keys().size()) + " key(s)";
    ctx.writable_session.note_the_camera_track_edit(frame);
    return out;
}

Operator make_motion_delete_camera_key_operator() {
    Operator op{kCameraKeyDeleteOperatorName, {AnswerShape::None, OperatorVisibility::Visible}};
    op.summary = "delete one camera key of this scene's track at (--frame), leaving every other camera key untouched";
    op.params = {
        {"frame", true,
         "the frame whose camera key is deleted: the track has to hold exactly one record there (a frame with"
         " two records is ambiguous and refused). Deleting the track's last key shrinks the scene's end, and the"
         " session recomputes it after the write; one call is one undo entry",
         "", ParamType::Integer},
    };
    op.set_does([](const Params &params, InteractionContext &ctx) { return run_camera_delete_invoke(params, ctx); });
    return op;
}

}
