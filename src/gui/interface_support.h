#pragma once

#include "core/viewport_site.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"

#include <string>
#include <utility>
#include <vector>

class QWidget;

namespace mmdm {
namespace gui {

class MainWindow;

//   One call of this layer: the name, the parameters it declares, and the one implementation the door runs. What it
//   writes is read off the implementation, so a face here is never written by hand.
template <class Implementation>
operators::Operator a_call(const char *name, std::string summary, std::vector<operators::OperatorParam> params,
                           Implementation implementation) {
    operators::Operator op{name, operators::OperatorVisibility::Internal};
    op.summary = std::move(summary);
    op.set_the_implementation(std::move(implementation));
    op.params = std::move(params);
    return op;
}

//   The same call with the data cell of its answer declared beside the parameters it takes: one expression registers the
//   name, the sentence, the parameters, the shape of the answer's data and the implementation, so the shape has no
//   second place to be written.
template <class Implementation>
operators::Operator a_call_with_data(const char *name, std::string summary,
                                     std::vector<operators::OperatorParam> params, operators::AnswerData data,
                                     Implementation implementation) {
    operators::Operator op = a_call(name, std::move(summary), std::move(params), std::move(implementation));
    op.answer_data = std::move(data);
    return op;
}

//   The three calls of this layer a reader of the table may find by looking for what it can do rather than by knowing
//   the name: the window itself, the shot, and the language. These three carry the one sentence that reader reads, so
//   the sentence is an argument here and not something the doc of the table would have to invent.
template <class Implementation>
operators::Operator a_visible_call(const char *name, std::vector<operators::OperatorParam> params, std::string summary,
                                   Implementation implementation) {
    operators::Operator op = a_call(name, std::move(summary), std::move(params), std::move(implementation));
    op.declaration.visibility = operators::OperatorVisibility::Visible;
    return op;
}

//   The same for one of those three, whose answer carries data as well.
template <class Implementation>
operators::Operator a_visible_call_with_data(const char *name, std::vector<operators::OperatorParam> params,
                                             std::string summary, operators::AnswerData data,
                                             Implementation implementation) {
    operators::Operator op = a_visible_call(name, std::move(params), std::move(summary), std::move(implementation));
    op.answer_data = std::move(data);
    return op;
}

operators::Answer a_reading(const std::string &text);
operators::Answer a_refusal(const std::string &why);
operators::AnswerWith<session::View> a_view_write(const session::View &view, const std::string &text);
operators::AnswerWith<session::View> a_view_refusal(const session::View &view, const std::string &why);
operators::AnswerWith<EditData, session::View> a_both_write(const EditData &edit, const session::View &view,
                                                            const std::string &text);
operators::AnswerWith<EditData, session::View> a_both_refusal(const EditData &edit, const session::View &view,
                                                              const std::string &why);

//   The window this call reads. A run with no window (a call made before one is built) has nothing to read, and the
//   sentence says so instead of a reading that would be about nothing.
MainWindow *the_window_or_nothing(const std::string &name, operators::AnswerCommon &answer);

//   The pixel pair this layer's calls stand on: the viewport widget's own, because the widget that draws is the one
//   thing that knows how big it is. A run whose window has no viewport widget has none, and the sentence says so.
ViewportSite the_canvas_of_the_window(std::string *refusal);

std::string a_widget_cell(const QWidget &widget);
//   The value a reading spelled for one cell, quoted exactly as the reading quoted it: this layer copies a cell out of
//   an answer instead of keeping a second copy of what that answer means.
std::string reading_value_cell(const std::string &text, const char *name);
std::string a_quoted(const std::string &text);
std::string an_integer(long long value);

//   The four families the interface layer answers for. Each registration hook is one line in the table's installer.
void register_the_window_calls();
void register_the_structure_calls();
void register_the_time_calls();
void register_the_viewport_calls();

}
}
