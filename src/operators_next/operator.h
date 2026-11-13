#pragma once

#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/history_family.h"
#include "operators_next/state.h"
#include "session_next/landing.h"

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

std::string param_text(const Params &params, const std::string &param_name);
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

struct OperatorDeclaration {
    Writes writes;
    OperatorVisibility visibility = OperatorVisibility::Visible;
};

//   The two forms a call may take: a pure implementation reads the three values, an impure one is handed the state it
//   may write beside them. Which one it has is decided by its own signature, so neither is ever written by hand.
struct A_pure_form {};
struct An_impure_form {};

template <class Implementation>
auto the_call_form(int)
    -> decltype(std::declval<Implementation &>()(std::declval<const Params &>(), std::declval<const EditData &>(),
                                                 std::declval<const session::View &>(),
                                                 std::declval<const session::EditStack &>()),
                A_pure_form{});

template <class Implementation>
auto the_call_form(long)
    -> decltype(std::declval<Implementation &>()(std::declval<const Params &>(), std::declval<const EditData &>(),
                                                 std::declval<const session::View &>(),
                                                 std::declval<const session::EditStack &>(), std::declval<State &>()),
                An_impure_form{});

template <class Implementation, class Form = decltype(the_call_form<Implementation>(0))> struct the_answer_of;

template <class Implementation> struct the_answer_of<Implementation, A_pure_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<const EditData &>(), std::declval<const session::View &>(),
        std::declval<const session::EditStack &>()));
    static constexpr bool touches_the_state = false;
};

template <class Implementation> struct the_answer_of<Implementation, An_impure_form> {
    using type = decltype(std::declval<Implementation &>()(
        std::declval<const Params &>(), std::declval<const EditData &>(), std::declval<const session::View &>(),
        std::declval<const session::EditStack &>(), std::declval<State &>()));
    static constexpr bool touches_the_state = true;
};

template <class Implementation>
constexpr Writes writes_of_the_implementation = writes_of<typename the_answer_of<Implementation>::type>::value;

template <class Implementation>
constexpr bool touches_the_state_of_the_implementation = the_answer_of<Implementation>::touches_the_state;

//   What one implementation hands the door: the session its answer landed on, and the half of that answer which is not
//   cells. Which cells there were is gone from here on: the type of the answer stops at this pair.
struct LandedAnswer {
    session::Session the_session;
    AnswerCommon answer;
};

template <class AnswerType> LandedAnswer the_landed_answer(AnswerType answer, session::Session &&onto) {
    session::Session landed = session::land(std::move(onto), std::move(answer));
    return LandedAnswer{std::move(landed), std::move(static_cast<AnswerCommon &>(answer))};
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
        implementation_ = [run = std::move(the_implementation)](const Params &params, session::Session &&onto,
                                                                State &state) {
            if constexpr (touches_the_state_of_the_implementation<Implementation>)
                return the_landed_answer(run(params, onto.edit(), onto.view(), onto.history(), state), std::move(onto));
            else
                return the_landed_answer(run(params, onto.edit(), onto.view(), onto.history()), std::move(onto));
        };
    }

    std::function<LandedAnswer(const Params &, session::Session &&, State &)> implementation_;
};

std::string validate_params(const Operator &op, const Params &params);

}
}
