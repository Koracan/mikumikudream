#pragma once

#include "operators/answer.h"
#include "operators/derived_store.h"
#include "operators/history_family.h"
#include "operators/state.h"
#include "session/landing.h"

#include <functional>
#include <map>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

using Params = std::map<std::string, std::string>;

enum class ParamType {
    Text,
    Integer,
    Number,
    Switch,
    Integers,
    Numbers,
};

const char *param_type_name(ParamType type);

std::string param_text_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                               const std::string &value);

//   The kind of value a caller has in hand before it spells one (a script's value, say): a str is already the canonical
//   text of a parameter, and every other kind has to be one the declared type takes, or the call is refused by name
//   instead of being stringified into the parameter.
enum class NativeValueKind { Text, ReservedNone, WholeNumber, Number, Switch, NumberList, Other };

std::string native_kind_problem(const std::string &operator_name, const std::string &param_name, ParamType type,
                                NativeValueKind kind, const std::string &what);

const std::string &param_text(const Params &params, const std::string &param_name);
std::string param_integer(const Params &params, const std::string &operator_name, const std::string &param_name,
                          int *out);
std::string param_number(const Params &params, const std::string &operator_name, const std::string &param_name,
                         double *out);
bool param_named(const Params &params, const std::string &param_name);

struct OperatorParam {
    OperatorParam(std::string param_name, bool param_required, std::string param_help, std::string param_values,
                  ParamType param_type, bool param_repeatable = false)
        : name(std::move(param_name)), required(param_required), help(std::move(param_help)),
          values(std::move(param_values)), type(param_type), repeatable(param_repeatable) {}

    std::string name;
    bool required = false;
    std::string help;
    std::string values;
    ParamType type;
    bool repeatable = false;
};

enum class OperatorVisibility { Visible, Internal };

//   The kind of value one field of an answer's data cell carries. The set is closed so that a reader has one small
//   vocabulary to read, and a shape the six cannot say is not this cell's shape.
enum class DataType {
    Integer,
    Number,
    Boolean,
    Text,
    List,
    Object,
};

const char *data_type_name(DataType type);

//   One key of the data cell of an answer, at any depth: the name it is written under, the kind of value it carries,
//   whether an answer of this operator may leave it out, the fields inside it (an object's own keys, or the fields of
//   the object each element of a list carries), and the one sentence a reader needs when the name does not say it.
struct DataField {
    const char *name;
    DataType type;
    bool optional = false;
    std::vector<DataField> fields;
    const char *help = "";
};

//   What the data cell of this operator's answer carries: one sentence saying what the reading is for, and every key
//   it writes at every depth. An operator whose answer carries no data cell declares no field.
struct AnswerData {
    const char *purpose = "";
    std::vector<DataField> fields;
    //   Said only by an answer whose data cell is not this layer's own shape at all: the object is one a call was
    //   handed back (a line of a script, whose own text this layer only carries), so no key of it can be declared or
    //   reconciled, and the reason says so where the fields would stand.
    const char *shapeless = "";
    //   Said only by an answer whose kinds of value are not one shape: the keys are still declared and still checked,
    //   and the kinds under them are not, because one key really is written as two kinds. The reason lives here so a
    //   reader of the declaration reads it instead of an exception list kept somewhere else.
    const char *one_key_two_kinds = "";
};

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

template <class Implementation, class Form = decltype(call_form<Implementation>(0))> struct the_answer_of;

template <class Implementation> struct the_answer_of<Implementation, A_pure_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<const EditData &>(), std::declval<const session::View &>(),
        std::declval<const session::EditStack &>()));
    static constexpr bool touches_the_state = false;
    static constexpr bool touches_the_data = false;
};

template <class Implementation> struct the_answer_of<Implementation, An_impure_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<const EditData &>(), std::declval<const session::View &>(),
        std::declval<const session::EditStack &>(), std::declval<State &>()));
    static constexpr bool touches_the_state = true;
    static constexpr bool touches_the_data = false;
};

