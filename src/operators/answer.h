#pragma once

#include "io/data_sink.h"
#include "core/text_builder.h"
#include "session/edit_data.h"
#include "core/log_line.h"
#include "session/undo.h"
#include "session/view.h"
#include "session/landing.h"

#include <concepts>
#include <optional>
#include <span>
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

struct OperatorData {
    io::DataSink *sink = nullptr;

    OperatorData() = default;
    explicit OperatorData(io::DataSink &into) : sink(&into) {}

    bool writing() const { return sink != nullptr; }
    bool declaring() const { return sink != nullptr && sink->declaring(); }

    OperatorData nullable(bool present) const {
        if (declaring())
            return nullable();
        if (present)
            return *this;
        null();
        return {};
    }

    template <class Element> std::span<const Element> each(const std::vector<Element> &given) const {
        return io::elements(given, declaring());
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
    OperatorData nullable() const {
        if (sink != nullptr)
            sink->nullable();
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

using Error = std::optional<std::string>;

//   这里只有错误信息；返回值用 DataSink 取。
struct Verdict {
    Error error;

    void refuse(std::string why) { error = std::move(why); }
    void refuse(const TextBuilder &why) { error.emplace(why.value()); }
};

//   A call that wrote those cells and only those: the face is the template's arguments.
template <class... Written> struct VerdictWith : Verdict {
    static_assert(((std::same_as<Written, EditData> || std::same_as<Written, session::View> ||
                    std::same_as<Written, session::EditStack>) &&
                   ...));
    static_assert(sizeof...(Written) == carries<EditData, Written...> + carries<session::View, Written...> +
                                            carries<session::EditStack, Written...>);
    VerdictWith() = default;
    //   The cells a call lands on, built once where the answer is made: an answer that hands back a value it already
    //   has would otherwise default-construct a second one only to overwrite it.
    explicit VerdictWith(Written... written) : cells(std::move(written)...) {}

    std::tuple<Written...> cells;

    EditData &edit() { return cell_of<EditData>(cells); }
    session::View &view() { return cell_of<session::View>(cells); }
    session::EditStack &history() { return cell_of<session::EditStack>(cells); }
};

//   The answer a call that wrote nothing hands back: a landing has no way to skip a cell an answer wrote, so the only
//   value a refusal of an edit-data writer can carry is the one that stood when the call came in.
VerdictWith<EditData> keep_edit_data(VerdictWith<EditData> answer, const EditData &edit, const std::string &why);
VerdictWith<EditData> keep_edit_data(VerdictWith<EditData> answer, const EditData &edit, const TextBuilder &why);

//   The same for a call that writes two cells: a refusal hands both of them back as they came in, because a landing has
//   no way to skip a cell an answer wrote.
VerdictWith<EditData, session::View> keep_both(VerdictWith<EditData, session::View> answer, const EditData &edit,
                                               const session::View &view, const std::string &why);
VerdictWith<EditData, session::View> keep_both(VerdictWith<EditData, session::View> answer, const EditData &edit,
                                               const session::View &view, const TextBuilder &why);

//   The face an answer type names: read off its own arguments, so a declaration has no second place to be wrong.
template <class AnswerType> struct writes_of;

template <> struct writes_of<Verdict> {
    static constexpr Writes value{};
};

template <class... Written> struct writes_of<VerdictWith<Written...>> {
    static constexpr Writes value{carries<EditData, Written...>, carries<session::View, Written...>,
                                  carries<session::EditStack, Written...>};
};

static_assert(writes_of<Verdict>::value.empty());
static_assert(writes_of<VerdictWith<session::View>>::value == Writes{false, true, false});
static_assert(writes_of<VerdictWith<EditData, session::EditStack>>::value == Writes{true, false, true});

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

}
}
