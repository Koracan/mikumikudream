#pragma once

#include "core/edit_data.h"
#include "core/edit_values.h"
#include "core/key_types.h"
#include "core/log_line.h"
#include "core/project_value.h"
#include "host_next/session_host.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/values.h"
#include "session/undo.h"
#include "session/view.h"
#include "session/view_write.h"
#include "session_next/session.h"

#include <cstddef>
#include <cstdio>
#include <string>
#include <vector>

namespace instrument {

using mmdm::CameraTrackValue;
using mmdm::EditData;
using mmdm::Identity;
using mmdm::operators::AnswerShape;
using mmdm::operators::AnswerWith;
using mmdm::operators::CallStatus;
using mmdm::operators::OperatorResult;
using mmdm::operators::Params;
using mmdm::session::EditStack;
using mmdm::session::Session;
using mmdm::session::View;

inline const char *shape_name(AnswerShape shape) {
    switch (shape) {
    case AnswerShape::None:
        return "None";
    case AnswerShape::Text:
        return "Text";
    case AnswerShape::State:
        return "State";
    case AnswerShape::RowModel:
        return "RowModel";
    case AnswerShape::Switches:
        return "Switches";
    case AnswerShape::Handles:
        return "Handles";
    case AnswerShape::Timeline:
        return "Timeline";
    case AnswerShape::Properties:
        return "Properties";
    case AnswerShape::Appearance:
        return "Appearance";
    case AnswerShape::Evidence:
        return "Evidence";
    case AnswerShape::Digest:
        return "Digest";
    case AnswerShape::ExportProgress:
        return "ExportProgress";
    case AnswerShape::RenderDevice:
        return "RenderDevice";
    }
    return "Unknown";
}

inline const char *yes_no(bool value) { return value ? "yes" : "no"; }

//   The parts every probe shares: its own step and failure counters, the calls it makes on the host it made, and the
//   cells it reads out of an answer's own text. One probe owns one family's readings, so a family's steps move no other
//   family's counts and no part of the instrument is shared mutable state.
class Probe {
  public:
    //   The line a probe opens with: the session it made, and the two checks that say this session starts empty. The
    //   cells are printed rather than only checked, because the readings below name identities this line is the origin
    //   of.
    void say_a_new_host(const char *family, const Session &the_session) {
        std::printf("probe=%s host=new %s models=%zu depth=%zu cursor=%zu\n", family,
                    identity_cells(the_session).c_str(), the_session.edit().models(), the_session.history().depth(),
                    the_session.history().cursor());
        check(the_session.edit().models() == 0, std::string("the host '") + family + "' made holds no model");
        check(the_session.history().depth() == 0, std::string("the host '") + family + "' made holds no step");
    }

    void say_done(const char *family) const {
        std::printf("probe=%s done steps=%d failures=%d\n", family, steps_, failures_);
    }

    void check(bool ok, const std::string &what) {
        std::printf("[%s] %s\n", ok ? " ok " : "FAIL", what.c_str());
        if (!ok)
            failures_++;
    }

    int steps() const { return steps_; }
    int failures() const { return failures_; }

    int next_step() { return ++steps_; }

    void say_store(const char *when) {
        const mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
        std::printf("step=%d store when=%s held_bytes=%lld budget_bytes=%lld frames=%zu\n", next_step(), when,
                    store.held_bytes(), store.budget_bytes, store.frames.size());
    }

    OperatorResult ask(mmdm::host::SessionHost &host, const char *name) { return ask_with(host, name, Params()); }

    OperatorResult ask_with(mmdm::host::SessionHost &host, const char *name, const Params &params) {
        OperatorResult answer;
        const CallStatus status = host.call(name, params, answer);
        say_reading(next_step(), name, status, answer);
        check(status == CallStatus::Ran, std::string("the door ran '") + name + "'");
        return answer;
    }

    //   The instrument reads the answer's own text instead of keeping a second copy of the cells beside it: the text
    //   is the answer.
    std::string text_cell(const std::string &text, const char *name) const {
        const std::string key = std::string("\"") + name + "\":\"";
        const std::size_t at = text.find(key);
        if (at == std::string::npos)
            return std::string("-");
        const std::size_t from = at + key.size();
        const std::size_t to = text.find('"', from);
        return to == std::string::npos ? std::string("-") : text.substr(from, to - from);
    }

    std::string number_cell(const std::string &text, const char *name) const {
        const std::string key = std::string("\"") + name + "\":";
        const std::size_t at = text.find(key);
        if (at == std::string::npos)
            return std::string("-");
        const std::size_t from = at + key.size();
        const std::size_t to = text.find_first_of(",}", from);
        return to == std::string::npos ? std::string("-") : text.substr(from, to - from);
    }

    std::string array_cell(const std::string &text, const char *name) const {
        const std::string key = std::string("\"") + name + "\":[";
        const std::size_t at = text.find(key);
        if (at == std::string::npos)
            return std::string("-");
        const std::size_t from = at + key.size() - 1;
        const std::size_t to = text.find(']', from);
        return to == std::string::npos ? std::string("-") : text.substr(from, to - from + 1);
    }

    bool truth_cell(const std::string &text, const char *name) const {
        return text.find(std::string("\"") + name + "\":true") != std::string::npos;
    }

