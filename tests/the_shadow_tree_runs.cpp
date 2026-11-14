#include "probes/probe.h"
#include "probes/probe_the_batch.h"
#include "probes/probe_the_fold.h"
#include "probes/probe_the_gesture_writes.h"
#include "probes/probe_the_gizmo.h"
#include "probes/probe_the_graphs.h"
#include "probes/probe_the_loaders.h"
#include "probes/probe_the_motion_loaders.h"
#include "probes/probe_the_picture.h"
#include "probes/probe_the_rig.h"
#include "probes/probe_the_rows.h"
#include "probes/probe_the_scene.h"
#include "probes/probe_the_view_writes.h"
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

//   The one view cell this run writes for itself besides the cursor: which model the selection stands on. The model's
//   identity is only known after add_model has landed, so a probe stands the selection on it with this door, the same
//   way it writes the cursor; a key it deletes is selected with the product's own select_key.
AnswerWith<View> the_selection_stands_on_the_first_model(const Params &, const EditData &edit, const View &view,
                                                         const EditStack &) {
    AnswerWith<View> answer;
    answer.view() = view;
    if (edit.model_at(0) == nullptr)
        return answer;
    const int identity = edit.model_at(0)->model_identity();
    const mmdm::session::Selection selection =
        mmdm::session::the_selection_on_the_model(view.selection(), identity);
    answer.view() = mmdm::session::write_the_selection(view, selection);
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

    mmdm::operators::Operator stand_on_the_model{"instrument_stand_on_the_first_model",
                                                 mmdm::operators::OperatorVisibility::Internal};
    stand_on_the_model.set_the_implementation(the_selection_stands_on_the_first_model);
    stand_on_the_model.summary = "the instrument's own write of the view: the selection stands on the first model";
    mmdm::operators::add_operator(stand_on_the_model);

    register_the_gizmo_doors();
    register_the_picture_doors();
    register_the_gesture_writes_doors();

    std::array<Probe, 13> probes;
    probe_the_rows(probes[0]);
    probe_the_rig(probes[1]);
    probe_the_loaders(probes[2]);
    probe_the_writes(probes[3]);
    probe_the_scene(probes[4]);
    probe_the_view_writes(probes[5]);
    probe_the_gizmo(probes[6]);
    probe_the_graphs(probes[7]);
    probe_the_picture(probes[8]);
    probe_the_motion_loaders(probes[9]);
    probe_the_gesture_writes(probes[10]);
    probe_the_fold(probes[11]);
    probe_the_batch(probes[12]);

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
