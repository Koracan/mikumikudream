import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;

#include "gui/time_view.h"

#include "gui/variant_sink.h"
import mmdm.operators;

#include <QtCore/QRect>

#include <string>

namespace mmdm {
namespace gui {
namespace {

using operators::OperatorData;

const char *phase_name(TimeView::Gesture::Phase phase) {
    switch (phase) {
    case TimeView::Gesture::Phase::Press:
        return "press";
    case TimeView::Gesture::Phase::Drag:
        return "drag";
    case TimeView::Gesture::Phase::Release:
        return "release";
    case TimeView::Gesture::Phase::None:
        break;
    }
    return "none";
}

const char *region_name(TimeView::Gesture::Region region) {
    switch (region) {
    case TimeView::Gesture::Region::Names:
        return "names";
    case TimeView::Gesture::Region::Ruler:
        return "ruler";
    case TimeView::Gesture::Region::Grid:
        return "grid";
    case TimeView::Gesture::Region::Outside:
        break;
    }
    return "outside";
}

//   The gesture this view holds: where the press landed, where the pointer stands now, what those two cells name, the
//   diamond the press is on and the rectangle the two cells cover. It says nothing about what the gesture means - that
//   is the script's call, made from this.
struct GestureFacts {
    std::string phase;
    std::string region;
    std::string pointer;
    std::string from_row;
    int from_frame = 0;
    std::string to_row;
    int to_frame = 0;
    bool aggregate = false;
    bool has_key = false;
    int key_frame = -1;
    int key_x = 0;
    int key_y = 0;
    bool ctrl = false;
    bool shift = false;
    bool band = false;
    QRect band_rect;
};

//   A row the gesture does not name is no row at all, and a pixel on no diamond is no diamond: both are written as the
//   null they are instead of the empty string that would name a row.
void write_gesture_data(OperatorData &data, const GestureFacts &facts) {
    data.key("phase").text(facts.phase);
    data.key("region").text(facts.region);
    data.key("pointer").text(facts.pointer);
    if (facts.from_row.empty())
        data.key("from_row").null();
    else
        data.key("from_row").text(facts.from_row);
    data.key("from_frame").integer(facts.from_frame);
    if (facts.to_row.empty())
        data.key("to_row").null();
    else
        data.key("to_row").text(facts.to_row);
    data.key("to_frame").integer(facts.to_frame);
    data.key("aggregate").truth(facts.aggregate);
    data.key("has_key").truth(facts.has_key);
    const bool on_a_diamond = facts.key_frame >= 0;
    data.key("key_frame");
    if (on_a_diamond)
        data.integer(facts.key_frame);
    else
        data.null();
    data.key("key_x");
    if (on_a_diamond)
        data.integer(facts.key_x);
    else
        data.null();
    data.key("key_y");
    if (on_a_diamond)
        data.integer(facts.key_y);
    else
        data.null();
    data.key("ctrl").truth(facts.ctrl);
    data.key("shift").truth(facts.shift);
    data.key("band").truth(facts.band);
    data.key("band_x").integer(facts.band_rect.x());
    data.key("band_y").integer(facts.band_rect.y());
    data.key("band_width").integer(facts.band_rect.width());
    data.key("band_height").integer(facts.band_rect.height());
}

GestureFacts gesture_facts_of(const TimeView &view) {
    const TimeView::Gesture &gesture = view.gesture();
    GestureFacts facts;
    facts.phase = phase_name(gesture.phase);
    facts.region = region_name(gesture.region);
    facts.pointer = region_name(gesture.pointer);
    if (gesture.names_a_row())
        facts.from_row = view.drawn_identity(gesture.from_slot);
    if (gesture.to_slot >= 0)
        facts.to_row = view.drawn_identity(gesture.to_slot);
    facts.from_frame = gesture.from_frame;
    facts.to_frame = gesture.to_frame;
    facts.aggregate = gesture.aggregate;
    facts.has_key = gesture.has_key;
    facts.key_frame = gesture.key_frame;
    facts.key_x = gesture.key_x;
    facts.key_y = gesture.key_y;
    facts.ctrl = gesture.ctrl;
    facts.shift = gesture.shift;
    facts.band = gesture.band;
    facts.band_rect = gesture.band_rect;
    return facts;
}

}

QVariantMap TimeView::gestureReading() const {
    QtVariantSink sink;
    operators::OperatorData data(sink);
    write_gesture_data(data, gesture_facts_of(*this));
    return sink.take().toMap();
}

}
}
