#pragma once

#include "core/key_types.h"
#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/history_family.h"
#include "operators/state.h"
#include "session/landing.h"

#include <array>
#include <cstdint>
#include <functional>
#include <string>
#include <string_view>
#include <type_traits>
#include <utility>
#include <variant>
#include <vector>

namespace mmdm {
namespace operators {

enum class ParamType {
    Text,
    Texts,
    TextGroups,
    Integer,
    Number,
    Switch,
    Integers,
    Numbers,
    ChannelCurves,
    PoseGroups,
};

const char *param_type_name(ParamType type);

//   The two values a declaration that takes a switch spells beside it.
inline constexpr const char *kSwitchValues = "true,false";

struct Operator;

//   Every list a parameter declares is three or four numbers long and the declaration says which, so the value carries
//   at most four.
struct Numbers {
    std::array<double, 4> value{};
    std::uint8_t count = 0;
};

static_assert(sizeof(Numbers) == 40);
static_assert(std::is_trivially_copyable_v<Numbers>);

//   A channel map's value: the four numbers the call gave for each channel of the parameter's declared closed set, one
//   slot per channel in the order that set names them, and which of those slots it named. Six is the widest set a
//   parameter declares, so the value is a fixed field and a copied call still allocates nothing.
constexpr std::size_t kChannelCurvesAtMost = 6;
constexpr std::size_t kCurveNumbers = 4;

struct ChannelCurves {
    std::array<std::array<double, kCurveNumbers>, kChannelCurvesAtMost> value{};
    std::uint8_t given = 0;

    bool named(std::size_t slot) const { return slot < kChannelCurvesAtMost && (given & (1u << slot)) != 0; }
};

static_assert(std::is_trivially_copyable_v<ChannelCurves>);

//   One bone of a candidate pose: the bone it names and the x,y,z,w quaternion a key on it would carry, in the order the
//   key-writing operators take it. The name is a view into what the caller handed the boundary, so it lives exactly as
//   long as a text parameter's view does.
struct PoseTurn {
    std::string_view bone;
    double x = 0.0;
    double y = 0.0;
    double z = 0.0;
    double w = 0.0;
};

//   A pose parameter's value: the turns of every candidate laid out end to end, one bound per candidate, so a copied
//   call allocates nothing. A call may carry 32 candidates and 96 turns over all of them and is refused by name over
//   either.
constexpr std::size_t kPoseGroupsAtMost = 32;
constexpr std::size_t kPoseTurnsAtMost = 96;

struct PoseGroups {
    std::array<PoseTurn, kPoseTurnsAtMost> turns{};
    //   One row per candidate: one past that candidate's last turn in turns, so a candidate's turns are the run its own
    //   two bounds name.
    std::array<std::uint8_t, kPoseGroupsAtMost> ends{};
    std::uint8_t groups = 0;
    std::uint8_t count = 0;

    std::size_t begin_of(std::size_t group) const { return group == 0 || group >= groups ? 0 : ends[group - 1]; }
    std::size_t end_of(std::size_t group) const {
        if (group >= groups)
            return count;
        return ends[group];
    }
};

static_assert(std::is_trivially_copyable_v<PoseGroups>);

//   A text list's value: one view per entry the call gave, and how many it gave. 32 is the widest list a parameter
//   declares, so the value is a fixed field and a copied call still allocates nothing.
constexpr std::size_t kTextsAtMost = 32;

struct Texts {
    std::array<std::string_view, kTextsAtMost> value{};
    std::uint8_t count = 0;
};

static_assert(std::is_trivially_copyable_v<Texts>);

//   A group list's value: every group's names laid end to end, one bound per group, so what a group holds is the run its
//   own two bounds name. A call names at most eight groups of a hundred and twenty-eight names over all of them.
constexpr std::size_t kGroupsAtMost = 8;
constexpr std::size_t kGroupNamesAtMost = 128;

struct TextGroups {
    std::array<std::string_view, kGroupNamesAtMost> names{};
    std::array<std::uint8_t, kGroupsAtMost> ends{};
    std::uint8_t groups = 0;
    std::uint8_t count = 0;

