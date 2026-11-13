#include "probes/probe.h"
#include "probes/probe_the_account.h"
#include "probes/probe_the_batch.h"
#include "probes/probe_the_digest.h"
#include "probes/probe_the_edit_writes.h"
#include "probes/probe_the_fold.h"
#include "probes/probe_the_gesture_writes.h"
#include "probes/probe_the_gizmo.h"
#include "probes/probe_the_graphs.h"
#include "probes/probe_the_history.h"
#include "probes/probe_the_ledger.h"
#include "probes/probe_the_loaders.h"
#include "probes/probe_the_motion_loaders.h"
#include "probes/probe_the_picture.h"
#include "probes/probe_the_rig.h"
#include "probes/probe_the_rows.h"
#include "probes/probe_the_scene.h"
#include "probes/probe_the_state.h"
#include "probes/probe_the_view_writes.h"
#include "probes/probe_the_world.h"
#include "probes/probe_the_writes.h"

namespace {

//   The temporary operator this run registers: it writes the view's cursor and nothing else, so the face the landing
//   acts on is the one its own answer type names. The new view comes from the view's own write door and not from a
//   constructor with one argument per cell: a cell added to the view then costs this instrument nothing.
AnswerWith<View> the_cursor_moves(const Params &, const EditData &, const View &view, const EditStack &) {
    AnswerWith<View> answer;
    answer.view() = mmdm::session::write_the_cursor(view, view.cursor() + 1);
    answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok,
                                        "instrument: the cursor moved by one frame; this call wrote the view and"
                                        " nothing else"));
    return answer;
}

//   The instrument's own write of the edit data: the timeline's start frame moves by one and nothing else, so a
//   scope that runs this call is a scope that moved the value. The leave_it_alone switch hands the value it was given
//   back instead, so a scope can close on a value that did not move.
AnswerWith<EditData> the_edit_data_moves(const Params &params, const EditData &document, const View &,
                                         const EditStack &) {
    AnswerWith<EditData> answer;
    if (mmdm::operators::param_named(params, "leave_it_alone")) {
        answer.edit() = document;
        answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok, "instrument: the value was handed back as it was;"
                                                                " this call wrote the edit data and moved"
                                                                " nothing"));
        return answer;
    }
    const mmdm::TimelineValue timeline = document.project().timeline();
    const mmdm::TimelineValue moved(timeline.start_frame() + 1, timeline.fps(), timeline.end_pinned(),
                                    timeline.pinned_end());
    answer.edit() = EditData(document.model_slots(), document.order(),
                             CameraTrackValue(document.camera_source(), document.camera_keys()),
                             mmdm::the_project_with_the_timeline(document.project(), moved));
    answer.log.assign(1, mmdm::log_line(mmdm::LogLevel::Ok, "instrument: the timeline's start frame moved by one;"
                                                            " this call wrote the edit data and nothing else"));
    return answer;
}

}

int main() {
    std::printf("instrument: one probe per family, each on a host of its own, on the new layers\n");

    mmdm::operators::register_the_state_family();
    mmdm::operators::register_the_rows_family();
    mmdm::operators::register_the_rig_family();
    mmdm::operators::register_the_digest_family();
    mmdm::operators::register_the_ledger_family();
    mmdm::operators::register_the_history_family();
    mmdm::operators::register_the_writing_family();
    mmdm::operators::register_the_loaders_family();
    mmdm::operators::register_the_scene_family();
    mmdm::operators::register_the_edit_writes_family();
    register_the_graphs_families();
    mmdm::operators::register_the_frame_family();
    mmdm::operators::register_the_view_writes();
    mmdm::operators::register_the_picture_family();
    mmdm::operators::register_the_gesture_writes();
    mmdm::operators::register_the_takeover_writes();
    {
        std::string names;
        for (const std::string &one : mmdm::operators::Registry::instance().names())
            names += (names.empty() ? "" : ",") + one;
        std::printf("registry names=%s\n", names.c_str());
    }

    mmdm::operators::Operator write_the_view{"instrument_move_the_cursor",
                                             mmdm::operators::OperatorVisibility::Internal};
    write_the_view.set_the_implementation(the_cursor_moves);
    write_the_view.summary = "the instrument's own write of the view's cursor";
    mmdm::operators::add_operator(write_the_view);

    mmdm::operators::Operator write_the_edit_data{"instrument_rewrite_the_camera_source",
                                                  mmdm::operators::OperatorVisibility::Internal};
    write_the_edit_data.set_the_implementation(the_edit_data_moves);
    write_the_edit_data.summary = "the instrument's own write of the edit data";
    write_the_edit_data.params = {
        mmdm::operators::OperatorParam{"leave_it_alone", false,
                                       "hand the value back as it was, so the scope closes on a value that did not"
                                       " move",
                                       "", mmdm::operators::ParamType::Switch, false}};
    mmdm::operators::add_operator(write_the_edit_data);
    register_the_edit_writes_doors();

    register_the_gizmo_doors();

    register_the_picture_doors();
    register_the_gesture_writes_doors();

    std::array<Probe, 20> probes;
    probe_the_state(probes[0]);
    probe_the_rows(probes[1]);
    probe_the_rig(probes[2]);
    probe_the_digest(probes[3]);
    probe_the_ledger(probes[4]);
    probe_the_history(probes[5]);
    probe_the_loaders(probes[6]);
    probe_the_writes(probes[7]);
    probe_the_scene(probes[8]);
    probe_the_view_writes(probes[9]);
    probe_the_world(probes[10]);
    probe_the_edit_writes(probes[11]);
    probe_the_gizmo(probes[12]);
    probe_the_graphs(probes[13]);
    probe_the_picture(probes[14]);
    probe_the_motion_loaders(probes[15]);
    probe_the_gesture_writes(probes[16]);
    probe_the_fold(probes[17]);
    probe_the_account(probes[18]);
    probe_the_batch(probes[19]);

    int steps = 0;
    int failures = 0;
    for (const Probe &probe : probes) {
        steps += probe.steps();
        failures += probe.failures();
    }
    std::printf("instrument done steps=%d failures=%d\n", steps, failures);
    if (failures == 0)
        return 0;
    std::printf("[FAIL] instrument: %d step(s) reported failure\n", failures);
    return 2;
}
