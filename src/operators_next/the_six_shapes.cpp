#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/the_answer.h"

namespace mmdm {
namespace operators {

namespace {

AnswerNothing a_stand_in_that_writes_nothing(const Params &, const EditData &, const session::View &,
                                             const session::EditStack &, DerivedStore &) {
    return AnswerNothing{};
}

AnswerTheView a_stand_in_that_writes_the_view(const Params &, const EditData &, const session::View &view,
                                              const session::EditStack &, DerivedStore &) {
    AnswerTheView answer;
    answer.written.view = view;
    return answer;
}

AnswerTheEdit a_stand_in_that_writes_the_edit(const Params &, const EditData &edit, const session::View &,
                                              const session::EditStack &, DerivedStore &) {
    AnswerTheEdit answer;
    answer.written.edit = edit;
    return answer;
}

AnswerTheBoth a_stand_in_that_writes_the_both(const Params &, const EditData &edit, const session::View &view,
                                              const session::EditStack &, DerivedStore &) {
    AnswerTheBoth answer;
    answer.written.edit = edit;
    answer.written.view = view;
    return answer;
}

AnswerTheHistory a_stand_in_that_writes_the_history(const Params &, const EditData &, const session::View &,
                                                    const session::EditStack &history, DerivedStore &) {
    AnswerTheHistory answer;
    answer.written.history = history;
    return answer;
}

AnswerTheBothAndTheHistory a_stand_in_that_writes_the_both_and_the_history(const Params &, const EditData &edit,
                                                                           const session::View &,
                                                                           const session::EditStack &history,
                                                                           DerivedStore &) {
    AnswerTheBothAndTheHistory answer;
    answer.written.edit = edit;
    answer.written.history = history;
    return answer;
}

}

//   The face is read off the implementation, never written in a declaration: these lines are what proves it.
static_assert(writes_of_the_implementation<decltype(&a_stand_in_that_writes_nothing)>.empty());
static_assert(writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_view)>.view &&
              !writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_view)>.document &&
              !writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_view)>.history);
static_assert(writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_edit)>.document &&
              !writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_edit)>.view);
static_assert(writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_both)>.document &&
              writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_both)>.view &&
              !writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_both)>.history);
static_assert(writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_history)>.history &&
              !writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_history)>.document &&
              !writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_history)>.view);
static_assert(writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_both_and_the_history)>.document &&
              writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_both_and_the_history)>.history &&
              !writes_of_the_implementation<decltype(&a_stand_in_that_writes_the_both_and_the_history)>.view);

//   Six stand-ins registered the way a real operator is: the deduction and the erasure are compiled for every shape,
//   so the layer stands before the first implementation is written.
void register_the_stand_ins() {
    Operator nothing("a_stand_in_that_writes_nothing", OperatorVisibility::Internal);
    nothing.set_the_implementation(a_stand_in_that_writes_nothing);
    add_operator(nothing);

    Operator the_view("a_stand_in_that_writes_the_view", OperatorVisibility::Internal);
    the_view.set_the_implementation(a_stand_in_that_writes_the_view);
    add_operator(the_view);

    Operator the_edit("a_stand_in_that_writes_the_edit", OperatorVisibility::Internal);
    the_edit.set_the_implementation(a_stand_in_that_writes_the_edit);
    add_operator(the_edit);

    Operator the_both("a_stand_in_that_writes_the_both", OperatorVisibility::Internal);
    the_both.set_the_implementation(a_stand_in_that_writes_the_both);
    add_operator(the_both);

    Operator the_history("a_stand_in_that_writes_the_history", OperatorVisibility::Internal);
    the_history.set_the_implementation(a_stand_in_that_writes_the_history);
    add_operator(the_history);

    Operator the_both_and_the_history("a_stand_in_that_writes_the_both_and_the_history", OperatorVisibility::Internal);
    the_both_and_the_history.set_the_implementation(a_stand_in_that_writes_the_both_and_the_history);
    add_operator(the_both_and_the_history);
}

}
}