    std::size_t begin_of(std::size_t group) const { return group == 0 || group >= groups ? 0 : ends[group - 1]; }
    std::size_t end_of(std::size_t group) const { return group >= groups ? count : ends[group]; }
};

static_assert(std::is_trivially_copyable_v<TextGroups>);

//   One parameter's value, in the alternative its declaration names: monostate is "not given". Text is a view into what
//   the caller handed the boundary, so it is valid only while the call runs, and for the synchronous listener event the
//   door says inside that call; a reader that keeps it past the call copies it into a std::string.
using ParamValue = std::variant<std::monostate, std::string_view, long long, double, bool, Numbers, ChannelCurves,
                                Texts, TextGroups, PoseGroups>;

//   What one call gave one parameter: the name it was resolved to (a view into the operator's own declaration, which
//   lives for the process) and the value the declaration says it is.
struct GivenParam {
    std::string_view name;
    ParamValue value;
};

//   The table's widest declaration is nine parameters, and a call cannot carry more than this: a declaration that
//   outgrows it is refused when it registers, not at the door.
inline constexpr std::uint8_t kParamsAtMost = 12;

//   One call's parameters: no key is owned here (a name is a view, and a text value is a view), so a copy of this
//   allocates nothing and copies no text. An entry the call never filled is never read either, so the twelve are left
//   unset: zeroing them is the one fixed cost a call pays whatever alternative it carries, and it outweighs them all.
struct Params {
    std::array<GivenParam, kParamsAtMost> entries;
    std::uint8_t count = 0;
};

static_assert(std::is_trivially_copyable_v<ParamValue>,
              "every alternative is trivial, so a copied call is a copy of plain bytes");
static_assert(std::is_trivially_copyable_v<Params>);

//   The numbers a list parameter carries, as the call gave them: a view into that value, valid while the call's
//   parameters are. A number the call did not give reads as zero, the way every missing parameter does.
struct NumbersView {
    const double *value = nullptr;
    std::uint8_t count = 0;

    std::size_t size() const { return count; }
    bool empty() const { return count == 0; }
    double operator[](std::size_t at) const { return at < count ? value[at] : 0.0; }
};

//   The entries a text list parameter carries, as the call gave them: a view into that value, valid while the call's
//   parameters are. A list the call did not give is empty.
struct TextsView {
    const std::string_view *value = nullptr;
    std::uint8_t count = 0;

    std::size_t size() const { return count; }
    bool empty() const { return count == 0; }
    std::string_view operator[](std::size_t at) const { return at < count ? value[at] : std::string_view(); }
};

std::string_view param_text(const Params &params, std::string_view param_name);
TextsView param_texts(const Params &params, std::string_view param_name);
//   The groups a call gave, or nullptr when it named no such parameter: leaving the parameter out and naming an empty
//   list are one value, so both read as no groups at all.
const TextGroups *param_text_groups(const Params &params, std::string_view param_name);
long long param_integer(const Params &params, std::string_view param_name);
double param_number(const Params &params, std::string_view param_name);
bool param_switch(const Params &params, std::string_view param_name);
NumbersView param_numbers(const Params &params, std::string_view param_name);
//   The channel map a call gave, or nullptr when it named no such parameter. What one slot's channel is lives in the
//   declaration's values cell, which names the whole closed set in slot order.
const ChannelCurves *param_curves(const Params &params, std::string_view param_name);
//   The candidate poses a call gave, or nullptr when it named no such parameter: leaving the parameter out and naming an
//   empty list are one value, so both read as no candidates at all.
const PoseGroups *param_pose_groups(const Params &params, std::string_view param_name);
bool param_named(const Params &params, std::string_view param_name);

//   The kind of value a caller has in hand before the boundary converts it (a script's value, say): only the kind the
//   declared type takes is carried, and any other is refused by name instead of being stringified into the parameter.
enum class NativeValueKind {
    Text,
    ReservedNone,
    WholeNumber,
    Number,
    Switch,
    NumberList,
    TextList,
    TextGroups,
    ChannelMap,
    PoseMaps,
    Other
};

std::string native_kind_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                                NativeValueKind kind, const std::string &what);

//   A list whose length is not the one its declaration names: the arity lives in the declaration, and this is the one
//   sentence a call that breaks it is refused with.
std::string numbers_problem(const std::string &operator_name, const std::string &param_name, std::uint8_t wanted,
                            std::uint8_t got);

//   The declaration a name stands for: the one source every front fills a call against, and the reason a Params never
//   spells a name of its own. A name the table does not carry answers an empty declaration, so what it fills is refused
//   by the door as the unknown operator it is.
const Operator &operator_named(std::string_view name);

//   The one way a front fills a call: the name is resolved against the declaration (so the key is the declaration's own
//   name and outlives nothing), and the value is stored as the alternative the declaration names. A name the declaration
//   does not carry is not carried, and neither is a value whose kind it does not take.
void put_param(Params &params, const Operator &op, std::string_view param_name, std::string_view value);
void put_param(Params &params, const Operator &op, std::string_view param_name, const char *value);
void put_param(Params &params, const Operator &op, std::string_view param_name, const std::string &value);
//   A text is a view, so the text it names has to outlive the call: a temporary is refused here, at the point that
//   wrote it, instead of dangling into the operator.
void put_param(Params &params, const Operator &op, std::string_view param_name, std::string &&value) = delete;
void put_param(Params &params, std::string_view operator_name, std::string_view param_name,
               std::string &&value) = delete;
void put_param(Params &params, const Operator &op, std::string_view param_name, long long value);
void put_param(Params &params, const Operator &op, std::string_view param_name, int value);
void put_param(Params &params, const Operator &op, std::string_view param_name, double value);
void put_param(Params &params, const Operator &op, std::string_view param_name, bool value);
void put_param(Params &params, const Operator &op, std::string_view param_name, const Numbers &value);
void put_param(Params &params, const Operator &op, std::string_view param_name, const Texts &value);
void put_param(Params &params, const Operator &op, std::string_view param_name, const TextGroups &value);
void put_param(Params &params, const Operator &op, std::string_view param_name, const ChannelCurves &value);
void put_param(Params &params, const Operator &op, std::string_view param_name, const PoseGroups &value);

//   The same fill for a front that knows the call by its name: the declaration is resolved here, and a name the table
//   does not carry fills nothing, so the door refuses the unknown call it always refused.
template <class Value>
void put_param(Params &params, std::string_view operator_name, std::string_view param_name, const Value &value) {
    put_param(params, operator_named(operator_name), param_name, value);
}

struct OperatorParam {
    OperatorParam(std::string param_name, bool param_required, std::string param_help, std::string param_values,
                  ParamType param_type, std::uint8_t param_count = 0)
        : name(std::move(param_name)), required(param_required), help(std::move(param_help)),
          values(std::move(param_values)), type(param_type), count(param_count) {}

