#include "core/edit_data.h"
#include "core/log_line.h"
#include "core/merkle.h"
#include "host_next/session_host.h"
#include "operators_next/derived_store.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/answer.h"
#include "operators_next/door.h"
#include "operators_next/history_family.h"
#include "operators_next/state.h"
#include "operators_next/rig_family.h"
#include "operators_next/row_model.h"
#include "operators_next/state_family.h"
#include "session/frame_cells.h"
#include "session/undo.h"
#include "session/view.h"
#include "session/view_write.h"
#include "session_next/session.h"

#include <cstddef>
#include <cstdio>
#include <string>

namespace {

using mmdm::CameraTrackValue;
using mmdm::EditData;
using mmdm::Identity;
using mmdm::operators::AnswerShape;
using mmdm::operators::AnswerWith;
using mmdm::operators::CallStatus;
using mmdm::operators::OperatorResult;
using mmdm::operators::Params;
using mmdm::session::EditStack;
using mmdm::session::Session;
using mmdm::session::View;

int failures = 0;
int steps = 0;

void check(bool ok, const std::string &what) {
    std::printf("[%s] %s\n", ok ? " ok " : "FAIL", what.c_str());
    if (!ok)
        failures++;
}

const char *shape_name(AnswerShape shape) {
    switch (shape) {
    case AnswerShape::None:
        return "None";
    case AnswerShape::Text:
        return "Text";
    case AnswerShape::State:
        return "State";
    case AnswerShape::RowModel:
        return "RowModel";
    case AnswerShape::Switches:
        return "Switches";
    case AnswerShape::Handles:
        return "Handles";
    case AnswerShape::Timeline:
        return "Timeline";
    case AnswerShape::Properties:
        return "Properties";
    case AnswerShape::Appearance:
        return "Appearance";
    case AnswerShape::Evidence:
        return "Evidence";
    case AnswerShape::Digest:
        return "Digest";
    case AnswerShape::ExportProgress:
        return "ExportProgress";
    case AnswerShape::RenderDevice:
        return "RenderDevice";
    }
    return "Unknown";
}

const char *yes_no(bool value) { return value ? "yes" : "no"; }

//   The instrument reads the answer's own text instead of keeping a second copy of the cells beside it: the text is
//   the answer.
std::string text_cell(const std::string &text, const char *name) {
    const std::string key = std::string("\"") + name + "\":\"";
    const std::size_t at = text.find(key);
    if (at == std::string::npos)
        return std::string("-");
    const std::size_t from = at + key.size();
    const std::size_t to = text.find('"', from);
    return to == std::string::npos ? std::string("-") : text.substr(from, to - from);
}

std::string number_cell(const std::string &text, const char *name) {
    const std::string key = std::string("\"") + name + "\":";
    const std::size_t at = text.find(key);
    if (at == std::string::npos)
        return std::string("-");
    const std::size_t from = at + key.size();
    const std::size_t to = text.find_first_of(",}", from);
    return to == std::string::npos ? std::string("-") : text.substr(from, to - from);
}

std::string array_cell(const std::string &text, const char *name) {
    const std::string key = std::string("\"") + name + "\":[";
    const std::size_t at = text.find(key);
    if (at == std::string::npos)
        return std::string("-");
    const std::size_t from = at + key.size() - 1;
    const std::size_t to = text.find(']', from);
    return to == std::string::npos ? std::string("-") : text.substr(from, to - from + 1);
}

bool truth_cell(const std::string &text, const char *name) {
    return text.find(std::string("\"") + name + "\":true") != std::string::npos;
}

int next_step() { return ++steps; }

//   One line per call: the name it was made by, the shape it answered with, how the door judged it, the cells this
//   run names as that reading's key, and the answer's own text.
void say_reading(int step, const char *name, CallStatus status, const OperatorResult &answer) {
    const std::string why = answer.refusal.empty() ? std::string("-") : answer.refusal;
    std::printf("step=%d reading name=%s shape=%s door=%s ok=%s refused=%s refusal=\"%s\" text=%s\n", step, name,
                shape_name(answer.reading.shape), mmdm::operators::call_status_text(status, answer.ok).c_str(),
                yes_no(answer.ok), yes_no(answer.refused), why.c_str(), answer.reading.text.c_str());
}

OperatorResult ask_with(mmdm::host::SessionHost &host, const char *name, const Params &params) {
    OperatorResult answer;
    const CallStatus status = host.call(name, params, answer);
    say_reading(next_step(), name, status, answer);
    check(status == CallStatus::Ran, std::string("the door ran '") + name + "'");
    return answer;
}

OperatorResult ask(mmdm::host::SessionHost &host, const char *name) { return ask_with(host, name, Params()); }

std::string identity_prefix(const Identity &identity) { return identity.hex().substr(0, 16); }

std::string identity_cells(const Session &the_session) {
    return "view_identity=" + the_session.view().identity().hex() +
           " edit_identity=" + the_session.edit().identity().hex() +
           " history_cell=" + the_session.history().history_cell_identity().hex();
}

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

void say_store(int step, const char *when) {
    const mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    std::printf("step=%d store when=%s held_bytes=%lld budget_bytes=%lld frames=%zu\n", step, when, store.held_bytes(),
                store.budget_bytes, store.frames.size());
}

}

