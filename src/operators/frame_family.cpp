#include "operators/frame_family.h"

#include "core/project_value.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"
#include "operators/world.h"
#include "operators/write_gates.h"
#include "session/view.h"
#include "session/view_write.h"

#include <limits>

namespace mmdm {
namespace operators {

namespace {

//   The cursor's one landing: a frame the session already stands on hands the view back as it came in, and any other
//   frame moves the cursor and drops the candidate pose, which belongs to the frame it was made on.
session::View view_standing_on(const session::View &view, FrameIndex frame, bool moved) {
    if (!moved)
        return view;
    return session::write_candidate(session::write_cursor(view, frame), GestureOverride{});
}

//   How many frames the world walked to stand on this frame: the span from the first frame it walked, and none when it
//   walked from nowhere.
long long frames_walked(const WorldRead &read, FrameIndex frame) {
    if (read.walked_from < 0 || read.walked_from > frame)
        return 0;
    return static_cast<long long>(frame - read.walked_from + 1);
}

//   One move of the cursor: the frame it landed on, the segment of the timeline it landed inside, whether the view
//   moved at all, and the provenance of the world read that brought this frame in - whether it was a hit, how many
//   substeps it took, how many times the world has been built over the stepper's life, the frame it came from and how
//   many frames it walked.
void write_move_data(OperatorData &data, FrameIndex frame, FrameIndex start, FrameIndex max_key, bool moved,
                     const WorldRead &read, const WorldAccount &account) {
    data.key("frame").integer(static_cast<long long>(frame));
    data.key("start_frame").integer(static_cast<long long>(start));
    data.key("max_key_frame").integer(static_cast<long long>(max_key));
    if (moved)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
    data.key("hit").truth(read.hit);
    data.key("substeps").integer(account.substeps);
    data.key("world_builds").integer(account.world_builds);
    data.key("came_from_frame").integer(static_cast<long long>(read.walked_from));
    data.key("walked_frames").integer(frames_walked(read, frame));
}

//   A relative move beside the absolute one: the frame it started from, the frame it asked for, and whether the
//   start frame clamped that request.
void write_step_data(OperatorData &data, FrameIndex from, long long asked, bool clamped, FrameIndex frame,
                     FrameIndex start, FrameIndex max_key, bool moved, const WorldRead &read,
                     const WorldAccount &account) {
    data.key("from_frame").integer(static_cast<long long>(from));
    data.key("asked_frame").integer(asked);
    if (clamped)
        data.key("clamped").truth(true);
    write_move_data(data, frame, start, max_key, moved, read, account);
}

//   The start frame's own answer: the frame the timeline now begins at, the frame the cursor stands on afterwards (a
//   cursor that stood before the new start frame is brought along), and whether this call moved anything.
void write_start_frame_data(OperatorData &data, FrameIndex start, FrameIndex frame, bool moved) {
    data.key("start_frame").integer(static_cast<long long>(start));
    data.key("frame").integer(static_cast<long long>(frame));
    if (moved)
        data.key("written").truth(true);
    else
        data.key("no_op").truth(true);
}

//   The one writable end of the timeline. The document's own cell is written, and the cursor is brought along in the
//   same write when it stood before the new start frame: the view is moved so that the session never stands on a frame
//   its timeline no longer begins at. The undo step this makes carries the document and not the cursor.
AnswerWith<EditData, session::View> start_frame_written(const Params &params, OperatorData data, const EditData &edit,
                                                        const session::View &view, const session::EditStack &) {
    const std::string op = "set_start_frame";
    const long long asked = param_integer(params, "frame");
    const long long most = static_cast<long long>(std::numeric_limits<FrameIndex>::max());
    if (asked < 0 || asked > most) {
        AnswerWith<EditData, session::View> answer;
        answer.edit() = edit;
        answer.view() = view;
        answer.refuse(io::TextBuilder()
                          .literal(op)
                          .literal(": refusing: the start frame ")
                          .integer(asked)
                          .literal(" is not a frame this timeline can hold (the range is 0 to ")
                          .integer(most)
                          .literal("); nothing was written, and both the start frame and the cursor are kept as they"
                                   " were"));
        return answer;
    }
    const FrameIndex start = static_cast<FrameIndex>(asked);
    const TimelineValue &timeline = edit.project().timeline();
    const FrameIndex standing = static_cast<FrameIndex>(display_frame(edit, view));
    AnswerWith<EditData, session::View> answer;
    answer.edit() = edit;
    answer.view() = view;
    if (start == timeline.start_frame()) {
        write_start_frame_data(data, start, standing, false);
        return answer;
    }
    WrittenEdit written =
        a_project_written(edit, project_with_timeline(edit.project(), TimelineValue(start, timeline.fps())));
    answer.edit() = std::move(written.value);
    if (standing < start) {
        answer.view() = session::write_cursor(view, start);
        world_stands_on_frame(answer.edit(), answer.view(), start);
    }
    write_start_frame_data(data, start, standing < start ? start : standing, true);
    return answer;
}

//   One move of the frame cursor, and the world brought to the frame it lands on. The world is a cache: it changes what
//   the next read costs and nothing this answer carries.
AnswerWith<session::View> cursor_stands_on_frame(const Params &params, OperatorData data, const EditData &edit,
                                                 const session::View &view, const session::EditStack &) {
    const long long asked = param_integer(params, "frame");
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    const FrameIndex start = edit.start_frame();
    const FrameIndex max_key = max_key_frame(edit);
    if (frame < start) {
        AnswerWith<session::View> answer;
        answer.view() = view;
        answer.refuse(io::TextBuilder()
                          .literal("set_frame: refusing: frame ")
                          .integer(frame)
                          .literal(" is earlier than the start frame ")
                          .integer(start)
                          .literal(" (the timeline begins there, and a scrub before it must not be silently clamped);"
                                   " nothing was done"));
        return answer;
    }
    const bool moved = display_frame(edit, view) != asked;
    AnswerWith<session::View> answer;
    answer.view() = view_standing_on(view, frame, moved);
    const WorldRead read = world_stands_on_frame(edit, answer.view(), frame);
    write_move_data(data, frame, start, max_key, moved, read, world_account());
    return answer;
}

//   The same move by a relative number of frames: the target is clamped into the timeline's own segment and the answer
//   says so, because a step past the end is a step that stopped at the end and never a silent wrap.
AnswerWith<session::View> cursor_steps_from_where_it_stands(const Params &params, OperatorData data,
                                                            const EditData &edit, const session::View &view,
                                                            const session::EditStack &) {
    const long long frames = param_integer(params, "frames");
    if (frames == 0) {
        AnswerWith<session::View> answer;
        answer.view() = view;
        answer.refuse(
            io::TextBuilder().literal("step_frame: refusing: --frames 0 walks nowhere (a press that changes nothing is"
                                      " refused rather than counted as a step); nothing was done"));
        return answer;
    }
    const FrameIndex start = edit.start_frame();
    const FrameIndex max_key = max_key_frame(edit);
    const FrameIndex before = frame_this_session_stands_on(edit, view);
    const long long asked = static_cast<long long>(before) + static_cast<long long>(frames);
    const long long target = asked < static_cast<long long>(start) ? static_cast<long long>(start) : asked;
    const bool clamped = target != asked;
    const FrameIndex frame = static_cast<FrameIndex>(target);
    const bool moved = display_frame(edit, view) != static_cast<int>(frame);
    AnswerWith<session::View> answer;
    answer.view() = view_standing_on(view, frame, moved);
    const WorldRead read = world_stands_on_frame(edit, answer.view(), frame);
    write_step_data(data, before, asked, clamped, frame, start, max_key, moved, read, world_account());
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it. Both calls write the view and nothing else, and neither touches the layer's state.
static_assert(writes_of_implementation<decltype(&cursor_stands_on_frame)> == Writes{false, true, false});
static_assert(writes_of_implementation<decltype(&cursor_steps_from_where_it_stands)> == Writes{false, true, false});
static_assert(!touches_state_of_implementation<decltype(&cursor_stands_on_frame)>);
static_assert(!touches_state_of_implementation<decltype(&cursor_steps_from_where_it_stands)>);
//   The start frame is the one writer of this family whose face carries the document as well: raising it brings the
//   cursor along in the same write.
static_assert(writes_of_implementation<decltype(&start_frame_written)> == Writes{true, true, false});
static_assert(!touches_state_of_implementation<decltype(&start_frame_written)>);

template <class Implementation>
Operator a_frame_write(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

}

void register_frame_family() {
    Operator set_frame = a_frame_write("set_frame", OperatorVisibility::Visible, cursor_stands_on_frame);
    set_frame.summary =
        "scrub the session to a frame: set_frame(frame). It writes the view (where the cursor stands, and the candidate"
        " pose a cursor move drops) and brings the world to that frame; the start frame is the only bound, so a frame"
        " past the last key is a legal frame, and a frame before the start frame is refused by name rather than silently"
        " clamped. Its data answers the frame, the start frame, the last frame the keys reach, whether the view moved"
        " (written, or no_op when it already stood there) and what the world read cost: hit, substeps, world_builds,"
        " came_from_frame and walked_frames";
    set_frame.params = {
        OperatorParam{"frame", true, "the frame to scrub to, as a whole number", "", ParamType::Integer, false}};
    set_frame.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_move_data(data, 0, 0, 0, true, WorldRead{}, WorldAccount{});
        write_move_data(data, 0, 0, 0, false, WorldRead{}, WorldAccount{});
    };
    add_operator(set_frame);

    Operator step_frame = a_frame_write("step_frame", OperatorVisibility::Visible, cursor_steps_from_where_it_stands);
    step_frame.summary =
        "move the cursor by a relative number of frames: step_frame(frames). The start frame is the only end a step is"
        " clamped to: a step back before it lands on it and the answer says so (clamped, with the frame it asked for),"
        " a step past the last key is not clamped at all, and zero is refused by name. It brings the world to the frame"
        " it lands on, writes the view and nothing else, and answers the same frame and world cells set_frame answers,"
        " written when the cursor moved and no_op when it already stood on the frame the step lands on, which is what a"
        " step clamped at the start frame does";
    step_frame.params = {OperatorParam{"frames", true,
                                       "how many frames to move the cursor by, as a whole number (negative moves back);"
                                       " a step back past the start frame is clamped to it and says so, and zero is"
                                       " refused by name",
                                       "", ParamType::Integer, false}};
    step_frame.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_step_data(data, 0, 0, true, 0, 0, 0, true, WorldRead{}, WorldAccount{});
        write_step_data(data, 0, 0, false, 0, 0, 0, false, WorldRead{}, WorldAccount{});
    };
    add_operator(step_frame);

    Operator set_start_frame = a_frame_write("set_start_frame", OperatorVisibility::Visible, start_frame_written);
    set_start_frame.summary =
        "move the one writable end of the timeline: set_start_frame(frame). It writes the document's own start frame (the"
        " project file carries it), and a cursor that stood before the new start frame is brought to"
        " it in the same write, so the session never stands on a frame its timeline no longer begins at. The range is 0"
        " to the largest frame number: anything else is refused by name and neither the start frame nor the cursor"
        " moves. Keys before the new start frame stay in the motion (they are hidden, not deleted). Its data answers the"
        " start frame, the frame the cursor stands on afterwards and whether this call moved anything (written, or no_op"
        " when the timeline already began there)";
    set_start_frame.params = {
        OperatorParam{"frame", true,
                      "the frame this session begins at, as a whole number from 0 to the largest frame number (a frame"
                      " outside that range is refused rather than clamped)",
                      "", ParamType::Integer, false}};
    set_start_frame.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_start_frame_data(data, 0, 0, true);
        write_start_frame_data(data, 0, 0, false);
    };
    add_operator(set_start_frame);
}

}
}
