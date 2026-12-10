#include "gui/window.h"

#include "gui/curve_calls.h"
#include "gui/curve_section.h"
#include "gui/interface_support.h"
#include "gui/language.h"
#include "gui/properties_panel.h"
#include "gui/reading_text.h"

#include "core/key_types.h"
#include "core/text_builder.h"
#include "eval/motion_edit.h"
#include "io/data_sink_text.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/row_model.h"
#include "operators/values.h"

#include <QtCore/QPointF>
#include <QtCore/QString>
#include <QtQuick/QQuickItem>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

//   The frame below the key's that the same row also carries: the segment a key's curve governs runs from the key before
//   it up to it. A row whose first key this is has no such frame, which is what -1 says.
int the_key_before(const std::vector<FrameIndex> &frames, int key_frame) {
    int found = -1;
    for (const FrameIndex frame : frames) {
        const int at = static_cast<int>(frame);
        if (at < key_frame && at > found)
            found = at;
    }
    return found;
}

//   The slot a channel's name stands on in the key's own closed set: the one place a name becomes a position, so the
//   candidate and the write name their channels exactly as the read does.
int the_channel_slot(const CurveReading &reading, const std::string &channel) {
    for (int at = 0; at < reading.channels; ++at) {
        if (reading.curves[static_cast<std::size_t>(at)].name == channel)
            return at;
    }
    return -1;
}

//   The channel map one gesture gives: the channel it is on, or every channel the key carries when All is on.
void put_the_curves(operators::Params &params, const char *entry, const CurveReading &reading,
                    const std::string &channel, const InterpolationCurve &curve, bool all) {
    const int only = the_channel_slot(reading, channel);
    operators::ChannelCurves given;
    for (int at = 0; at < reading.channels; ++at) {
        if (!all && at != only)
            continue;
        given.value[static_cast<std::size_t>(at)] = {static_cast<double>(curve.x1), static_cast<double>(curve.y1),
                                                     static_cast<double>(curve.x2), static_cast<double>(curve.y2)};
        given.given = static_cast<std::uint8_t>(given.given | (1u << at));
    }
    operators::put_param(params, entry, "interpolation", given);
}

void read_the_channels(CurveReading *reading, const Reading &interpolation, bool bone) {
    reading->channels = static_cast<int>(bone ? kBoneCurveChannelCount : kCameraCurveChannelCount);
    for (int at = 0; at < reading->channels; ++at) {
        CurveChannel &channel = reading->curves[static_cast<std::size_t>(at)];
        channel.name = bone ? bone_curve_channel_name(static_cast<BoneCurveChannel>(at))
                            : camera_curve_channel_name(static_cast<CameraCurveChannel>(at));
        const std::vector<double> numbers = interpolation.numbers_cell(channel.name.c_str());
        if (numbers.size() < 4)
            continue;
        channel.curve =
            InterpolationCurve{static_cast<std::uint8_t>(numbers[0]), static_cast<std::uint8_t>(numbers[1]),
                               static_cast<std::uint8_t>(numbers[2]), static_cast<std::uint8_t>(numbers[3])};
    }
}

}

