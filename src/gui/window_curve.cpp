#include "gui/window.h"

#include "gui/curve_section.h"
#include "gui/language.h"
#include "gui/properties_panel.h"

#include "core/key_types.h"
#include "eval/motion_edit.h"
#include "operators/answer.h"
#include "operators/calls.h"
#include "operators/row_model.h"
#include "operators/values.h"

#include <QtCore/QString>

#include <algorithm>
#include <array>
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
template <class Curves>
void give_the_curves(Curves &given, const CurveReading &reading, const std::string &channel,
                     const InterpolationCurve &curve, bool all) {
    const int only = the_channel_slot(reading, channel);
    const std::size_t limit = std::min(static_cast<std::size_t>(reading.channels), given.channels.size());
    for (std::size_t at = 0; at < limit; ++at) {
        if (!all && static_cast<int>(at) != only)
            continue;
        given.channels[at] = std::array<double, 4>{static_cast<double>(curve.x1), static_cast<double>(curve.y1),
                                                   static_cast<double>(curve.x2), static_cast<double>(curve.y2)};
    }
}

operators::Optional<std::string_view> model_identity_optional(const std::string &identity) {
    if (identity.empty())
        return {};
    return operators::Optional<std::string_view>(identity);
}

template <class Curves> operators::Optional<Curves> curves_optional(bool present, const Curves &curves) {
    if (!present)
        return {};
    return operators::Optional<Curves>(curves);
}

template <class Report> bool a_curve_call_landed(const operators::Result<Report> &result, std::string *problem) {
    if (result.status == operators::CallStatus::Ran && result.ok)
        return true;
    if (problem != nullptr)
        *problem = result.error.empty() ? operators::call_status_text(result.status, result.ok) : result.error;
    return false;
}

void read_bone_channels(CurveReading *reading, const BoneKeyframe *key) {
    reading->channels = static_cast<int>(kBoneCurveChannelCount);
    for (std::size_t at = 0; at < kBoneCurveChannelCount; ++at) {
        const BoneCurveChannel channel = static_cast<BoneCurveChannel>(at);
        CurveChannel &one = reading->curves[at];
        one.name = bone_curve_channel_name(channel);
        if (key != nullptr)
            one.curve = bone_curve_of(*key, channel);
    }
}

void read_camera_channels(CurveReading *reading, const CameraKeyframe *key) {
    reading->channels = static_cast<int>(kCameraCurveChannelCount);
    for (std::size_t at = 0; at < kCameraCurveChannelCount; ++at) {
        const CameraCurveChannel channel = static_cast<CameraCurveChannel>(at);
        CurveChannel &one = reading->curves[at];
        one.name = camera_curve_channel_name(channel);
        if (key != nullptr)
            one.curve = camera_curve_of(*key, channel);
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
        const Model *model = the.edit().model_at(static_cast<std::size_t>(reading.model));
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

    if (four_curves) {
        const auto result = host_.call(operators::op::motion_key{
            .name = reading.name,
            .frame = static_cast<long long>(reading.key_frame),
            .model = model_identity_optional(reading.model_identity),
        });
        if (!a_curve_call_landed(result, &reading.problem))
            return reading;
        if (!result.report) {
            reading.problem = mmdm::gui::tr("curve.no_key").arg(reading.key_frame).toStdString();
            return reading;
        }
        reading.records = static_cast<int>(result.report->records);
        if (!result.report->found()) {
            reading.problem = mmdm::gui::tr("curve.no_key").arg(reading.key_frame).toStdString();
            return reading;
        }
        if (reading.records != 1) {
            reading.problem = mmdm::gui::tr("curve.ambiguous").arg(reading.records).toStdString();
            return reading;
        }
        read_bone_channels(&reading, result.report->key ? &*result.report->key : nullptr);
        reading.from_file = result.report->interpolation_from_file();
    } else {
        const auto result = host_.call(operators::op::camera_key{.frame = static_cast<long long>(reading.key_frame)});
        if (!a_curve_call_landed(result, &reading.problem))
            return reading;
        if (!result.report) {
            reading.problem = mmdm::gui::tr("curve.no_key").arg(reading.key_frame).toStdString();
            return reading;
        }
        reading.records = static_cast<int>(result.report->records);
        if (!result.report->found()) {
            reading.problem = mmdm::gui::tr("curve.no_key").arg(reading.key_frame).toStdString();
            return reading;
        }
        if (reading.records != 1) {
            reading.problem = mmdm::gui::tr("curve.ambiguous").arg(reading.records).toStdString();
            return reading;
        }
        read_camera_channels(&reading, result.report->key ? &*result.report->key : nullptr);
    }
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
    const char *phase_name = operators::curve_phase_name(phase);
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
    if (four_curves) {
        operators::BoneCurves given{};
        if (hold)
            give_the_curves(given, reading, channel, numbers, all);
        const auto result = call(operators::op::_hold_bone_curve{
            .phase = phase_name,
            .frame = static_cast<long long>(reading.key_frame),
            .bone = reading.name,
            .model = model_identity_optional(reading.model_identity),
            .interpolation = curves_optional(hold, given),
        });
        return a_curve_call_landed(result, problem);
    }
    operators::CameraCurves given{};
    if (hold)
        give_the_curves(given, reading, channel, numbers, all);
    const auto result = call(operators::op::_hold_camera_curve{
        .phase = phase_name,
        .frame = static_cast<long long>(reading.key_frame),
        .interpolation = curves_optional(hold, given),
    });
    return a_curve_call_landed(result, problem);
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
    if (four_curves) {
        operators::BoneCurves given{};
        give_the_curves(given, reading, channel, numbers, all);
        const auto result = call(operators::op::motion_set_key{
            .name = reading.name,
            .frame = static_cast<long long>(reading.key_frame),
            .interpolation = operators::Optional<operators::BoneCurves>(given),
            .model = model_identity_optional(reading.model_identity),
        });
        return a_curve_call_landed(result, problem);
    }
    operators::CameraCurves given{};
    give_the_curves(given, reading, channel, numbers, all);
    const auto result = call(operators::op::camera_set_key{
        .frame = static_cast<long long>(reading.key_frame),
        .interpolation = operators::Optional<operators::CameraCurves>(given),
    });
    return a_curve_call_landed(result, problem);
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

void MainWindow::tell_curve(const TheProjection &, const TheProjection &now) {
    published_.curve = now.curve;
    if (properties_ != nullptr)
        properties_->show_curve(now.curve);
}

}
}
