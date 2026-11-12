#pragma once

#include "core/display_options.h"
#include "core/edit_data.h"
#include "core/edit_values.h"
#include "core/key_types.h"
#include "core/persistent_vector.h"
#include "core/project_value.h"
#include "core/log_line.h"
#include "core/merkle.h"
#include "host_next/session_host.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/digest_family.h"
#include "operators_next/edit_writes.h"
#include "operators_next/door.h"
#include "operators_next/frame_family.h"
#include "operators_next/gesture_writes.h"
#include "operators_next/history_family.h"
#include "operators_next/ledger_family.h"
#include "operators_next/loaders_family.h"
#include "operators_next/operator.h"
#include "operators_next/picture.h"
#include "operators_next/registry.h"
#include "operators_next/rig_family.h"
#include "operators_next/row_model.h"
#include "operators_next/scene_family.h"
#include "operators_next/state.h"
#include "operators_next/state_family.h"
#include "operators_next/view_writes.h"
#include "operators_next/values.h"
#include "operators_next/writing_family.h"
#include "session/frame_cells.h"
#include "session/undo.h"
#include "session/view.h"
#include "session/view_write.h"
#include "session_next/session.h"
#include <array>
#include <cstddef>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <system_error>
#include <vector>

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

//   The state answer is one object, it names no cell that says the same thing twice, and the cell this layer appends
//   (the save point) is in it: a cut that quietly stopped cutting shows up in the second line of this reading.
inline void check_the_state_cells(Probe &probe, const OperatorResult &answer) {
    const std::string &text = answer.reading.text;
    const bool one_object = text.size() >= 2 && text.front() == '{' && text.back() == '}';
    const bool no_load_end = text.find("\"load_end\"") == std::string::npos;
    const bool the_save_point = text.find("\"save_point\"") != std::string::npos;
    std::printf("state-cells-shape one_object=%s no_load_end=%s save_point=%s\n", yes_no(one_object),
                yes_no(no_load_end), yes_no(the_save_point));
    probe.check(one_object, "the state answer's text is one object");
    probe.check(no_load_end, "the state answer names no load_end cell");
    probe.check(the_save_point, "the state answer carries the save point this layer appends");
}

//   The two cells these probes read out of an answer: a count that may be absent (a reading that answered no text has
//   none, and -1 is what a check then goes red on), and the scene's order as the identities a reader sees.
inline long long the_count_cell(const Probe &probe, const std::string &text, const char *name) {
    const std::string cell = probe.number_cell(text, name);
    return cell == "-" ? -1 : std::stoll(cell);
}