template <class Implementation> struct the_answer_of<Implementation, A_data_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<OperatorData>(), std::declval<const EditData &>(),
        std::declval<const session::View &>(), std::declval<const session::EditStack &>()));
    static constexpr bool touches_the_state = false;
    static constexpr bool touches_the_data = true;
};

template <class Implementation> struct the_answer_of<Implementation, A_data_state_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<OperatorData>(), std::declval<const EditData &>(),
        std::declval<const session::View &>(), std::declval<const session::EditStack &>(), std::declval<State &>()));
    static constexpr bool touches_the_state = true;
    static constexpr bool touches_the_data = true;
};

template <class Implementation>
constexpr Writes writes_of_the_implementation = writes_of<typename the_answer_of<Implementation>::type>::value;

template <class Implementation>
constexpr bool touches_the_state_of_the_implementation = the_answer_of<Implementation>::touches_the_state;

template <class Implementation>
constexpr bool touches_the_data_of_the_implementation = the_answer_of<Implementation>::touches_the_data;

//   The cells of an answer are landed where they belong, on the session the call came in on, and what is left is the
//   half of that answer which is not cells. Which cells there were is gone from here on: the type stops at this one.
template <class AnswerType> AnswerCommon landed_answer(AnswerType answer, session::Session &onto) {
    session::land(onto, std::move(answer));
    return std::move(static_cast<AnswerCommon &>(answer));
}

//   One operator: the parameters it declares, the rules and the pre-refusal that run before any implementation, and
//   the one implementation the door runs. What it writes is never written here by hand.
struct Operator {
    Operator(std::string op_name, OperatorVisibility the_visibility)
        : name(std::move(op_name)), declaration{Writes{}, the_visibility} {}

    //   The ordinary door: a face that writes the edit history is refused here by a static assertion, so a fourth
    //   writer cannot enter the table by accident.
    template <class Implementation> void set_the_implementation(Implementation the_implementation) {
        static_assert(!writes_of_the_implementation<Implementation>.history,
                      "a face that writes the edit history enters through set_the_history_implementation");
        install_the_implementation(std::move(the_implementation));
    }

    //   The one door a history-writing face may enter by. The key has a private constructor and the history family's
    //   hook is its only friend, so the three calls that family registers are the only ones that can come this way.
    template <class Implementation>
    void set_the_history_implementation(HistoryWriterKey, Implementation the_implementation) {
        static_assert(writes_of_the_implementation<Implementation>.history,
                      "this door is for the three calls that write the edit history");
        install_the_implementation(std::move(the_implementation));
    }

    bool has_an_implementation() const { return static_cast<bool>(implementation_); }

    std::string name;
    std::string summary;
    std::vector<OperatorParam> params;
    //   The declaration of the data cell of this operator's answer, filled in beside the parameters it takes: an
    //   operator whose answer carries no data cell leaves both of them empty.
    AnswerData answer_data;
    //   The shape of this answer's data, written by the answer's own code into a sink that keeps the names and the kinds
    //   and emits nothing: what a caller is told the answer carries and what the answer carries are one code path.
    std::function<void(io::DataSink &)> declares_the_data;

    OperatorDeclaration declaration;

    std::function<std::string(const Params &)> rules_of_the_call;
    //   The pre-refusal of one call: it runs before the implementation and reads what that call reads, so it has no
    //   way to write anything.
    std::function<std::string(const Params &, const EditData &, const session::View &, const session::EditStack &)>
        refuses;

  private:
    //   The door is the only caller an implementation has.
    friend class OperatorDoor;

    template <class Implementation> void install_the_implementation(Implementation the_implementation) {
        declaration.writes = writes_of_the_implementation<Implementation>;
        implementation_ = [run = std::move(the_implementation)](const Params &params, session::Session &onto,
                                                                State &state, OperatorData data) {
            if constexpr (touches_the_data_of_the_implementation<Implementation>) {
                if constexpr (touches_the_state_of_the_implementation<Implementation>)
                    return landed_answer(run(params, data, onto.edit(), onto.view(), onto.history(), state), onto);
                else
                    return landed_answer(run(params, data, onto.edit(), onto.view(), onto.history()), onto);
            } else {
                if constexpr (touches_the_state_of_the_implementation<Implementation>)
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
