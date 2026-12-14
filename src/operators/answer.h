#pragma once

#include "io/data_sink.h"
#include "core/text_builder.h"
#include "session/edit_data.h"
#include "core/log_line.h"
#include "session/undo.h"
#include "session/view.h"
#include "session/landing.h"

#include <string>
#include <string_view>
#include <tuple>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

using session::written_cells::carries;
using session::written_cells::cell_of;

//   Which of the three values a call wrote. An empty face writes none of them.
struct Writes {
    bool edit_data = false;
    bool view = false;
    bool history = false;

    constexpr bool empty() const { return !edit_data && !view && !history; }
    constexpr bool operator==(const Writes &other) const {
        return edit_data == other.edit_data && view == other.view && history == other.history;
    }
    constexpr bool operator!=(const Writes &other) const { return !(*this == other); }
};

//   The handle an answer's typed values are written through: the front end that will consume the answer supplies the
//   sink before the call, the operator writes into it while it runs, and the door appends its own keys afterwards. Nobody
//   on this path builds text, and a number stays a number all the way to the other side.
struct OperatorData {
    io::DataSink *sink = nullptr;
    //   Whether what is written here is the shape of an answer rather than an answer.
    bool declaring = false;

    OperatorData() = default;
    explicit OperatorData(io::DataSink &into) : sink(&into), declaring(into.declaring()) {}

    //   The handle a declaration of one written answer reads its shape through: the sink keeps the keys this answer
    //   wrote, and a branch the answer did not take keeps writing nothing, so an answer that writes no_op where it
    //   would have written declares the write.
    static OperatorData written_answer(io::DataSink &into) {
        OperatorData out(into);
        out.declaring = false;
        return out;
    }

    bool writing() const { return sink != nullptr; }

    //   The handle one branch writes through: a branch this call did not take writes nothing, and a declaration takes
    //   every branch, because every key an answer can carry is what a caller is told it carries.
    OperatorData when(bool taken) const { return (taken || declaring) ? *this : OperatorData{}; }

    //   The elements a list answer walks: what the call gave, or the one element a declaration stands on in a list the
    //   call left empty, so a list of objects declares the keys of its elements.
    template <class Element> io::Elements<Element> each(const std::vector<Element> &given) const {
        return io::elements(given, sink != nullptr && sink->declaring());
    }

    OperatorData key(std::string_view name) const {
        if (sink != nullptr)
            sink->key(name);
        return *this;
    }
    OperatorData text(std::string_view value) const {
        if (sink != nullptr)
            sink->text(value);
        return *this;
    }
    OperatorData integer(long long value) const {
        if (sink != nullptr)
            sink->integer(value);
        return *this;
    }
    OperatorData number(double value) const {
        if (sink != nullptr)
            sink->number(value);
        return *this;
    }
    OperatorData truth(bool value) const {
        if (sink != nullptr)
            sink->truth(value);
        return *this;
    }
    OperatorData null() const {
        if (sink != nullptr)
            sink->null();
        return *this;
    }
    OperatorData begin_object() const {
        if (sink != nullptr)
            sink->begin_object();
        return *this;
    }
    OperatorData end_object() const {
        if (sink != nullptr)
            sink->end_object();
        return *this;
    }
    OperatorData begin_array() const {
        if (sink != nullptr)
            sink->begin_array();
        return *this;
    }
    OperatorData end_array() const {
        if (sink != nullptr)
            sink->end_array();
        return *this;
    }
};

//   The half of an answer that is not written cells: what it read, what it has to say, what it left on disk, what it
//   wrote, and whether it judged yes. A landing takes the cells away and this half is what the door hands on, so an
//   answer that ran and a landed answer are the same type.
struct AnswerCommon {
    //   Where this answer's typed values were written, as the door handed it to the implementation. It is the same
    //   object the front end will hand over, so the C++ answer and the Python answer are one shape.
    OperatorData data;
    bool ok = true;
    //   Why this call is not ok: the door's own refusal before it ran, or what the run itself found. Empty when ok.
    std::string error;

    void refuse(const std::string &why);
    void refuse(const TextBuilder &why);
};

//   A call that wrote nothing.
struct Answer : AnswerCommon {};

//   A call that wrote those cells and only those: the face is the template's arguments.
template <class... Written> struct AnswerWith : AnswerCommon {
    AnswerWith() = default;
    //   The cells a call lands on, built once where the answer is made: an answer that hands back a value it already
    //   has would otherwise default-construct a second one only to overwrite it.
    explicit AnswerWith(Written... written) : cells(std::move(written)...) {}

    std::tuple<Written...> cells;

    EditData &edit() { return cell_of<EditData>(cells); }
    session::View &view() { return cell_of<session::View>(cells); }
    session::EditStack &history() { return cell_of<session::EditStack>(cells); }
};

using OperatorResult = AnswerCommon;

//   The answer a call that wrote nothing hands back: a landing has no way to skip a cell an answer wrote, so the only
//   value a refusal of an edit-data writer can carry is the one that stood when the call came in.
AnswerWith<EditData> keep_edit_data(AnswerWith<EditData> answer, const EditData &edit, const std::string &why);
AnswerWith<EditData> keep_edit_data(AnswerWith<EditData> answer, const EditData &edit, const TextBuilder &why);

//   The same for a call that writes two cells: a refusal hands both of them back as they came in, because a landing has
//   no way to skip a cell an answer wrote.
AnswerWith<EditData, session::View> keep_both(AnswerWith<EditData, session::View> answer, const EditData &edit,
                                              const session::View &view, const std::string &why);
AnswerWith<EditData, session::View> keep_both(AnswerWith<EditData, session::View> answer, const EditData &edit,
                                              const session::View &view, const TextBuilder &why);

//   The face an answer type names: read off its own arguments, so a declaration has no second place to be wrong.
template <class AnswerType> struct writes_of;

template <> struct writes_of<Answer> {
    static constexpr Writes value{};
};

template <class... Written> struct writes_of<AnswerWith<Written...>> {
    static constexpr Writes value{carries<EditData, Written...>, carries<session::View, Written...>,
                                  carries<session::EditStack, Written...>};
};

static_assert(writes_of<Answer>::value.empty());
static_assert(writes_of<AnswerWith<session::View>>::value == Writes{false, true, false});
static_assert(writes_of<AnswerWith<EditData, session::EditStack>>::value == Writes{true, false, true});

enum class CallStatus {
    Ran,
    UnknownOperator,
    InvalidParams,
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

}
}