    std::string identity_prefix(const Identity &identity) const { return identity.hex().substr(0, 16); }

    std::string identity_cells(const Session &the_session) const {
        return "view_identity=" + the_session.view().identity().hex() +
               " edit_identity=" + the_session.edit().identity().hex() +
               " history_cell=" + the_session.history().history_cell_identity().hex();
    }

  private:
    //   One line per call: the name it was made by, the shape it answered with, how the door judged it, the cells this
    //   run names as that reading's key, and the answer's own text.
    void say_reading(int step, const char *name, CallStatus status, const OperatorResult &answer) const {
        const std::string why = answer.refusal.empty() ? std::string("-") : answer.refusal;
        std::printf("step=%d reading name=%s shape=%s door=%s ok=%s refused=%s refusal=\"%s\" text=%s\n", step, name,
                    shape_name(answer.reading.shape), mmdm::operators::call_status_text(status, answer.ok).c_str(),
                    yes_no(answer.ok), yes_no(answer.refused), why.c_str(), answer.reading.text.c_str());
    }

    int steps_ = 0;
    int failures_ = 0;
};

//   The temporary operator this run registers: it writes the view's cursor and nothing else, so the face the landing
//   acts on is the one its own answer type names. The new view comes from the view's own write door and not from a
//   constructor with one argument per cell: a cell added to the view then costs this instrument nothing.
inline AnswerWith<View> the_cursor_moves(const Params &, const EditData &, const View &view, const EditStack &) {
    AnswerWith<View> answer;
    answer.view() = mmdm::session::write_the_cursor(view, view.cursor() + 1);
    answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok,
                                        "instrument: the cursor moved by one frame; this call wrote the view and"
                                        " nothing else"));
    return answer;
}

//   The instrument's own write of the edit data: the timeline's start frame moves by one and nothing else, so a scope
//   that runs this call is a scope that moved the value. The leave_it_alone switch hands the value it was given back
//   instead, so a scope can close on a value that did not move.
inline AnswerWith<EditData> the_edit_data_moves(const Params &params, const EditData &document, const View &,
                                                const EditStack &) {
    AnswerWith<EditData> answer;
    if (mmdm::operators::param_named(params, "leave_it_alone")) {
        answer.edit() = document;
        answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok, "instrument: the value was handed back as it was;"
                                                                " this call wrote the edit data and moved"
                                                                " nothing"));
        return answer;
    }
    const mmdm::TimelineValue timeline = document.project().timeline();
    const mmdm::TimelineValue moved(timeline.start_frame() + 1, timeline.fps(), timeline.end_pinned(),
                                    timeline.pinned_end());
    answer.edit() = EditData(document.model_slots(), document.order(),
                             CameraTrackValue(document.camera_source(), document.camera_keys()),
                             mmdm::the_project_with_the_timeline(document.project(), moved));
    answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok, "instrument: the timeline's start frame moved by one;"
                                                            " this call wrote the edit data and nothing else"));
    return answer;
}

//   The instrument's two own operators enter the registry here: the kit owns their implementations, so main names
//   one call and holds no second copy of their parameter tables.
inline void register_the_instrument_operators() {
    mmdm::operators::Operator write_the_view{"instrument_move_the_cursor",
                                             mmdm::operators::OperatorVisibility::Internal};
    write_the_view.set_the_implementation(the_cursor_moves);
    write_the_view.summary = "the instrument's own write of the view's cursor";
    mmdm::operators::add_operator(write_the_view);

    mmdm::operators::Operator write_the_edit_data{"instrument_rewrite_the_camera_source",
                                                  mmdm::operators::OperatorVisibility::Internal};
    write_the_edit_data.set_the_implementation(the_edit_data_moves);
    write_the_edit_data.summary = "the instrument's own write of the edit data";
    write_the_edit_data.params = {
        mmdm::operators::OperatorParam{"leave_it_alone", false,
                                       "hand the value back as it was, so the scope closes on a value that did not"
                                       " move",
                                       "", mmdm::operators::ParamType::Switch, false}};
    mmdm::operators::add_operator(write_the_edit_data);
}

//   The two cells these probes read out of an answer: a count that may be absent (a reading that answered no text has
//   none, and -1 is what a check then goes red on), and the scene's order as the identities a reader sees.
inline long long the_count_cell(const Probe &probe, const std::string &text, const char *name) {
    const std::string cell = probe.number_cell(text, name);
    return cell == "-" ? -1 : std::stoll(cell);
}

//   One cell of the store account's dropped object: the same names are read twice in that text, so the search starts
//   after the marker only the second copy carries.
inline long long the_dropped_cell(const Probe &probe, const std::string &text, const char *name) {
    const std::size_t at = text.find("\"dropped\":{");
    if (at == std::string::npos)
        return -1;
    const std::string cell = probe.number_cell(text.substr(at), name);
    return cell == "-" ? -1 : std::stoll(cell);
}

inline std::string the_order_cell(const EditData &edit) {
    std::string order;
    for (const std::string &identity : mmdm::operators::the_model_order(edit))
        order += (order.empty() ? "" : ",") + identity;
    return order.empty() ? std::string("(none)") : order;
}

}