//   The curve of the main selected key: the one read the properties panel's curve section stands on. It is asked of the
//   key's own read (motion_key for a bone row, camera_key for the camera row) and of the shared row model, so the window
//   spells no rule about which records or which frames make a key.
CurveReading MainWindow::curve_reading_now() {
    CurveReading reading;
    const session::Session &the = host_.session();
    const session::KeySelection &keys = the.view().selection().keys;
    reading.selected_keys = static_cast<int>(keys.keys.size());
    if (!the.view().panels().properties || !keys.present())
        return reading;
    const session::SelectedKey main = keys.main();
    if (!keys.holds(main))
        return reading;
    const values::RowModel &rows = operators::rows_of(the.edit());
    const values::Row *row = values::find_row(rows, main.row);
    if (row == nullptr)
        return reading;

    reading.visible = true;
    reading.row = main.row;
    reading.key_frame = static_cast<int>(main.frame);
    reading.previous_key_frame = the_key_before(row->key_frames, reading.key_frame);
    reading.model = row->identity.model;
    reading.name = row->name;

    //   A row whose key carries the four curves: a bone's own row and a controller's own row are one record, so the
    //   section reads, drafts and writes them through one road.
    const bool four_curves =
        row->identity.kind == values::RowKind::Bone || row->identity.kind == values::RowKind::Controller;
    if (!four_curves && row->identity.kind != values::RowKind::Camera) {
        reading.subject = CurveSubject::NoCurve;
        reading.problem = mmdm::gui::tr("curve.no_curve").toStdString();
        return reading;
    }
    reading.subject = four_curves ? CurveSubject::Bone : CurveSubject::Camera;
    reading.has_file_block = four_curves;

    if (four_curves) {
        const ModelValue *model = the.edit().model_at(static_cast<std::size_t>(reading.model));
        if (model != nullptr)
            reading.model_identity = model_identity_text(model->model_identity());
    }

    //   The address of the key stands whatever the read below answers: a frame with two records still says which key
    //   this was going to be.
    const QString address =
        four_curves ? mmdm::gui::tr("curve.title.row")
                          .arg(QString::fromStdString(reading.model_identity), QString::fromStdString(reading.name))
                    : mmdm::gui::tr("curve.title.camera");
    const int before = reading.previous_key_frame;
    reading.title = (before < 0 ? mmdm::gui::tr("curve.title.first").arg(address).arg(reading.key_frame)
                                : mmdm::gui::tr("curve.title.segment").arg(address).arg(before).arg(reading.key_frame))
                        .toStdString();
    if (reading.selected_keys > 1)
        reading.title = (QString::fromStdString(reading.title) + QString::fromUtf8(" · ") +
                         mmdm::gui::tr("curve.multi").arg(reading.selected_keys))
                            .toStdString();

    operators::Params params;
    const char *entry = four_curves ? "motion_key" : "camera_key";
    if (four_curves) {
        operators::put_param(params, entry, "name", reading.name);
        if (!reading.model_identity.empty())
            operators::put_param(params, entry, "model", reading.model_identity);
    }
    operators::put_param(params, entry, "frame", static_cast<long long>(reading.key_frame));

    io::TextSink sink;
    operators::OperatorResult answer;
    const operators::CallStatus status = host_.call(entry, params, answer, &sink);
    const std::string text = sink.take();
    if (status != operators::CallStatus::Ran || !answer.ok) {
        reading.problem = answer.error.empty() ? operators::call_status_text(status, answer.ok) : answer.error;
        return reading;
    }
    const Reading read(text);
    reading.records = static_cast<int>(read.integer_cell("records", 0));
    if (!read.truth_cell("found")) {
        reading.problem = mmdm::gui::tr("curve.no_key").arg(reading.key_frame).toStdString();
        return reading;
    }
    if (reading.records != 1) {
        reading.problem = mmdm::gui::tr("curve.ambiguous").arg(reading.records).toStdString();
        return reading;
    }
    read_the_channels(&reading, read.section("interpolation"), four_curves);
    reading.from_file = four_curves && read.truth_cell("interpolation_from_file");
    reading.editable = true;
    return reading;
}

CurveSection *MainWindow::curve() const { return properties_ != nullptr ? properties_->curve() : nullptr; }

//   One curve gesture's candidate: the key's own subject decides which of the two calls carries it, and the section
//   hands the channel (or All) and the four numbers. It writes the view and nothing else, so a drag that never lets go
//   leaves the key where it was.
bool MainWindow::hold_the_candidate_curve(CurvePhase phase, const std::string &channel, InterpolationCurve numbers,
                                          bool all, std::string *problem) {
    const bool hold = phase == CurvePhase::Hold;
    const CurveSection *section = curve();
    if (section == nullptr) {
        if (problem != nullptr)
            *problem = "this window carries no curve section, so no candidate could be held";
        return false;
    }
    const CurveReading &reading = section->reading();
    const bool four_curves = reading.subject == CurveSubject::Bone;
    if (!four_curves && reading.subject != CurveSubject::Camera) {
        if (problem != nullptr)
            *problem = "no key stands on this row, so there is no curve to hold";
        return false;
    }
    const char *entry = four_curves ? "hold_bone_curve" : "hold_camera_curve";
    operators::Params params;
    operators::put_param(params, entry, "phase", operators::curve_phase_name(phase));
    operators::put_param(params, entry, "frame", static_cast<long long>(reading.key_frame));
    if (four_curves) {
        operators::put_param(params, entry, "bone", reading.name);
        if (!reading.model_identity.empty())
            operators::put_param(params, entry, "model", reading.model_identity);
    }
    if (hold)
        put_the_curves(params, entry, reading, channel, numbers, all);
    operators::OperatorResult answer;
    const operators::CallStatus status = call(entry, params, answer);
    if (status != operators::CallStatus::Ran || !answer.ok) {
        if (problem != nullptr)
            *problem = answer.error.empty() ? operators::call_status_text(status, answer.ok) : answer.error;
        return false;
    }
    return true;
}

//   The one key write a curve takes: the key's own two numbers beside the four it writes, and nothing else. A field
//   this call leaves out keeps what the key reads, so the pose and the framing stay exactly where they were.
bool MainWindow::write_the_curve(const std::string &channel, InterpolationCurve numbers, bool all,
                                 std::string *problem) {
    const CurveSection *section = curve();
    if (section == nullptr) {
        if (problem != nullptr)
            *problem = "this window carries no curve section, so nothing was written";
        return false;
    }
    const CurveReading &reading = section->reading();
    const bool four_curves = reading.subject == CurveSubject::Bone;
    if (!four_curves && reading.subject != CurveSubject::Camera) {
        if (problem != nullptr)
            *problem = "no key stands on this row, so nothing was written";
        return false;
    }
    const char *entry = four_curves ? "motion_set_key" : "camera_set_key";
    operators::Params params;
    operators::put_param(params, entry, "frame", static_cast<long long>(reading.key_frame));
    if (four_curves) {
        operators::put_param(params, entry, "name", reading.name);
        if (!reading.model_identity.empty())
            operators::put_param(params, entry, "model", reading.model_identity);
    }
    put_the_curves(params, entry, reading, channel, numbers, all);
    operators::OperatorResult answer;
    const operators::CallStatus status = call(entry, params, answer);
    if (status != operators::CallStatus::Ran || !answer.ok) {
        if (problem != nullptr)
            *problem = answer.error.empty() ? operators::call_status_text(status, answer.ok) : answer.error;
        return false;
    }
    return true;
}

