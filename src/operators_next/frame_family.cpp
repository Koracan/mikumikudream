#include "operators_next/frame_family.h"

#include "core/log_line.h"
#include "operators_next/answer.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/values.h"
#include "operators_next/world.h"
#include "session_next/view.h"
#include "session_next/view_write.h"

#include <string>

namespace mmdm {
namespace operators {

namespace {

//   What one move did to the world, in one sentence: whether the world took no substep, whether it was built again or
//   put back on a snapshot, and the two numbers its own account answers with. The seven cells themselves are the
//   world_diagnostics reading's; this line is what a reader of one move gets.
std::string the_world_line(const WorldRead &read, FrameIndex frame) {
    const WorldAccount account = the_world_account();
    std::string line = "the world ";
    if (read.hit) {
        line += "stood on that frame already and took no substep (this read was a hit)";
    } else if (read.rebuilt) {
        line += "was built again at frame " + std::to_string(read.walked_from);
    } else if (read.restored >= 0) {
        line += "was put back on the snapshot at frame " + std::to_string(read.restored);
    } else {
        line += "carried on from frame " + std::to_string(read.walked_from);
    }
    if (read.walked_from >= 0 && read.walked_from <= frame)
        line += " and walked " + std::to_string(frame - read.walked_from + 1) + " frame(s)";
    line += " (world_builds=" + std::to_string(account.world_builds) + ", steps=" + std::to_string(account.steps) + ")";
    return line;
}

//   The cursor's one landing: a frame the session already stands on hands the view back as it came in, and any other
//   frame moves the cursor and drops the candidate pose, which belongs to the frame it was made on.
session::View the_view_standing_on(const session::View &view, FrameIndex frame, bool moved) {
    if (!moved)
        return view;
    return session::write_the_candidate(session::write_the_cursor(view, frame), GestureOverride{});
}

//   One move of the frame cursor, and the world brought to the frame it lands on. The world is a cache: it changes what
//   the next read costs and nothing this answer carries.
AnswerWith<session::View> the_cursor_stands_on_the_frame(const Params &params, const EditData &edit,
                                                         const session::View &view, const session::EditStack &) {
    AnswerWith<session::View> answer;
    answer.reading.shape = AnswerShape::Text;
    int asked = 0;
    (void)param_integer(params, "set_frame", "frame", &asked);
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    const FrameIndex start = edit.start_frame();
    const FrameIndex end = the_timeline_end(edit);
    if (frame < start || frame > end) {
        answer.view() = view;
        answer.refuse("set_frame: refusing: frame " + std::to_string(frame) + " is not in [start, end] = [" +
                      std::to_string(start) + ", " + std::to_string(end) +
                      "] (the timeline has only that segment, and an out-of-range scrub must not be silently clamped);"
                      " nothing was done");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const bool moved = the_display_frame(edit, view) != asked;
    answer.view() = the_view_standing_on(view, frame, moved);
    const WorldRead read = the_world_stands_on_the_frame(edit, answer.view(), frame);
    const std::string message =
        "set_frame: the session stands on frame " + std::to_string(frame) + " of [" + std::to_string(start) + ", " +
        std::to_string(end) + "]; " + the_world_line(read, frame) +
        "; this call wrote the view and nothing else: the cursor" +
        (moved ? std::string(", and the candidate pose a cursor move drops") : std::string(" (it was already there)")) +
        "; the edit data and the undo history are the ones this session already had";
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

//   The same move by a relative number of frames: the target is clamped into the timeline's own segment and the answer
//   says so, because a step past the end is a step that stopped at the end and never a silent wrap.
AnswerWith<session::View> the_cursor_steps_from_where_it_stands(const Params &params, const EditData &edit,
                                                                const session::View &view, const session::EditStack &) {
    AnswerWith<session::View> answer;
    answer.reading.shape = AnswerShape::Text;
    int frames = 0;
    (void)param_integer(params, "step_frame", "frames", &frames);
    if (frames == 0) {
        answer.view() = view;
        answer.refuse("step_frame: refusing: --frames 0 walks nowhere (a press that changes nothing is refused rather"
                      " than counted as a step); nothing was done");
        answer.reading.text = answer.refusal;
        return answer;
    }
    const FrameIndex start = edit.start_frame();
    const FrameIndex end = the_timeline_end(edit);
    const FrameIndex before = the_frame_this_session_stands_on(edit, view);
    const long long asked = static_cast<long long>(before) + static_cast<long long>(frames);
    long long target = asked;
    if (target < start)
        target = start;
    if (target > end)
        target = end;
    const bool clamped = target != asked;
    const FrameIndex frame = static_cast<FrameIndex>(target);
    const bool moved = the_display_frame(edit, view) != static_cast<int>(frame);
    answer.view() = the_view_standing_on(view, frame, moved);
    const WorldRead read = the_world_stands_on_the_frame(edit, answer.view(), frame);
    std::string message =
        "step_frame: the step went from frame " + std::to_string(before) + " to frame " + std::to_string(frame);
    if (clamped)
        message += ", asked for frame " + std::to_string(asked) + " and clamped to the " +
                   (frame == start ? std::string("first") : std::string("last")) + " frame";
    message += "; " + the_world_line(read, frame) +
               "; this call wrote the view and nothing else: the cursor and the candidate pose a cursor move drops; the"
               " edit data and the undo history are the ones this session already had";
    answer.reading.text = message;
    answer.log.assign(1, log_line(LogLevel::Ok, message));
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Both calls write the view and nothing else, and neither touches the layer's state.
static_assert(writes_of_the_implementation<decltype(&the_cursor_stands_on_the_frame)> == Writes{false, true, false});
static_assert(writes_of_the_implementation<decltype(&the_cursor_steps_from_where_it_stands)> ==
              Writes{false, true, false});
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cursor_stands_on_the_frame)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cursor_steps_from_where_it_stands)>);

template <class Implementation>
Operator a_frame_write(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_frame_family() {
    Operator set_frame = a_frame_write("set_frame", OperatorVisibility::Visible, the_cursor_stands_on_the_frame);
    set_frame.summary =
        "scrub the session to a frame: set_frame(frame). It writes the view (where the cursor stands, and the candidate"
        " pose a cursor move drops) and brings the world to that frame; a frame outside the timeline's own segment is"
        " refused by name rather than silently clamped";
    set_frame.params = {
        OperatorParam{"frame", true, "the frame to scrub to, as a whole number", "", ParamType::Integer, false}};
    add_operator(set_frame);

    Operator step_frame =
        a_frame_write("step_frame", OperatorVisibility::Visible, the_cursor_steps_from_where_it_stands);
    step_frame.summary =
        "move the cursor by a relative number of frames: step_frame(frames). A step past either end is clamped to the"
        " first / last frame and the answer says so, and zero is refused by name. It brings the world to the frame it"
        " lands on, and writes the view and nothing else";
    step_frame.params = {OperatorParam{"frames", true,
                                       "how many frames to move the cursor by, as a whole number (negative moves back);"
                                       " a step past either end is clamped to the first / last frame and says so, and"
                                       " zero is refused by name",
                                       "", ParamType::Integer, false}};
    add_operator(step_frame);
}

}
}
