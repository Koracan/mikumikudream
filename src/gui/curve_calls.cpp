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

void write_box(operators::OperatorData &data, const CurveBox &box) {
    data.key("visible").truth(box.present);
    data.key("x").integer(box.x);
    data.key("y").integer(box.y);
    data.key("width").integer(box.width);
    data.key("height").integer(box.height);
}

void write_cell_box(operators::OperatorData &data, const char *name, const CurveBox &box) {
    data.key(name).begin_object();
    write_box(data, box);
    data.end_object();
}

}

void write_curve_data(operators::OperatorData &data, const CurveSection &section, const CurveGeometry &geometry) {
    const CurveReading &reading = section.reading();
    const CurveChannel *active = section.active();
    data.key("visible").truth(reading.visible);
    data.key("editable").truth(reading.editable);
    data.key("subject").text(curve_subject_name(reading.subject));
    data.key("row").text(reading.row.text());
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
    data.key("linear").truth(active != nullptr && section.shown_curve().linear());
    write_four(data, active != nullptr ? section.shown_curve() : InterpolationCurve{});
    data.key("draft").text(section.draft_text());
    data.key("paste").truth(section.paste_enabled());
    data.key("curves").begin_array();
    for (int at = 0; at < reading.channels; ++at) {
        const CurveChannel &channel = reading.curves[static_cast<std::size_t>(at)];
        data.begin_object();
        data.key("name").text(channel.name);
        data.key("label").text(CurveSection::channel_label(channel.name).toStdString());
        data.key("full").text(CurveSection::channel_full_label(channel.name).toStdString());
        write_four(data, channel.curve);
        data.key("linear").truth(channel.curve.linear());
        data.key("active").truth(active == &channel);
        write_box(data, static_cast<std::size_t>(at) < geometry.channels.size() ? geometry.channels[at] : CurveBox{});
        data.end_object();
    }
    data.end_array();
    data.key("title").text(reading.title);
    data.key("state_line").text(section.state_line_q().toStdString());
    data.key("problem").text(section.note());
    data.key("reading").text(section.reading_line());
    data.key("all").truth(section.all());
    write_cell_box(data, "page", geometry.page);
    write_cell_box(data, "plot", geometry.plot);
    write_cell_box(data, "switch", geometry.all_switch);
    write_cell_box(data, "linear_button", geometry.linear_button);
    write_cell_box(data, "copy_button", geometry.copy_button);
    write_cell_box(data, "paste_button", geometry.paste_button);
    data.key("point1").begin_object();
    data.key("x").number(geometry.point1_x);
    data.key("y").number(geometry.point1_y);
    data.end_object();
    data.key("point2").begin_object();
    data.key("x").number(geometry.point2_x);
    data.key("y").number(geometry.point2_y);
    data.end_object();
    data.key("cursor").begin_object();
    data.key("shown").truth(section.cursor_shown());
    data.key("x").number(geometry.cursor_x);
    data.key("y").number(geometry.cursor_y);
    data.end_object();
    data.key("cells").begin_array();
    for (const CurveCellBox &cell : geometry.cells) {
        data.begin_object();
        data.key("component").text(cell.component);
        data.key("text").text(cell.text);
        write_box(data, cell.box);
        write_cell_box(data, "step_left", cell.step_left);
        write_cell_box(data, "step_right", cell.step_right);
        data.end_object();
    }
    data.end_array();
}

}
}