    std::string name;
    bool required = false;
    std::string help;
    std::string values;
    ParamType type;
    //   How many numbers a list parameter is; 0 for every other type.
    std::uint8_t count = 0;
};

//   One comma separated declaration read as its own entries: every cell that names a closed set is written this way, and
//   this is the one reading of it - the parameter table, the published document and the fronts that fill a call against
//   it all count the same entries in the same order.
std::vector<std::string> split_csv(const std::string &declared);

enum class OperatorVisibility { Visible, Internal };

struct OperatorDeclaration {
    Writes writes;
    OperatorVisibility visibility = OperatorVisibility::Visible;
};

//   The two forms a call may take: a pure implementation reads the three values, an impure one is handed the state it
//   may write beside them. Which one it has is decided by its own signature, so neither is ever written by hand.
struct A_pure_form {};
struct An_impure_form {};
struct A_data_form {};
struct A_data_state_form {};

template <class Implementation>
auto call_form(int)
    -> decltype(std::declval<Implementation &>()(std::declval<const Params &>(), std::declval<OperatorData>(),
                                                 std::declval<const EditData &>(),
                                                 std::declval<const session::View &>(),
                                                 std::declval<const session::EditStack &>(), std::declval<State &>()),
                A_data_state_form{});

template <class Implementation>
auto call_form(long)
    -> decltype(std::declval<Implementation &>()(std::declval<const Params &>(), std::declval<OperatorData>(),
                                                 std::declval<const EditData &>(),
                                                 std::declval<const session::View &>(),
                                                 std::declval<const session::EditStack &>()),
                A_data_form{});

template <class Implementation>
auto call_form(char)
    -> decltype(std::declval<Implementation &>()(std::declval<const Params &>(), std::declval<const EditData &>(),
                                                 std::declval<const session::View &>(),
                                                 std::declval<const session::EditStack &>(), std::declval<State &>()),
                An_impure_form{});

template <class Implementation>
auto call_form(...)
    -> decltype(std::declval<Implementation &>()(std::declval<const Params &>(), std::declval<const EditData &>(),
                                                 std::declval<const session::View &>(),
                                                 std::declval<const session::EditStack &>()),
                A_pure_form{});

template <class Implementation, class Form = decltype(call_form<Implementation>(0))> struct answer_of;

template <class Implementation> struct answer_of<Implementation, A_pure_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<const EditData &>(), std::declval<const session::View &>(),
        std::declval<const session::EditStack &>()));
    static constexpr bool touches_state = false;
    static constexpr bool touches_data = false;
};

