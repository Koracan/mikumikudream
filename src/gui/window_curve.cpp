#include "gui/window.h"

#include "gui/curve_section.h"
#include "gui/language.h"
#include "gui/reading_text.h"

#include "eval/motion_edit.h"
#include "io/data_sink_text.h"
#include "operators/answer.h"
#include "operators/operator.h"
#include "operators/row_model.h"
#include "operators/values.h"

#include <QtCore/QString>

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

void read_the_channels(CurveReading *reading, const std::string &interpolation, bool bone) {
    reading->channels = static_cast<int>(bone ? kBoneCurveChannelCount : kCameraCurveChannelCount);
    for (int at = 0; at < reading->channels; ++at) {
        CurveChannel &channel = reading->curves[static_cast<std::size_t>(at)];
        channel.name = bone ? bone_curve_channel_name(static_cast<BoneCurveChannel>(at))
                            : camera_curve_channel_name(static_cast<CameraCurveChannel>(at));
        const std::vector<double> numbers = numbers_cell(interpolation, channel.name.c_str());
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

    const bool bone = row->identity.kind == values::RowKind::Bone;
    if (!bone && row->identity.kind != values::RowKind::Camera) {
        reading.subject = CurveSubject::NoCurve;
        reading.problem = mmdm::gui::tr("curve.no_curve").toStdString();
        return reading;
    }
    reading.subject = bone ? CurveSubject::Bone : CurveSubject::Camera;
    reading.has_file_block = bone;

    operators::Params params;
    const char *entry = bone ? "motion_key" : "camera_key";
    if (bone) {
        const ModelValue *model = the.edit().model_at(static_cast<std::size_t>(reading.model));
        if (model != nullptr)
            reading.model_identity = model_identity_text(model->model_identity());
        operators::put_param(params, entry, "bone", reading.name);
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
    reading.records = static_cast<int>(integer_cell(text, "records", 0));
    if (!truth_cell(text, "found")) {
        reading.problem = mmdm::gui::tr("curve.no_key").arg(reading.key_frame).toStdString();
        return reading;
    }
    if (reading.records != 1) {
        reading.problem = mmdm::gui::tr("curve.ambiguous").arg(reading.records).toStdString();
        return reading;
    }
    read_the_channels(&reading, section(text, "interpolation"), bone);
    reading.from_file = bone && truth_cell(text, "interpolation_from_file");
    reading.editable = true;

    const QString address =
        bone ? mmdm::gui::tr("curve.title.bone")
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
    return reading;
}

void MainWindow::tell_curve(const TheProjection &, const TheProjection &now) {
    published_.curve = now.curve;
    if (curve_ != nullptr)
        curve_->show_reading(now.curve);
}

}
}
