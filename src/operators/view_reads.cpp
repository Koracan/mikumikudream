module;
#include "core/project_value.h"
#include "core/gesture_override.h"
#include "core/evaluation_model_sources.h"
#include "core/editor_camera.h"
#include "core/display_options.h"
#include "core/pose_set.h"
#include "operators/bind.inc"

#include <string>
#include <utility>
#include <vector>
#include <algorithm>
#include <optional>
#include "io/data_sink_declaring.h"
#include "core/camera.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>
#include "core/physics_profile.h"
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include "core/viewport_site.h"
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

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

void write_playback_data(OperatorData &data, bool playing) { data.truth(playing); }

void declare_playback_data(io::DataSink &sink) {
    OperatorData data(sink);
    write_playback_data(data, false);
}

Verdict switches_read(const op::_display_switches &, OperatorData data, const EditData &, const View &view,
                      const session::EditStack &) {
    Verdict answer;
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

Verdict panels_read(const op::_panel_switches &, OperatorData data, const EditData &, const View &view,
                    const session::EditStack &) {
    Verdict answer;
    write_panel_switches(data, view.panels());
    return answer;
}

Verdict playback_read(const op::playback &, OperatorData data, const EditData &, const View &view,
                      const session::EditStack &) {
    Verdict answer;
    write_playback_data(data, view.playing());
    return answer;
}

}

MMDM_BIND(_display_switches, switches_read, nullptr, declare_display_switches,
          "the display switches this viewport is drawn with: the handles, the grid, the axes and the bone overlay")

MMDM_BIND(_panel_switches, panels_read, nullptr, declare_panel_switches, "the panel switches this session holds")

MMDM_BIND(playback, playback_read, nullptr, declare_playback_data, "whether the playback runs")

}
}
