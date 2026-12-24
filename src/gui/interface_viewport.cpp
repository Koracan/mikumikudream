import mmdm.editor_camera;
import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;

import mmdm.text;
#include "gui/viewport.h"

#include "gui/window.h"

#include "gui/variant_sink.h"
import mmdm.operators;

#include <QtQuick/QQuickWindow>

#include <optional>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

using operators::OperatorData;

//   What this run handed the picture: the counters, the batch the item drew, the beat's own costs and the pointer the
//   widget last saw.
struct LedgerFacts {
    long long handovers = 0;
    long long pointer_events = 0;
    long long beats = 0;
    long long beats_due = 0;
    long long beat_lag_ms = 0;
    long long beats_dropped = 0;
    std::string picture;
    long long frame = 0;
    long long instances = 0;
    std::string pixels;
    long long draws = 0;
    bool drawn = false;
    std::string draw_failure;
    long long marker_segments = 0;
    long long cost_rounds = 0;
    double round_us = 0.0;
    double hand_over_us = 0.0;
    double upload_us = 0.0;
    double draw_us = 0.0;
    double device_pixel_ratio = 1.0;
    std::optional<ViewPointerPhase> last_phase;
    bool mouse_tracking = false;
    long long cursor = 0;
    std::vector<std::string> notes;
};

void write_ledger_data(OperatorData &data, const LedgerFacts &facts) {
    data.key("handovers").integer(facts.handovers);
    data.key("pointer_events").integer(facts.pointer_events);
    data.key("beats").integer(facts.beats);
    data.key("beats_due").integer(facts.beats_due);
    data.key("beat_lag_ms").integer(facts.beat_lag_ms);
    data.key("beats_dropped").integer(facts.beats_dropped);
    data.key("picture").text(facts.picture);
    data.key("frame").integer(facts.frame);
    data.key("instances").integer(facts.instances);
    data.key("picture_pixels").text(facts.pixels);
    data.key("draws").integer(facts.draws);
    data.key("drawn").truth(facts.drawn);
    data.key("draw_failure").text(facts.draw_failure);
    data.key("marker_segments").integer(facts.marker_segments);
    data.key("cost_rounds").integer(facts.cost_rounds);
    data.key("round_us").number(facts.round_us);
    data.key("hand_over_us").number(facts.hand_over_us);
    data.key("upload_us").number(facts.upload_us);
    data.key("draw_us").number(facts.draw_us);
    data.key("device_pixel_ratio").number(facts.device_pixel_ratio);
    data.key("last_phase").text(facts.last_phase ? view_pointer_phase_name(*facts.last_phase) : "");
    data.key("mouse_tracking").truth(facts.mouse_tracking);
    data.key("cursor").integer(facts.cursor);
    //   The drawing layer's own lines: they come from src/gpu_render, which this pass cannot change, so they are carried
    //   as the strings that layer spells them as.
    if (!facts.notes.empty()) {
        data.key("notes").begin_array();
        for (const std::string &note : facts.notes)
            data.text(note);
        data.end_array();
    }
}

//   The cells one ledger answer holds, read off the widget and the window that owns it: the drawing round's own report
//   and cost, the counters beside them, and the beat the window is on.
LedgerFacts ledger_facts_of(const Viewport &viewport) {
    MainWindow *window = window_of_this_run();
    const PointerEvent &pointer = viewport.last_pointer();
    const Viewport::Report report = viewport.report();
    const Viewport::BeatCost cost = viewport.beat_cost();
    const QQuickWindow *quick_window = viewport.window();
    LedgerFacts facts;
    facts.handovers = viewport.handovers();
    facts.pointer_events = viewport.pointer_events();
    if (window != nullptr) {
        facts.beats = window->beats();
        facts.beats_due = window->beats_due();
        facts.beat_lag_ms = window->beat_lag_ms();
        facts.beats_dropped = window->beats_dropped();
        facts.cursor = window->session().view().cursor();
    }
    facts.picture = viewport.last_picture();
    facts.frame = viewport.last_frame();
    facts.instances = viewport.last_instances();
    facts.pixels = TextBuilder().integer(report.pixels.width()).literal("x").integer(report.pixels.height()).take();
    facts.draws = report.frames;
    facts.drawn = report.ok;
    facts.draw_failure = report.failure;
    facts.marker_segments = static_cast<long long>(report.marker_segments);
    facts.cost_rounds = viewport.beat_rounds();
    facts.round_us = cost.round_us;
    facts.hand_over_us = cost.hand_over_us;
    facts.upload_us = cost.upload_us;
    facts.draw_us = cost.draw_us;
    facts.device_pixel_ratio = quick_window != nullptr ? quick_window->devicePixelRatio() : 1.0;
    facts.last_phase = pointer.phase;
    facts.mouse_tracking = viewport.acceptHoverEvents();
    facts.notes = report.notes;
    return facts;
}
}

QVariantMap Viewport::ledgerReading() const {
    QtVariantSink sink;
    OperatorData data(sink);
    write_ledger_data(data, ledger_facts_of(*this));
    return sink.take().toMap();
}

}
}