int main() {
    std::printf("instrument: one session, one host, the readings, one landing and one settle, on the new layers\n");

    const Identity the_known_save_point = [] {
        Identity identity;
        identity.bytes.fill(0x12);
        return identity;
    }();
    const std::string the_known_project_path = "instrument/project.mmdm";
    mmdm::operators::the_state().save_point.identity = the_known_save_point;
    mmdm::operators::the_state().project_path = the_known_project_path;

    mmdm::operators::register_the_state_family();
    mmdm::operators::register_the_rows_family();
    mmdm::operators::register_the_rig_family();
    mmdm::operators::register_the_history_family();
    {
        std::string names;
        for (const std::string &one : mmdm::operators::Registry::instance().names())
            names += (names.empty() ? "" : ",") + one;
        std::printf("registry names=%s\n", names.c_str());
        check(mmdm::operators::Registry::instance().find("state") != nullptr, "the registry holds 'state'");
    }

    //   The three writers of the history, and the face each of them declares: the face is read off the answer type
    //   of its own implementation, so this line is the registration and the type saying the same thing.
    for (const char *name : {"push_checkpoint", "undo", "redo"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        check(registered != nullptr, std::string("the registry holds '") + name + "'");
        if (registered == nullptr)
            continue;
        const mmdm::operators::Writes face = registered->declaration.writes;
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
    }

    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    std::printf("session %s models=%zu\n", identity_cells(host.the_session()).c_str(),
                host.the_session().edit().models());
    check(host.the_session().edit().models() == 0, "the session this run made holds no model");

    mmdm::operators::Operator write_the_view{"instrument_move_the_cursor",
                                             mmdm::operators::OperatorVisibility::Internal};
    write_the_view.set_the_implementation(the_cursor_moves);
    write_the_view.summary = "the instrument's own write of the view's cursor";
    check(mmdm::operators::add_operator(write_the_view), "the registry took the temporary view-writing operator");
    mmdm::operators::Operator write_the_edit_data{"instrument_rewrite_the_camera_source",
                                                  mmdm::operators::OperatorVisibility::Internal};
    write_the_edit_data.set_the_implementation(the_edit_data_moves);
    write_the_edit_data.summary = "the instrument's own write of the edit data";
    write_the_edit_data.params = {
        mmdm::operators::OperatorParam{"leave_it_alone", false,
                                       "hand the value back as it was, so the scope closes on a value that did not"
                                       " move",
                                       "", mmdm::operators::ParamType::Switch, false}};
    check(mmdm::operators::add_operator(write_the_edit_data), "the registry took the temporary edit-writing operator");

    {
        const mmdm::operators::Operator *registered =
            mmdm::operators::Registry::instance().find("instrument_move_the_cursor");
        const bool there = registered != nullptr;
        check(there, "the temporary operator is in the registry by name");
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=instrument_move_the_cursor document=%s view=%s history=%s\n", yes_no(face.document),
                    yes_no(face.view), yes_no(face.history));
        check(face.view && !face.document && !face.history,
              "the face was read off the answer's own type: it writes the view and nothing else");
    }

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        const OperatorResult state = ask(host, "state");
        const std::string state_text = state.reading.text;
        const std::string save_point = text_cell(state_text, "save_point");
        const std::string project_path = text_cell(state_text, "project_path");
        const bool dirty = truth_cell(state_text, "dirty");
        std::printf("step=%d state-cells save_point=%s project_path=%s dirty=%s\n", next_step(), save_point.c_str(),
                    project_path.c_str(), yes_no(dirty));
        check(save_point == the_known_save_point.hex(), "the state answer carries the save point this run wrote");
        check(project_path == the_known_project_path, "the state answer carries the project path this run wrote");
        check(dirty, "the state answer says the value moved since that save point");

        const OperatorResult rows_first = ask(host, "row_model");
        std::printf("step=%d row-model-cells has_model=%s rows_total=%s camera_rows=%s roots=%s\n", next_step(),
                    yes_no(truth_cell(rows_first.reading.text, "has_model")),
                    number_cell(rows_first.reading.text, "rows_total").c_str(),
                    number_cell(rows_first.reading.text, "camera_rows").c_str(),
                    array_cell(rows_first.reading.text, "roots").c_str());
        check(!truth_cell(rows_first.reading.text, "has_model"),
              "the row model of the empty session says it holds no model");
        check(number_cell(rows_first.reading.text, "rows_total") == "1" &&
                  number_cell(rows_first.reading.text, "camera_rows") == "1",
              "the row model of the empty session is the scene's camera lane and nothing else");
        ask(host, "row_model");
        const mmdm::operators::DerivedStore::RowModelSlot &held_rows = mmdm::operators::the_derived_store().row_model;
        std::printf("step=%d row-model-builds builds=%lld rows=%zu\n", next_step(), held_rows.builds,
                    held_rows.rows.rows.size());
        check(held_rows.builds == 1, "two row model readings spelled the rows once: the store answered the second");

        //   The key, forged from outside: one cell of it moves and the store has to spell the rows again.
        mmdm::operators::the_derived_store().row_model.assets = "forged-by-this-run";
        ask(host, "row_model");
        std::printf("step=%d row-model-builds after-forge=%lld\n", next_step(),
                    mmdm::operators::the_derived_store().row_model.builds);
        check(mmdm::operators::the_derived_store().row_model.builds == 2,
              "a forged key cell made the store spell the rows again");

        //   The rig readings: a session with no model has no pose, no family to draw and no skeleton to write, and each
        //   of them says which of those it is missing instead of answering zeros.
        const OperatorResult properties = ask(host, "properties");
        std::printf("step=%d properties-cells pose_ok=%s problem=%s\n", next_step(),
                    yes_no(truth_cell(properties.reading.text, "ok")),
                    text_cell(properties.reading.text, "problem").c_str());
        check(!truth_cell(properties.reading.text, "ok"), "the properties reading of an empty session answers no pose");
        check(text_cell(properties.reading.text, "problem") != "-", "the pose says why it is not there");

        Params the_pixels;
        the_pixels["width"] = "800";
        the_pixels["height"] = "600";
        const OperatorResult handles = ask_with(host, "handles", the_pixels);
        std::printf("step=%d handles-cells families_drawn=%s camera_gizmo_ok=%s camera_gizmo_pixel=%s\n", next_step(),
                    number_cell(handles.reading.text, "families_drawn").c_str(),
                    yes_no(truth_cell(handles.reading.text, "camera_gizmo_ok")),
                    array_cell(handles.reading.text, "camera_gizmo_pixel").c_str());
        check(number_cell(handles.reading.text, "families_drawn") == "0",
              "the handles of a session with no model draw no family");
        check(truth_cell(handles.reading.text, "camera_gizmo_ok"),
              "the camera gizmo answers a pixel when the call carried a pixel pair");
        const OperatorResult handles_without_pixels = ask(host, "handles");
        std::printf("step=%d handles-cells camera_gizmo_problem=%s\n", next_step(),
                    text_cell(handles_without_pixels.reading.text, "camera_gizmo_problem").c_str());
        check(!truth_cell(handles_without_pixels.reading.text, "camera_gizmo_ok"),
              "the camera gizmo answers no pixel when the call carried none");
        check(text_cell(handles_without_pixels.reading.text, "camera_gizmo_problem").size() > 4,
              "the camera gizmo names the pixel pair it did not get instead of guessing one");

        const OperatorResult graph = ask(host, "ik_graph");
        check(graph.refused, "the graph reading of a session with no model is refused by name");

        Params the_product;
        the_product["output"] = "build/test-tmp/instrument/bones.jsonl";
        const OperatorResult bones = ask_with(host, "dump_bones", the_product);
        check(bones.refused, "the bone exit of a session with no model is refused by name");

        ask(host, "model_usage");
        ask(host, "model_usage");
        std::printf("step=%d rig-evaluations changes=%lld\n", next_step(),
                    mmdm::operators::the_derived_store().rig.changes);
        check(mmdm::operators::the_derived_store().rig.changes == 1,
              "two model usage readings asked the rig for one pose: the store answered the second");

        //   The key, forged from outside: one cell of it moves and the rig has to evaluate again.
        mmdm::operators::the_derived_store().rig.frame = 999;
        ask(host, "model_usage");
        std::printf("step=%d rig-evaluations after-forge=%lld\n", next_step(),
                    mmdm::operators::the_derived_store().rig.changes);
        check(mmdm::operators::the_derived_store().rig.changes == 2, "a forged key cell made the rig evaluate again");

        ask(host, "phases");

        const OperatorResult appearance_before = ask(host, "appearance");
        const std::string view_before = host.the_session().view().identity().hex();
        const std::string edit_before = host.the_session().edit().identity().hex();
        const std::string history_before = host.the_session().history().history_cell_identity().hex();
        const std::string view_key_before = text_cell(appearance_before.reading.text, "view_key");
        std::printf("step=%d appearance-cells when=before view_key=%s frame=%s\n", next_step(), view_key_before.c_str(),
                    number_cell(appearance_before.reading.text, "frame").c_str());

        ask(host, "evidence");

        std::printf("step=%d landing when=before %s\n", next_step(), identity_cells(host.the_session()).c_str());
        const OperatorResult landed = ask(host, "instrument_move_the_cursor");
        std::printf("step=%d landing when=after %s\n", next_step(), identity_cells(host.the_session()).c_str());
        check(host.the_session().view().identity().hex() != view_before, "the landing replaced the view cell it wrote");
        check(host.the_session().edit().identity().hex() == edit_before,
              "the landing moved the edit data over unwritten");
        check(host.the_session().history().history_cell_identity().hex() == history_before,
              "the landing moved the history over unwritten");

        const OperatorResult appearance_after = ask(host, "appearance");
        const std::string view_key_after = text_cell(appearance_after.reading.text, "view_key");
        std::printf("step=%d appearance-cells when=after view_key=%s frame=%s\n", next_step(), view_key_after.c_str(),
                    number_cell(appearance_after.reading.text, "frame").c_str());
        check(view_key_after == host.the_session().view().picture_key().hex(),
              "the second appearance reading answers the view the landing wrote");
        check(view_key_after != view_key_before, "the second appearance reading is not the first one");

        //   The rows are the cheapest cell this store rebuilds, so the settle below pays with them first: this run
        //   empties that cell too, and what is left to drop is the notebook it noted two entries in.
        mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
        store.frames.clear();
        store.row_model = mmdm::operators::DerivedStore::RowModelSlot{};
        const long long the_budget = store.held_bytes();
        store.budget_bytes = the_budget;
        store.frames[0] = mmdm::session::TimelineFrameState{};
        store.frames[1] = mmdm::session::TimelineFrameState{};
        say_store(next_step(), "before");
        check(store.held_bytes() > store.budget_bytes, "the store holds more than its budget before the scope closes");
        check(store.frames.size() == 2, "the store's notebook holds the two entries this run noted");
    }

    say_store(next_step(), "after");
    {
        const mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
        check(store.frames.empty(), "the outermost close dropped the notebook entries");
        check(store.held_bytes() <= store.budget_bytes, "the outermost close settled the store to its budget");
    }

    //   The history's three writers, one scope at a time: a call that is its own outermost scope is one step, a
    //   script's writes close as one step, a scope that lands the value it started from is no step, and undo and redo
    //   move the cursor and leave the view alone.
    {
        std::printf("step=%d history when=start edit=%s depth=%zu cursor=%zu\n", next_step(),
                    identity_prefix(host.the_session().edit().identity()).c_str(), host.the_session().history().depth(),
                    host.the_session().history().cursor());
        check(host.the_session().history().depth() == 0, "the history this run starts on holds no step");

        ask(host, "instrument_rewrite_the_camera_source");
        std::printf("step=%d history when=after-one-call edit=%s depth=%zu cursor=%zu\n", next_step(),
                    identity_prefix(host.the_session().edit().identity()).c_str(), host.the_session().history().depth(),
                    host.the_session().history().cursor());
        check(host.the_session().history().depth() == 1, "a call that is its own outermost scope pushed one cell");
        check(host.the_session().history().history_cell_identity().hex() == host.the_session().edit().identity().hex(),
              "the cell the cursor now names is the value that call landed");

        Params the_same_value;
        the_same_value["leave_it_alone"] = "on";
        const std::string edit_before_the_same_value = host.the_session().edit().identity().hex();
        ask_with(host, "instrument_rewrite_the_camera_source", the_same_value);
        std::printf("step=%d history when=after-a-value-that-did-not-move edit=%s depth=%zu cursor=%zu\n", next_step(),
                    identity_prefix(host.the_session().edit().identity()).c_str(), host.the_session().history().depth(),
                    host.the_session().history().cursor());
        check(host.the_session().edit().identity().hex() == edit_before_the_same_value,
              "the instrument handed the value back as it was");
        check(host.the_session().history().depth() == 1, "a scope that landed the value it started from is no step");

        {
            mmdm::operators::OperatorDoor::Scope the_script;
            ask(host, "instrument_rewrite_the_camera_source");
            ask(host, "instrument_rewrite_the_camera_source");
            const OperatorResult no_step = ask(host, "undo");
            check(no_step.refused, "a script that wrote and has not closed has no step to undo");
            std::printf("step=%d history when=in-the-script edit=%s depth=%zu cursor=%zu\n", next_step(),
                        identity_prefix(host.the_session().edit().identity()).c_str(),
                        host.the_session().history().depth(), host.the_session().history().cursor());
            check(host.the_session().history().depth() == 1, "a script's writes are not steps while it is open");
        }
        std::printf("step=%d history when=after-the-script edit=%s depth=%zu cursor=%zu\n", next_step(),
                    identity_prefix(host.the_session().edit().identity()).c_str(), host.the_session().history().depth(),
                    host.the_session().history().cursor());
        check(host.the_session().history().depth() == 2, "a script's two writes closed as one step");

        const std::string view_before_the_steps = host.the_session().view().identity().hex();
        const std::string edit_before_the_undo = host.the_session().edit().identity().hex();
        ask(host, "undo");
        std::printf("step=%d history when=undone edit=%s depth=%zu cursor=%zu\n", next_step(),
                    identity_prefix(host.the_session().edit().identity()).c_str(), host.the_session().history().depth(),
                    host.the_session().history().cursor());
        check(host.the_session().history().depth() == 2, "undo moved the cursor and not the number of steps");
        check(host.the_session().history().cursor() == 1, "undo stepped the cursor back one cell");
        check(host.the_session().edit().identity().hex() != edit_before_the_undo,
              "undo landed the cell the cursor now names");
        check(host.the_session().history().history_cell_identity().hex() == host.the_session().edit().identity().hex(),
              "after an undo the value and the cell the cursor names are one value");
        check(host.the_session().view().identity().hex() == view_before_the_steps, "undo wrote no view");

        ask(host, "redo");
        std::printf("step=%d history when=redone edit=%s depth=%zu cursor=%zu\n", next_step(),
                    identity_prefix(host.the_session().edit().identity()).c_str(), host.the_session().history().depth(),
                    host.the_session().history().cursor());
        check(host.the_session().history().cursor() == 2, "redo stepped the cursor forward one cell");
        check(host.the_session().edit().identity().hex() == edit_before_the_undo,
              "redo put back the value the undo took away");
        check(host.the_session().view().identity().hex() == view_before_the_steps, "redo wrote no view");

        const OperatorResult nothing_to_redo = ask(host, "redo");
        check(nothing_to_redo.refused, "redo at the top of the history has nothing to redo");
        std::printf("step=%d history when=after-nothing-to-redo edit=%s depth=%zu cursor=%zu\n", next_step(),
                    identity_prefix(host.the_session().edit().identity()).c_str(), host.the_session().history().depth(),
                    host.the_session().history().cursor());
        check(host.the_session().history().depth() == 2, "a refused step did not push or move anything");
        check(host.the_session().history().cursor() == 2, "a refused step left the cursor where it stood");
    }

    std::printf("instrument done steps=%d failures=%d\n", steps, failures);
    if (failures == 0)
        return 0;
    std::printf("[FAIL] instrument: %d step(s) reported failure\n", failures);
    return 2;
}
