#include "operators/operator.h"
#include "operators/table_internal.h"
#include "operators/values.h"

#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {
namespace {

using session::View;

//   The four switches the picture this viewport draws is made of.
void write_display_switches(OperatorData &data, bool gizmo, bool grid, bool axes, bool overlay) {
    data.key("gizmo").truth(gizmo);
    data.key("grid").truth(grid);
    data.key("axes").truth(axes);
    data.key("overlay").truth(overlay);
}

void declare_display_switches(io::DataSink &sink) {
    OperatorData data(sink);
    write_display_switches(data, false, false, false, false);
}

//   How the playback stands and the frame it stands on.
void write_playback_data(OperatorData &data, bool playing, long long frame) {
    data.key("playing").truth(playing);
    data.key("frame").integer(frame);
}

void declare_playback_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_playback_data(data, false, 0);
}

Answer switches_read(const Params &, OperatorData data, const EditData &, const View &view,
                     const session::EditStack &) {
    Answer answer;
    const cpu_render::DisplayOptions &display = view.display();
    write_display_switches(data, display.gizmo, display.grid, display.axes, view.overlay());
    return answer;
}

//   The panel cells, written where the caller stands: the switches reading writes them at the top of its data, so the
//   names come from the one table of panels and are spelled in this one place.
void write_panel_switches(OperatorData &data, const session::AppViewFlags &panels) {
    for (const session::AppPanel panel : session::app_panels()) {
        const bool *cell = session::panel_cell(&panels, panel);
        data.key(session::app_panel_name(panel)).truth(cell != nullptr && *cell);
    }
}

void declare_panel_switches(io::DataSink &sink) {
    OperatorData data(sink);
    write_panel_switches(data, session::AppViewFlags{});
}

Answer panels_read(const Params &, OperatorData data, const EditData &, const View &view, const session::EditStack &) {
    Answer answer;
    write_panel_switches(data, view.panels());
    return answer;
}

Answer playback_read(const Params &, OperatorData data, const EditData &edit, const View &view,
                     const session::EditStack &) {
    Answer answer;
    write_playback_data(data, view.playing(), display_frame(edit, view));
    return answer;
}

}

std::vector<Operator> view_reads_operators() {
    std::vector<Operator> table;
    Operator switches{"_display_switches", switches_read};
    switches.summary =
        "the display switches this viewport is drawn with: the handles, the grid, the axes and the bone overlay";
    switches.params = {};
    switches.declares_data = declare_display_switches;
    table.push_back(std::move(switches));

    Operator panels{"_panel_switches", panels_read};
    panels.summary = "which of the panels this window shows";
    panels.params = {};
    panels.declares_data = declare_panel_switches;
    table.push_back(std::move(panels));

    Operator playback{"playback", playback_read};
    playback.summary = "how the playback stands: whether it runs, the frame it stands on and the speed it runs at";
    playback.params = {};
    playback.declares_data = declare_playback_data;
    table.push_back(std::move(playback));
    return table;
}

}
}
