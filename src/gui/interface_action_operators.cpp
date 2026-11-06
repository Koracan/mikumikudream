#include "gui/interface_action_operators.h"

#include "control/resident_beat.h"
#include "gui/console_panel.h"
#include "gui/interface_layer_operators.h"
#include "gui/session_executor.h"
#include "gui/shell.h"
#include "gui/time_view.h"

#include <QtCore/QString>

#include <string>
#include <utility>
#include <vector>

#include "cli/embedded_python.h"
#include "io/json_writer.h"
#include "operators/interaction_context.h"
#include "operators/registry.h"
#include "session/app_session.h"

namespace mmdm {
namespace gui {
namespace {

std::string the_play_ticks(const Params &values, const std::string &name, int *ticks) {
    if (const std::string bad = param_integer(values, name, "ticks", ticks); !bad.empty())
        return bad;
    if (*ticks <= 0)
        return name + ": refusing: --ticks must be a POSITIVE whole number (got " + std::to_string(*ticks) +
               "): running zero ticks advances nothing and must not look like it played; nothing was done";
    return std::string();
}

std::string the_action_refusal(const std::string &name, const Params &values) {
    if (const std::string missing = the_window_is_missing(name); !missing.empty())
        return missing;
    if (name == kPlayOperatorName) {
        int ticks = 0;
        return the_play_ticks(values, name, &ticks);
    }
    if (name == kConsoleOperatorName && param_text(values, "code").empty())
        return name + ": refusing: --code carries no piece of Python at all, so there is nothing to run;"
                      " nothing was done";
    return std::string();
}

OperatorResult run_the_close_window(MainWindow &window, session::AppSession &session, const std::string &name) {
    const session::AppOutcome &outcome = window.close_the_window_now(session);
    OperatorResult answer = the_answer_of_the_inner_command(outcome, name);
    answer.data_json = std::string("{\"surface\":\"mmdm_gui\",\"has_window\":true,\"landed\":") +
                       json::quote(outcome.command) + ",\"closed\":" + (outcome.window_closes ? "true" : "false") + "}";
    return answer;
}

//  播放走一拍：那一步是会话的（游标与世界往前一格，走到末帧就让播放这一格停下），控件只是跟着落在
//  它落到的那一帧上。播放那条算子与常驻拍那一条走的是这一处。
bool the_playback_walks_a_beat(MainWindow &window, session::AppSession &session, TimeView &time_view) {
    const session::TimelineFrameSample *sample = session.the_playback_walks_a_beat();
    //  时间线最后那一句话随这一次调用交给控件：控件不持有时间线，也不再问它。
    time_view.the_beat_landed(sample, session.playing(), session.timeline_session().last_error());
    return sample != nullptr;
}

OperatorResult run_the_play(MainWindow &window, session::AppSession &session, const Params &values,
                            const std::string &name) {
    OperatorResult out;
    int ticks = 0;
    if (const std::string bad = the_play_ticks(values, name, &ticks); !bad.empty()) {
        out.refuse(bad);
        return out;
    }
    TimeView *time_view = window.time_view();
    if (time_view == nullptr) {
        const session::AppOutcome refusal = session.note_refusal(
            "playback_ticks", "mmdm_time_view",
            "play: this window has no time view widget (mmdm_time_view is gone from the skeleton) - there is"
            " nothing to advance");
        return the_answer_of_the_inner_command(window.land_the_inner_answer(refusal), name);
    }
    const int from = time_view->frame();
    session.note_the_playback(true);
    for (int tick = 0; tick < ticks; ++tick)
        the_playback_walks_a_beat(window, session, *time_view);
    session.note_the_playback(false);
    session::AppOutcome outcome = session.note_playback(ticks, from, time_view->frame(), session.state().frame);
    const int session_frame = session.state().frame;
    const bool cursor_is_the_session_frame = outcome.playback_widget_matches_session;
    const std::string landed = outcome.command;
    OperatorResult answer = the_answer_of_the_inner_command(window.land_the_inner_answer(std::move(outcome)), name);
    answer.data_json = std::string("{\"surface\":\"mmdm_gui\",\"has_window\":true,\"landed\":") + json::quote(landed) +
                       ",\"ticks\":" + json::integer(ticks) + ",\"widget_frame\":" + json::integer(time_view->frame()) +
                       ",\"session_frame\":" + json::integer(session_frame) +
                       ",\"cursor_is_the_session_frame\":" + (cursor_is_the_session_frame ? "true" : "false") + "}";
    return answer;
}

}

//   手还按着的时候开播：节拍第一拍就把游标走掉，候选姿态被收走，而指针还按着 —— 那条拖拽在指针底下消失。
//   所以开播这一下在门口拒绝，判词点名挡在路上的那件事（手势握着哪几根骨）。
std::string a_gesture_is_in_the_way(session::AppSession &session) {
    const session::AppState state = session.state();
    std::string what;
    for (const std::string &bone : state.gesture_bones)
        what += (what.empty() ? "bone(s) '" : "', '") + bone;
    if (!state.gesture_bones.empty())
        what += "'";
    for (const std::string &morph : state.gesture_morphs)
        what += (what.empty() ? "morph weight(s) '" : ", '") + morph;
    if (!state.gesture_morphs.empty())
        what += "'";
    const std::string standing = what.empty() ? "the gesture was opened on frame " + std::to_string(state.frame)
                                              : what + " held on frame " + std::to_string(state.frame);
    if (session.gizmo().dragging())
        return "a drag is still held open (the pointer has not let go; " + standing + ")";
    if (session.gizmo().holding_a_candidate())
        return "a gesture still holds a candidate pose that has not been written to a key (" + standing + ")";
    return std::string();
}

OperatorResult run_the_play_pause(MainWindow &window, session::AppSession &session, const std::string &name) {
    OperatorResult out;
    TimeView *time_view = window.time_view();
    if (time_view == nullptr) {
        const session::AppOutcome refusal = session.note_refusal(
            "playback_pause", "mmdm_time_view",
            "play_pause: this window has no time view widget (mmdm_time_view is gone from the skeleton) - there is"
            " nothing to start or stop");
        return the_answer_of_the_inner_command(window.land_the_inner_answer(refusal), name);
    }
    //  播放这一格在会话里：算子写它，窗口在跟上那一处让钟与按钮读它。
    const bool was = session.playing();
    if (!was) {
        const std::string in_the_way = a_gesture_is_in_the_way(session);
        if (!in_the_way.empty()) {
            const session::AppOutcome refusal = session.note_refusal(
                "playback_pause", "mmdm_time_view",
                "play_pause: the playback cannot start: " + in_the_way +
                    " - a beat walks the cursor off the frame the gesture was started on, so the gesture would be"
                    " taken away under the pointer; finish the drag (Return writes it, Esc drops it) or let go of"
                    " the pointer first; nothing was done and the playback is still stopped");
            return the_answer_of_the_inner_command(window.land_the_inner_answer(refusal), name);
        }
    }
    session.note_the_playback(!was);
    const bool now = session.playing();
    out.ok = true;
    out.log.assign(1, log_line(LogLevel::Ok, name + ": the playback " + (now ? "runs" : "is stopped") + " (it was " +
                                                 (was ? "running" : "stopped") + "; the cursor stands on frame " +
                                                 std::to_string(time_view->frame()) + ")"));
    out.data_json = std::string("{\"surface\":\"mmdm_time_view\",\"has_window\":true,\"playing\":") +
                    (now ? "true" : "false") + ",\"was_playing\":" + (was ? "true" : "false") +
                    ",\"frame\":" + json::integer(time_view->frame()) + "}";
    session.note_what_this_call_did(name, out);
    return out;
}

OperatorResult run_the_beat(MainWindow &window, session::AppSession &session, const std::string &name) {
    TimeView *time_view = window.time_view();
    if (time_view == nullptr) {
        const session::AppOutcome refusal = session.note_refusal(
            "beat", "mmdm_time_view",
            "beat: this window has no time view widget (mmdm_time_view is gone from the skeleton) - there is"
            " nothing to advance");
        return the_answer_of_the_inner_command(window.land_the_inner_answer(refusal), name);
    }
    const int from = time_view->frame();
    const bool walked = the_playback_walks_a_beat(window, session, *time_view);
    const int frame = time_view->frame();
    OperatorResult out;
    out.ok = true;
    const std::string said =
        walked ? ": the playback walked one beat, the cursor stands on frame " + std::to_string(frame)
               : ": the playback walked nothing (it is stopped, or it stands on the last frame), the cursor stands"
                 " on frame " +
                     std::to_string(frame);
    out.log.assign(1, log_line(LogLevel::Ok, name + said));
    out.data_json = std::string("{\"surface\":\"mmdm_time_view\",\"has_window\":true,\"walked\":") +
                    (walked ? "true" : "false") + ",\"from_frame\":" + json::integer(from) +
                    ",\"frame\":" + json::integer(frame) + "}";
    session.note_what_this_call_did(name, out);
    return out;
}

OperatorResult run_the_help(MainWindow &window, session::AppSession &session, const std::string &name) {
    session::AppOutcome outcome =
        name == kHelpAboutOperatorName ? session.note_help_about(name) : session.note_help_usage(name);
    const session::AppOutcome &landed = window.land_the_inner_answer(std::move(outcome));
    OperatorResult answer = the_answer_of_the_inner_command(landed, name);
    answer.data_json = std::string("{\"surface\":\"mmdm_gui\",\"has_window\":true,\"landed\":") +
                       json::quote(landed.command) + ",\"kind\":" + json::quote(landed.help_kind) +
                       ",\"bytes\":" + json::integer(static_cast<long long>(landed.help_payload.size())) +
                       ",\"ok\":" + (landed.ok ? "true" : "false") + "}";
    return answer;
}

OperatorResult MainWindow::run_a_console_scrap(session::AppSession &session, const std::string &name,
                                               const std::string &code, const std::string &) {
    OperatorResult out;
    ConsolePanel *panel = console();
    if (panel == nullptr) {
        const session::AppOutcome refusal = session.note_refusal(
            "console", "mmdm_dock_console",
            "console: this window has no console panel (mmdm_dock_console is gone from the tree) - there is"
            " nowhere to run code");
        return the_answer_of_the_inner_command(land_the_inner_answer(refusal), name);
    }
    //   这一段代码跑在别人那一层里（控制台算子从脚本里被叫到时就是如此）：里面那一层放掉之后，外面那一次的
    //   绑定自己还在，于是外面接着调算子时"谁在问"不会丢；而且外面有一层时，这段代码就跑在**那一层**上，
    //   换一份绑定会让外面把里面那些行算成自己的。但"谁在问"仍旧是控制台，所以借出去那一份 context 的
    //   前台名在这一段里临时定成控制台绑定自己那个名字，跑完恢复。
    mmdm::SessionAccess *outer = mmdm::OperatorDoor::instance().the_access_of_this_script();
    const bool running_on_the_outer = outer != nullptr;
    if (running_on_the_outer)
        outer->set_the_borrowed_surface(console_binding_->the_surface());
    mmdm::ScriptReport report;
    {
        //   控制台这一行是一个最外层作用域：里面那几条算子都不自己开火，这一行跑完才收敛一次。
        mmdm::SessionAccess *the_one_running = running_on_the_outer ? outer : console_binding_.get();
        const mmdm::OperatorDoor::ScriptScope the_scope(session, *the_one_running);
        report = panel->run(code);
    }
    if (running_on_the_outer)
        outer->restore_the_borrowed_surface();
    const mmdm::ScriptRecordLine line = mmdm::script_record_line(code, report);
    session::AppOutcome outcome = session.note_console(line.code, line.verdict, line.judged_yes);
    OperatorResult answer = the_answer_of_the_inner_command(land_the_inner_answer(std::move(outcome)), name);
    //  这一行是控制台自己的台帐（它在会话上落的那些行是它跑的代码自己的调用落的，见"一次调用一行账"那一条）。
    answer.data_json = std::string("{\"surface\":\"mmdm_dock_console\",\"has_window\":true,"
                                   "\"landed\":\"console\",\"bytes\":") +
                       json::integer(static_cast<long long>(line.code.size())) +
                       ",\"judged_yes\":" + (line.judged_yes ? "true" : "false") +
                       ",\"verdict\":" + json::quote(line.verdict) + ",\"ok\":" + (answer.ok ? "true" : "false") + "}";
    return answer;
}

std::vector<Operator> interface_action_operators() {
    std::vector<Operator> ops;
    ops.push_back(make_a_window_operator(
        kHelpUsageOperatorName,
        "put this program's usage text into the help panel and the status line (the same bytes mmdm_gui --help"
        " prints)",
        {},
        [the_name = std::string(kHelpUsageOperatorName)](const Params &values, const InteractionContext &) {
            return the_action_refusal(the_name, values);
        },
        [the_name = std::string(kHelpUsageOperatorName)](const Params &, InteractionContext &context) {
            return run_the_help(*the_window_of_this_call(), the_session_of(context), the_name);
        }));
    ops.push_back(make_a_window_operator(
        kHelpAboutOperatorName,
        "put the about text (version, Qt, platform, the licences and where the source is) into the help panel and"
        " the status line",
        {},
        [the_name = std::string(kHelpAboutOperatorName)](const Params &values, const InteractionContext &) {
            return the_action_refusal(the_name, values);
        },
        [the_name = std::string(kHelpAboutOperatorName)](const Params &, InteractionContext &context) {
            return run_the_help(*the_window_of_this_call(), the_session_of(context), the_name);
        }));
    ops.push_back(make_a_window_operator(
        kConsoleOperatorName,
        "run one piece of Python in the window's own console (the console's namespace persists between"
        " calls; the answer says how many bytes of code ran and what it concluded)",
        {OperatorParam{"code", true, "the Python to run, unchanged (the console panel keeps the namespace)", "",
                       ParamType::Text}},
        [the_name = std::string(kConsoleOperatorName)](const Params &values, const InteractionContext &) {
            return the_action_refusal(the_name, values);
        },
        [the_name = std::string(kConsoleOperatorName)](const Params &values, InteractionContext &context) {
            return the_window_of_this_call()->run_a_console_scrap(the_session_of(context), the_name,
                                                                  param_text(values, "code"), context.surface);
        }));
    ops.push_back(make_a_window_operator(
        kCloseWindowOperatorName,
        "close this window now; the exit flow that asks about unsaved changes is the built-in script the quit"
        " menu row points at (run that row to be asked), and the answer says whether the window closed",
        {},
        [the_name = std::string(kCloseWindowOperatorName)](const Params &values, const InteractionContext &) {
            return the_action_refusal(the_name, values);
        },
        [the_name = std::string(kCloseWindowOperatorName)](const Params &, InteractionContext &context) {
            return run_the_close_window(*the_window_of_this_call(), the_session_of(context), the_name);
        }));
    ops.push_back(make_a_window_operator(
        kPlayOperatorName,
        "advance the timeline by n ticks: the widget's cursor and the session's frame move together, and"
        " the playback's one accounting line is the session's own",
        {OperatorParam{"ticks", true,
                       "how many ticks to advance (a positive whole number: zero ticks"
                       " advance nothing and are refused)",
                       "", ParamType::Integer}},
        [the_name = std::string(kPlayOperatorName)](const Params &values, const InteractionContext &) {
            return the_action_refusal(the_name, values);
        },
        [the_name = std::string(kPlayOperatorName)](const Params &values, InteractionContext &context) {
            return run_the_play(*the_window_of_this_call(), the_session_of(context), values, the_name);
        }));
    ops.push_back(make_a_window_operator(
        kPlayPauseOperatorName,
        "start or stop the playback: one cell of the session, written here (the View menu row, the P key and the"
        " timeline's play button all land on this one operator; the play switch writes no edit data)",
        {},
        [the_name = std::string(kPlayPauseOperatorName)](const Params &values, const InteractionContext &) {
            return the_action_refusal(the_name, values);
        },
        [the_name = std::string(kPlayPauseOperatorName)](const Params &, InteractionContext &context) {
            return run_the_play_pause(*the_window_of_this_call(), the_session_of(context), the_name);
        }));
    ops.push_back(make_a_window_operator(
        kBeatOperatorName,
        "walk the playback one beat: the cursor and the world move one frame forward, and the last frame stops"
        " the playback instead of wrapping; the time view follows the frame the session lands on",
        {},
        [the_name = std::string(kBeatOperatorName)](const Params &values, const InteractionContext &) {
            return the_action_refusal(the_name, values);
        },
        [the_name = std::string(kBeatOperatorName)](const Params &, InteractionContext &context) {
            return run_the_beat(*the_window_of_this_call(), the_session_of(context), the_name);
        }));
    return ops;
}

}
}
