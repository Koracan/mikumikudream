import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;

#include "gui/structure_view.h"

#include "gui/window.h"

#include "gui/variant_sink.h"
import mmdm.operators;

#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::OperatorData;

void write_a_list_of_names(OperatorData &data, const std::vector<std::string> &values) {
    data.begin_array();
    for (const std::string &one : values)
        data.text(one);
    data.end_array();
}

void write_a_rect(OperatorData &data, const QRect &rect) {
    data.begin_object();
    data.key("x").integer(rect.x());
    data.key("y").integer(rect.y());
    data.key("width").integer(rect.width());
    data.key("height").integer(rect.height());
    data.end_object();
}

void write_structure_view_data(OperatorData &data, const StructureView::LiveReading &reading, bool has_window,
                               long long top_level) {
    data.key("has_window").truth(has_window);
    data.key("rows").integer(reading.rows);
    data.key("top_level").integer(top_level);
    data.key("visible_rows").integer(reading.visible_rows);
    data.key("identities");
    write_a_list_of_names(data, reading.identities);
    data.key("folded");
    write_a_list_of_names(data, reading.folded);
    data.key("has_current").truth(reading.has_current);
    data.key("current").text(reading.current);
    data.key("marked");
    write_a_list_of_names(data, reading.marked);
    data.key("painted_rows").integer(static_cast<long long>(reading.painted_rows));
    data.key("painted_identities");
    write_a_list_of_names(data, reading.painted_identities);
    data.key("main_rows").integer(static_cast<long long>(reading.main_rows));
    data.key("main_identity").text(reading.main_identity);
    data.key("paints").begin_array();
    for (const StructureView::PaintedRow &one : reading.paints) {
        const char *const tier = one.paint == SelectionPaint::Main     ? "main"
                                 : one.paint == SelectionPaint::Member ? "member"
                                                                       : "none";
        data.begin_object();
        data.key("identity").text(one.identity);
        data.key("paint").text(tier);
        data.key("bold").truth(one.bold);
        data.end_object();
    }
    data.end_array();
    data.key("indentation").integer(reading.indentation);
    data.key("indents").begin_array();
    for (const StructureView::RowIndent &one : reading.indents) {
        data.begin_object();
        data.key("identity").text(one.identity);
        data.key("indent").integer(one.indent);
        data.end_object();
    }
    data.end_array();
    data.key("current_indent").integer(reading.current_indent);
    data.key("indicator_rect");
    write_a_rect(data, reading.indicator_rect);
    data.key("text_rect");
    write_a_rect(data, reading.text_rect);
    data.key("indicator_presses").integer(reading.indicator_presses);
    data.key("indicator_toggles").integer(reading.indicator_toggles);
    data.key("delete_keys_ignored").integer(reading.delete_keys_ignored);
    data.key("rebuilds").integer(reading.rebuilds);
    data.key("columns").begin_object();
    data.key("object").integer(reading.columns.object);
    data.key("kind").integer(reading.columns.kind);
    data.key("keys").integer(reading.columns.keys);
    data.end_object();
    data.key("columns_total").integer(reading.columns_total);
    data.key("panel_width").integer(reading.panel_width);
    data.key("first_column_x").integer(reading.first_column_x);
    data.key("hscroll").begin_object();
    data.key("minimum").integer(reading.hscroll.minimum);
    data.key("maximum").integer(reading.hscroll.maximum);
    data.key("page_step").integer(reading.hscroll.page_step);
    data.key("value").integer(reading.hscroll.value);
    data.end_object();
    data.key("elided").begin_array();
    for (const StructureView::ElidedName &one : reading.elided) {
        data.begin_object();
        data.key("identity").text(one.identity);
        data.key("name").text(one.name);
        data.key("tooltip").text(one.tooltip);
        data.end_object();
    }
    data.end_array();
    data.key("missing");
    write_a_list_of_names(data, reading.missing);
}

}

QVariantMap StructureView::liveReading() const {
    QtVariantSink sink;
    operators::OperatorData data(sink);
    const MainWindow *window = window_of_this_run();
    write_structure_view_data(data, live_reading(window != nullptr ? window->panel_inset() : MainWindow::kPanelInset),
                              window != nullptr, top_level_rows());
    return sink.take().toMap();
}

}
}