//   A draft belongs to the key it was drafted on. The main key moving on is the moment to let it go, and the window
//   asks this before a publish opens: a candidate dropped from inside a publish would leave the picture the publish
//   just compared against standing in the view, with no cell naming it.
void MainWindow::drop_the_curve_draft_if_its_key_left() {
    CurveSection *section = curve();
    if (section == nullptr || !section->gesture_held())
        return;
    const session::KeySelection &keys = host_.session().view().selection().keys;
    const session::SelectedKey main = keys.main();
    const CurveReading &shown = section->reading();
    if (keys.present() && keys.holds(main) && main.row == shown.row && static_cast<int>(main.frame) == shown.key_frame)
        return;
    section->abandon_draft();
}

namespace {

CurveBox a_curve_box(const QQuickItem *item) {
    CurveBox box;
    if (item == nullptr)
        return box;
    box.present = item->isVisible();
    const QPointF corner = item->mapToScene(QPointF(0.0, 0.0));
    box.x = static_cast<int>(corner.x());
    box.y = static_cast<int>(corner.y());
    box.width = static_cast<int>(item->width());
    box.height = static_cast<int>(item->height());
    return box;
}

}

//   What the scene adds to the section's own pixels: the place of the page and of the plot, the two handles and the
//   cursor point moved from the plot's coordinates into the window's, and the four number cells. A script that presses
//   the plot uses these pairs, so they are the window's pixels and not the panel's.
CurveGeometry curve_geometry_of(const MainWindow &window, const CurveSection &section) {
    CurveGeometry geometry;
    QQuickItem *page = qobject_cast<QQuickItem *>(window.widget_named("mmdm_curve_page"));
    if (page != nullptr) {
        polish_a_tree(page);
        polish_the_chain_above(page->parentItem());
    }
    geometry.page = a_curve_box(page);
    const QQuickItem *plot = qobject_cast<QQuickItem *>(window.widget_named("mmdm_curve_plot"));
    geometry.plot = a_curve_box(plot);
    const QPointF origin = plot != nullptr ? plot->mapToScene(QPointF(0.0, 0.0)) : QPointF();
    geometry.point1_x = origin.x() + section.point1().x();
    geometry.point1_y = origin.y() + section.point1().y();
    geometry.point2_x = origin.x() + section.point2().x();
    geometry.point2_y = origin.y() + section.point2().y();
    const QPointF cursor = section.cursor_point();
    geometry.cursor_x = origin.x() + cursor.x();
    geometry.cursor_y = origin.y() + cursor.y();
    geometry.all_switch = a_curve_box(qobject_cast<QQuickItem *>(window.widget_named("mmdm_curve_all")));
    geometry.linear_button = a_curve_box(qobject_cast<QQuickItem *>(window.widget_named("mmdm_curve_linear")));
    geometry.copy_button = a_curve_box(qobject_cast<QQuickItem *>(window.widget_named("mmdm_curve_copy")));
    geometry.paste_button = a_curve_box(qobject_cast<QQuickItem *>(window.widget_named("mmdm_curve_paste")));
    for (int at = 0; at < section.reading().channels; ++at) {
        const std::string &channel = section.reading().curves[static_cast<std::size_t>(at)].name;
        geometry.channels.push_back(a_curve_box(qobject_cast<QQuickItem *>(
            window.widget_named(TextBuilder().literal("mmdm_curve_channel_").literal(channel).take()))));
    }
    for (const std::string &component : PropertiesPanel::curve_components()) {
        CurveCellBox cell;
        cell.component = component;
        cell.box =
            a_curve_box(qobject_cast<QQuickItem *>(window.widget_named(PropertiesPanel::field_object_name(component))));
        if (window.properties() != nullptr)
            cell.text = window.properties()->field_text(component);
        cell.step_left = a_curve_box(qobject_cast<QQuickItem *>(window.widget_named(
            TextBuilder().literal(PropertiesPanel::field_object_name(component)).literal("_left").take())));
        cell.step_right = a_curve_box(qobject_cast<QQuickItem *>(window.widget_named(
            TextBuilder().literal(PropertiesPanel::field_object_name(component)).literal("_right").take())));
        geometry.cells.push_back(std::move(cell));
    }
    return geometry;
}

void MainWindow::tell_curve(const TheProjection &, const TheProjection &now) {
    published_.curve = now.curve;
    if (properties_ != nullptr)
        properties_->show_curve(now.curve);
}

}
}
