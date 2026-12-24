module;
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include "core/project_value.h"
#include <limits>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include <string>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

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

void write_frame_step_data(OperatorData data, FrameIndex frame) { data.integer(static_cast<long long>(frame)); }

void declare_frame_step_data(io::DataSink &sink) { write_frame_step_data(OperatorData(sink), 0); }

//   The one writable end of the timeline. The edit data's own cell is written, and the cursor is brought along in the
//   same write when it stood before the new start frame: the view is moved so that the session never stands on a frame
//   its timeline no longer begins at. The undo step this makes carries the edit data and not the cursor.
VerdictWith<EditData, session::View> start_frame_written(const op::set_start_frame &params, const EditData &edit,
                                                         const session::View &view, const session::EditStack &) {
    const OperatorId op = params.operator_id;
    const long long asked = *params.frame;
    const long long most = static_cast<long long>(std::numeric_limits<FrameIndex>::max());
    if (asked < 0 || asked > most) {
        VerdictWith<EditData, session::View> answer;
        answer.edit() = edit;
        answer.view() = view;
        answer.refuse(TextBuilder()
                          .literal(name_of(op))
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
    VerdictWith<EditData, session::View> answer;
    answer.edit() = edit;
    answer.view() = view;
    if (start == timeline.start_frame()) {
        return answer;
    }
    WrittenEdit written =
        a_project_written(edit, project_with_timeline(edit.project(), TimelineValue(start, timeline.fps())));
    answer.edit() = std::move(written.value);
    if (standing < start) {
        answer.view() = session::write_cursor(view, start);
        world_stands_on_frame(answer.edit(), answer.view(), start);
    }
    return answer;
}

//   One move of the frame cursor, and the world brought to the frame it lands on. The world is a cache: it changes what
//   the next read costs and nothing this answer carries.
VerdictWith<session::View> cursor_stands_on_frame(const op::set_frame &params, const EditData &edit,
                                                  const session::View &view, const session::EditStack &) {
    const long long asked = *params.frame;
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    const FrameIndex start = edit.start_frame();
    if (frame < start) {
        VerdictWith<session::View> answer;
        answer.view() = view;
        answer.refuse(TextBuilder()
                          .literal(name_of(params.operator_id))
                          .literal(": refusing: frame ")
                          .integer(frame)
                          .literal(" is earlier than the start frame ")
                          .integer(start)
                          .literal(" (the timeline begins there, and a scrub before it must not be silently clamped);"
                                   " nothing was done"));
        return answer;
    }
    const bool moved = display_frame(edit, view) != asked;
    VerdictWith<session::View> answer;
    answer.view() = view_standing_on(view, frame, moved);
    world_stands_on_frame(edit, answer.view(), frame);
    return answer;
}

//   The same move by a relative number of frames: the target is clamped into the timeline's own segment, because a step
//   past the end is a step that stopped at the end and never a silent wrap.
VerdictWith<session::View> cursor_steps_from_where_it_stands(const op::step_frame &params, OperatorData data,
                                                             const EditData &edit, const session::View &view,
                                                             const session::EditStack &) {
    const long long frames = *params.frames;
    if (frames == 0) {
        VerdictWith<session::View> answer;
        answer.view() = view;
        answer.refuse(TextBuilder()
                          .literal(name_of(params.operator_id))
                          .literal(": refusing: frames 0 walks nowhere (a press that changes nothing is"
                                   " refused rather than counted as a step); nothing was done"));
        return answer;
    }
    const FrameIndex start = edit.start_frame();
    const FrameIndex before = frame_this_session_stands_on(edit, view);
    const long long asked = static_cast<long long>(before) + static_cast<long long>(frames);
    const long long target = asked < static_cast<long long>(start) ? static_cast<long long>(start) : asked;
    const FrameIndex frame = static_cast<FrameIndex>(target);
    const bool moved = display_frame(edit, view) != static_cast<int>(frame);
    VerdictWith<session::View> answer;
    answer.view() = view_standing_on(view, frame, moved);
    world_stands_on_frame(edit, answer.view(), frame);
    write_frame_step_data(data, frame);
    return answer;
}

}

MMDM_BIND(set_frame, cursor_stands_on_frame, nullptr, declare_nothing,
          "scrub the session to one frame: it moves the cursor, drops any candidate pose a cursor move discards, "
          "and brings the world to that frame")

MMDM_BIND(step_frame, cursor_steps_from_where_it_stands, nullptr, declare_frame_step_data,
          "move the cursor by a relative number of frames, clamped at the start frame. It brings the world to the "
          "frame it lands on, writes the view and nothing else, and answers the frame it lands on")

MMDM_BIND(set_start_frame, start_frame_written, nullptr, declare_nothing,
          "move the one writable end of the timeline. It writes the edit data's own start frame, and a cursor "
          "that stood before the new start frame is brought to it in the same write, so the session never stands "
          "before the timeline's start. Keys before the new start frame stay in the motion, hidden rather than "
          "deleted")

}
}
