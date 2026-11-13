#pragma once

#include "core/edit_data.h"
#include "core/edit_delta.h"
#include "core/log_line.h"
#include "session_next/undo.h"
#include "session_next/view.h"
#include "session_next/landing.h"

#include <string>
#include <tuple>
#include <vector>

namespace mmdm {
namespace operators {

using session::the_written_cells::the_carries;
using session::the_written_cells::the_cell_of;

//   Which of the three values a call wrote. An empty face writes none of them.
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

//   The account of the writes one call made: one delta per write, in the order the call made them. It is not a cell of
//   any value, so it rides on the answer and the landing hands it to the edit history.
using WriteAccount = std::vector<EditDelta>;

//   The half of an answer that is not written cells: what it read, what it has to say, what it left on disk, what it
//   wrote, and whether it judged yes. A landing takes the cells away and this half is what the door hands on, so an
//   answer that ran and a landed answer are the same type.
struct AnswerCommon {
    OperatorAnswerReading reading;
    std::vector<std::string> log;
    std::vector<OperatorOutput> outputs;
    bool ok = true;
    bool refused = false;
    std::string refusal;
    WriteAccount deltas;

    //   A refusal is these cells and nothing else: the answer is not ok, it says it refused, and its one line says why.
    void refuse(const std::string &why);
};

//   A call that wrote nothing.
struct Answer : AnswerCommon {};

//   A call that wrote those cells and only those: the face is the template's arguments.
template <class... Written> struct AnswerWith : AnswerCommon {
    std::tuple<Written...> cells;

    EditData &edit() { return the_cell_of<EditData>(cells); }
    session::View &view() { return the_cell_of<session::View>(cells); }
    session::EditStack &history() { return the_cell_of<session::EditStack>(cells); }
};

using OperatorResult = AnswerCommon;

//   The answer a call that wrote nothing hands back: a landing has no way to skip a cell an answer wrote, so the only
//   value a refusal of an edit-data writer can carry is the one that stood when the call came in.
AnswerWith<EditData> keep_the_document(AnswerWith<EditData> answer, const EditData &edit, const std::string &why);

//   The same for a call that writes two cells: a refusal hands both of them back as they came in, because a landing has
//   no way to skip a cell an answer wrote.
AnswerWith<EditData, session::View> keep_both(AnswerWith<EditData, session::View> answer, const EditData &edit,
                                              const session::View &view, const std::string &why);

//   The face an answer type names: read off its own arguments, so a declaration has no second place to be wrong.
template <class AnswerType> struct writes_of;

template <> struct writes_of<Answer> {
    static constexpr Writes value{};
};

template <class... Written> struct writes_of<AnswerWith<Written...>> {
    static constexpr Writes value{the_carries<EditData, Written...>, the_carries<session::View, Written...>,
                                  the_carries<session::EditStack, Written...>};
};

static_assert(writes_of<Answer>::value.empty());
static_assert(writes_of<AnswerWith<session::View>>::value == Writes{false, true, false});
static_assert(writes_of<AnswerWith<EditData, session::EditStack>>::value == Writes{true, false, true});

enum class CallStatus {
    Ran,
    UnknownOperator,
    InvalidParams,
    FlagScopeRefused,
    ContextRefused,
};

//   What a front end leaves behind for one end of one call, as the number a caller concludes from. A refusal carries
//   one number whatever refused it; a call that ran carries whether it judged yes; the fourth is the front end's own.
enum ExitCode : int {
    kJudgedYes = 0,
    kJudgedNo = 1,
    kRefused = 2,
    kNoSuchName = 3,
};

int exit_code_of(CallStatus status, const AnswerCommon &answer);

std::string call_status_text(CallStatus status, bool ok);

//   The name of one end of a call, as the table spells it.
const char *call_status_name(CallStatus status);
std::string first_fail_text(const std::vector<std::string> &log);

}
}