template <class Implementation> struct answer_of<Implementation, An_impure_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<const EditData &>(), std::declval<const session::View &>(),
        std::declval<const session::EditStack &>(), std::declval<State &>()));
    static constexpr bool touches_state = true;
    static constexpr bool touches_data = false;
};

template <class Implementation> struct answer_of<Implementation, A_data_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<OperatorData>(), std::declval<const EditData &>(),
        std::declval<const session::View &>(), std::declval<const session::EditStack &>()));
    static constexpr bool touches_state = false;
    static constexpr bool touches_data = true;
};

template <class Implementation> struct answer_of<Implementation, A_data_state_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<OperatorData>(), std::declval<const EditData &>(),
        std::declval<const session::View &>(), std::declval<const session::EditStack &>(), std::declval<State &>()));
    static constexpr bool touches_state = true;
    static constexpr bool touches_data = true;
};

template <class Implementation>
constexpr Writes writes_of_implementation = writes_of<typename answer_of<Implementation>::type>::value;

template <class Implementation>
constexpr bool touches_state_of_implementation = answer_of<Implementation>::touches_state;

template <class Implementation> constexpr bool touches_data_of_implementation = answer_of<Implementation>::touches_data;

//   The cells of an answer are landed where they belong, on the session the call came in on, and what is left is the
//   half of that answer which is not cells. Which cells there were is gone from here on: the type stops at this one.
template <class AnswerType> AnswerCommon landed_answer(AnswerType answer, session::Session &onto) {
    session::land(onto, std::move(answer));
    return std::move(static_cast<AnswerCommon &>(answer));
}

//   One operator: the parameters it declares, the rules and the pre-refusal that run before any implementation, and
//   the one implementation the door runs. What it writes is never written here by hand.
struct Operator {
    Operator(std::string op_name, OperatorVisibility visibility)
        : name(std::move(op_name)), declaration{Writes{}, visibility} {}

    //   The ordinary door: a face that writes the edit history is refused here by a static assertion, so a fourth
    //   writer cannot enter the table by accident.
    template <class Implementation> void set_implementation(Implementation implementation) {
        static_assert(!writes_of_implementation<Implementation>.history,
                      "a face that writes the edit history enters through set_history_implementation");
        install_implementation(std::move(implementation));
    }

    //   The one door a history-writing face may enter by. The key has a private constructor and the history family's
    //   hook is its only friend, so the three calls that family registers are the only ones that can come this way.
    template <class Implementation> void set_history_implementation(HistoryWriterKey, Implementation implementation) {
        static_assert(writes_of_implementation<Implementation>.history,
                      "this door is for the three calls that write the edit history");
        install_implementation(std::move(implementation));
    }

    bool has_an_implementation() const { return static_cast<bool>(implementation_); }

    std::string name;
    std::string summary;
    std::vector<OperatorParam> params;
    //   The shape of this answer's data, written by the answer's own code into a sink that keeps the names and the kinds
    //   and emits nothing: what a caller is told the answer carries and what the answer carries are one code path.
    std::function<void(io::DataSink &)> declares_data;

    OperatorDeclaration declaration;

    std::function<std::string(const Params &)> rules_of_call;
    //   The pre-refusal of one call: it runs before the implementation and reads what that call reads, so it has no
    //   way to write anything.
    std::function<std::string(const Params &, const EditData &, const session::View &, const session::EditStack &)>
        refuses;

  private:
    //   The door is the only caller an implementation has.
    friend class OperatorDoor;

    template <class Implementation> void install_implementation(Implementation implementation) {
        declaration.writes = writes_of_implementation<Implementation>;
        implementation_ = [run = std::move(implementation)](const Params &params, session::Session &onto, State &state,
                                                            OperatorData data) {
            if constexpr (touches_data_of_implementation<Implementation>) {
                if constexpr (touches_state_of_implementation<Implementation>)
                    return landed_answer(run(params, data, onto.edit(), onto.view(), onto.history(), state), onto);
                else
                    return landed_answer(run(params, data, onto.edit(), onto.view(), onto.history()), onto);
            } else {
                if constexpr (touches_state_of_implementation<Implementation>)
                    return landed_answer(run(params, onto.edit(), onto.view(), onto.history(), state), onto);
                else
                    return landed_answer(run(params, onto.edit(), onto.view(), onto.history()), onto);
            }
        };
    }

    std::function<AnswerCommon(const Params &, session::Session &, State &, OperatorData)> implementation_;
};

std::string validate_params(const Operator &op, const Params &params);

}
}
