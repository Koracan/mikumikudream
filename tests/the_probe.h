#pragma once

#include "core/merkle.h"
#include "host_next/session_host.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "session/undo.h"
#include "session/view.h"
#include "session_next/session.h"

#include <cstdio>
#include <string>

using mmdm::Identity;
using mmdm::operators::AnswerShape;
using mmdm::operators::CallStatus;
using mmdm::operators::OperatorResult;
using mmdm::operators::Params;
using mmdm::session::Session;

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

