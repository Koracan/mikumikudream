#include "gui/curve_calls.h"

#include "gui/curve_section.h"

#include <string>

namespace mmdm {
namespace gui {
namespace {

void write_four(operators::OperatorData &data, const InterpolationCurve &curve) {
    data.key("x1").integer(curve.x1);
    data.key("y1").integer(curve.y1);
    data.key("x2").integer(curve.x2);
    data.key("y2").integer(curve.y2);
}

}

void write_curve_data(operators::OperatorData &data, const CurveSection &section) {
    const CurveReading &reading = section.reading();
    const CurveChannel *active = section.active();
    data.key("visible").truth(reading.visible);
    data.key("editable").truth(reading.editable);
    data.key("subject").text(curve_subject_name(reading.subject));
    data.key("row").text(reading.row);
    data.key("model").integer(reading.model);
    data.key("model_identity").text(reading.model_identity);
    data.key("name").text(reading.name);
    data.key("key_frame").integer(reading.key_frame);
    data.key("previous_key_frame").integer(reading.previous_key_frame);
    data.key("selected_keys").integer(reading.selected_keys);
    data.key("records").integer(reading.records);
    data.key("has_file_block").truth(reading.has_file_block);
    data.key("from_file").truth(reading.from_file);
    data.key("channels").integer(reading.channels);
    data.key("active").text(active != nullptr ? active->name : std::string());
    data.key("linear").truth(active != nullptr && active->curve.linear());
    write_four(data, active != nullptr ? active->curve : InterpolationCurve{});
    data.key("curves").begin_array();
    for (int at = 0; at < reading.channels; ++at) {
        const CurveChannel &channel = reading.curves[static_cast<std::size_t>(at)];
        data.begin_object();
        data.key("name").text(channel.name);
        write_four(data, channel.curve);
        data.key("linear").truth(channel.curve.linear());
        data.key("active").truth(active == &channel);
        data.end_object();
    }
    data.end_array();
    data.key("title").text(reading.title);
    data.key("problem").text(reading.problem);
    data.key("reading").text(section.reading_line());
}

}
}
