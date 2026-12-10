#include "operators/view_reads.h"

#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/values.h"

#include <string>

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

//   How the playback stands and the frame it stands on.
void write_playback_data(OperatorData &data, bool playing, long long frame) {
    data.key("playing").truth(playing);
    data.key("frame").integer(frame);
}

Answer switches_read(const Params &, OperatorData data, const EditData &, const View &view,
                     const session::EditStack &) {
    Answer answer;
    const cpu_render::DisplayOptions &display = view.display();
    write_display_switches(data, display.gizmo, display.grid, display.axes, view.overlay());
    return answer;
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

static_assert(writes_of_implementation<decltype(&switches_read)>.empty());
static_assert(writes_of_implementation<decltype(&panels_read)>.empty());
static_assert(writes_of_implementation<decltype(&playback_read)>.empty());
static_assert(!touches_state_of_implementation<decltype(&switches_read)>);
static_assert(!touches_state_of_implementation<decltype(&panels_read)>);
static_assert(!touches_state_of_implementation<decltype(&playback_read)>);

template <class Implementation>
Operator a_view_reading(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

}

void write_panel_switches(OperatorData &data, const session::AppViewFlags &panels) {
    for (const session::AppPanel panel : session::app_panels()) {
        const bool *cell = session::panel_cell(&panels, panel);
        data.key(session::app_panel_name(panel)).truth(cell != nullptr && *cell);
    }
}

void register_view_reads_family() {
    Operator switches = a_view_reading("_display_switches", OperatorVisibility::Internal, switches_read);
    switches.summary =
        "the display switches this viewport is drawn with: the handles, the grid, the axes and the bone overlay";
    switches.params = {};
    switches.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_display_switches(data, false, false, false, false);
    };
    add_operator(switches);

    Operator panels = a_view_reading("_panel_switches", OperatorVisibility::Internal, panels_read);
    panels.summary = "which of the panels this window shows";
    panels.params = {};
    panels.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_panel_switches(data, session::AppViewFlags{});
    };
    add_operator(panels);

    Operator playback = a_view_reading("playback", OperatorVisibility::Visible, playback_read);
    playback.summary = "how the playback stands: whether it runs, the frame it stands on and the speed it runs at";
    playback.params = {};
    playback.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_playback_data(data, false, 0);
    };
    add_operator(playback);
}

}
}
