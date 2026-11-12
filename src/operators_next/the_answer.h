#pragma once

#include "core/log_line.h"
#include "session_next/written.h"

#include <string>
#include <utility>
#include <variant>
#include <vector>

namespace mmdm {
namespace operators {

//   The write face of one call: which of the three values it writes. An empty face writes none of them.
struct Writes {
    bool document = false;
    bool view = false;
    bool history = false;

    constexpr bool empty() const { return !document && !view && !history; }
    constexpr bool operator==(const Writes &other) const {
        return document == other.document && view == other.view && history == other.history;
    }
    constexpr bool operator!=(const Writes &other) const { return !(*this == other); }
};

//   The face each written shape names. Nothing else decides it: an implementation's return type is the one source.
template <class Written> struct the_face_of;

template <> struct the_face_of<session::Nothing> {
    static constexpr Writes value{};
};

template <> struct the_face_of<session::TheView> {
    static constexpr Writes value{false, true, false};
};

template <> struct the_face_of<session::TheEdit> {
    static constexpr Writes value{true, false, false};
};

template <> struct the_face_of<session::TheBoth> {
    static constexpr Writes value{true, true, false};
};

template <> struct the_face_of<session::TheHistory> {
    static constexpr Writes value{false, false, true};
};

template <> struct the_face_of<session::TheBothAndTheHistory> {
    static constexpr Writes value{true, false, true};
};

struct OperatorOutput {
    std::string role;
    std::string path;
    long long bytes = 0;
    std::string sha256;
};

enum class AnswerShape {
    None,
    Text,
    State,
    RowModel,
    Switches,
    Handles,
    Timeline,
    Properties,
    Appearance,
    Evidence,
    Digest,
    ExportProgress,
    RenderDevice,
};

//   The reading half of an answer: the shape it answers with and the text of it.
struct OperatorAnswerReading {
    AnswerShape shape = AnswerShape::None;
    std::string text;
};

//   One answer: the cells the call wrote, its log, its outputs, whether it judged yes, and its reading half. The
//   written cells are the only part a landing acts on.
template <class Written> struct TheAnswer {
    Written written;
    std::vector<std::string> log;
    std::vector<OperatorOutput> outputs;
    bool ok = true;
    bool refused = false;
    std::string refusal;
    OperatorAnswerReading reading;

    //   A refusal is these three cells and nothing else: the answer is not ok, it says it refused, and its one line
    //   says why.
    void refuse(const std::string &why);
};

using AnswerNothing = TheAnswer<session::Nothing>;
using AnswerTheView = TheAnswer<session::TheView>;
using AnswerTheEdit = TheAnswer<session::TheEdit>;
using AnswerTheBoth = TheAnswer<session::TheBoth>;
using AnswerTheHistory = TheAnswer<session::TheHistory>;
using AnswerTheBothAndTheHistory = TheAnswer<session::TheBothAndTheHistory>;

//   The face of an answer is the shape it carries: this is the one place a write face is read off a type.
template <class Answer> struct writes_of;

template <class Written> struct writes_of<TheAnswer<Written>> {
    static constexpr Writes value = the_face_of<Written>::value;
};

template <class Answer> struct the_written_of;

template <class Written> struct the_written_of<TheAnswer<Written>> {
    using type = Written;
};

//   The six written shapes behind one type: the door erases the shape, lands it, and never runs an implementation
//   for a caller that would have to know which one it is.
using WrittenCells = std::variant<session::Nothing, session::TheView, session::TheEdit, session::TheBoth,
                                  session::TheHistory, session::TheBothAndTheHistory>;

//   What the door hands back: the same answer with the written shape erased.
struct OperatorResult {
    bool ok = true;
    bool refused = false;
    std::string refusal;
    std::vector<std::string> log;
    std::vector<OperatorOutput> outputs;
    OperatorAnswerReading reading;
    WrittenCells written;

    void refuse(const std::string &why);
};

enum class CallStatus {
    Ran,
    UnknownOperator,
    InvalidParams,
    FlagScopeRefused,
    ContextRefused,
};

std::string call_status_text(CallStatus status, bool ok);
std::string first_fail_text(const std::vector<std::string> &log);

template <class Written> void TheAnswer<Written>::refuse(const std::string &why) {
    ok = false;
    refused = true;
    refusal = why;
    log.assign(1, log_line(LogLevel::Fail, why));
}

template <class Written> OperatorResult the_erased_answer(TheAnswer<Written> answer) {
    OperatorResult out;
    out.ok = answer.ok;
    out.refused = answer.refused;
    out.refusal = std::move(answer.refusal);
    out.log = std::move(answer.log);
    out.outputs = std::move(answer.outputs);
    out.reading = std::move(answer.reading);
    out.written = std::move(answer.written);
    return out;
}

}
}
