#pragma once

#include "core/viewport_site.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "report/manifest.h"
#include "session/view.h"

#include <string>
#include <utility>
#include <vector>

class QQuickItem;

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
    op.set_implementation(std::move(implementation));
    op.params = std::move(params);
    return op;
}

//   The same call with the data cell of its answer declared by the answer's own writer: the declaration runs the
//   writer that spells the answer, so what --api-json publishes and what a call writes cannot drift apart.
template <class Declaration, class Implementation>
operators::Operator a_call_with_data(const char *name, std::string summary,
                                     std::vector<operators::OperatorParam> params, Declaration declares_data,
                                     Implementation implementation) {
    operators::Operator op = a_call(name, std::move(summary), std::move(params), std::move(implementation));
    op.declares_data = std::move(declares_data);
    return op;
}

//   The three calls of this layer a reader of the table may find by looking for what it can do rather than by knowing
//   the name: the window itself, the shot, and the language.
template <class Implementation>
operators::Operator a_visible_call(const char *name, std::vector<operators::OperatorParam> params, std::string summary,
                                   Implementation implementation) {
    operators::Operator op = a_call(name, std::move(summary), std::move(params), std::move(implementation));
    op.declaration.visibility = operators::OperatorVisibility::Visible;
    return op;
}

template <class Declaration, class Implementation>
operators::Operator a_visible_call_with_data(const char *name, std::vector<operators::OperatorParam> params,
                                             std::string summary, Declaration declares_data,
                                             Implementation implementation) {
    operators::Operator op = a_visible_call(name, std::move(params), std::move(summary), std::move(implementation));
    op.declares_data = std::move(declares_data);
    return op;
}

//   The view a call hands back untouched: a call of this layer that moves a panel or a dock writes no cell of the view
//   it stood on, and the answer still carries that view so a landing has it.
operators::AnswerWith<session::View> a_view_write(const session::View &view);
//   The two-argument spelling the other surfaces of this layer still call; the sentence it takes is not written.
operators::AnswerWith<session::View> a_view_write(const session::View &view, const std::string &);
operators::AnswerWith<session::View> a_view_refusal(const session::View &view, const std::string &why);

//   The window this call reads. A run with no window (a call made before one is built) has nothing to read, and the
//   refusal says so instead of an answer that would be about nothing.
MainWindow *window_or_nothing(const std::string &name, operators::AnswerCommon &answer);

//   The pixel pair this layer's calls stand on: the viewport item's own, because the item that draws is the one thing
//   that knows how big it is. A run whose window has no viewport has none, and the refusal says so.
ViewportSite canvas_of_window(std::string *refusal);

//   The six panel cells, written where the caller stands: the switches reading writes them at the top of its data and a
//   dock's close writes the pair of them under 'before' and 'after', so the six names have one writer.
void write_panel_switches(operators::OperatorData &data, const session::AppViewFlags &panels);

//   One file this call left on disk: what it is for, where it stands, how many bytes and which digest. The entry is the
//   manifest's own, so a reader compares an answer with a manifest without converting anything.
void write_output(operators::OperatorData &data, const ManifestEntry &file);
void write_outputs(operators::OperatorData &data, const std::vector<ManifestEntry> &files);
//   One PNG this window left on disk, and the pair of pixels the picture it holds is.
void write_picture_file_data(operators::OperatorData &data, const ManifestEntry &file, long long width,
                             long long height);

std::string a_quoted(const std::string &text);
std::string an_integer(long long value);

//   The scene lays its columns out on the polish step of a frame, so an item read before that step answers with the
//   geometry it had while its subtree was still hidden: these walk a subtree and the chain above it first.
void polish_a_tree(QQuickItem *item);
void polish_the_chain_above(QQuickItem *item);

//   One hook per window surface: the calls a surface adds are registered by the file that owns that surface.
void register_window_calls();
void register_structure_calls();
void register_time_calls();
void register_viewport_calls();

}
}
