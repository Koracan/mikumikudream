#include "core/display_options.h"
#include "core/edit_data.h"
#include "core/edit_values.h"
#include "core/key_types.h"
#include "core/persistent_vector.h"
#include "core/project_value.h"
#include "core/log_line.h"
#include "core/merkle.h"
#include "host_next/session_host.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/digest_family.h"
#include "operators_next/edit_writes.h"
#include "operators_next/door.h"
#include "operators_next/frame_family.h"
#include "operators_next/history_family.h"
#include "operators_next/ledger_family.h"
#include "operators_next/loaders_family.h"
#include "operators_next/operator.h"
#include "operators_next/picture.h"
#include "operators_next/registry.h"
#include "operators_next/rig_family.h"
#include "operators_next/row_model.h"
#include "operators_next/scene_family.h"
#include "operators_next/state.h"
#include "operators_next/state_family.h"
#include "operators_next/view_writes.h"
#include "operators_next/values.h"
#include "operators_next/writing_family.h"
#include "the_gizmo_probe.h"
#include "the_graphs_probe.h"
#include "the_probe.h"
#include "session/frame_cells.h"
#include "session/undo.h"
#include "session/view.h"
#include "session/view_write.h"
#include "session_next/session.h"

#include <array>
#include <cstddef>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <system_error>
#include <vector>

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

//   The state answer is one object, it names no cell that says the same thing twice, and the cell this layer appends
//   (the save point) is in it: a cut that quietly stopped cutting shows up in the second line of this reading.
void check_the_state_cells(Probe &probe, const OperatorResult &answer) {
    const std::string &text = answer.reading.text;
    const bool one_object = text.size() >= 2 && text.front() == '{' && text.back() == '}';
    const bool no_load_end = text.find("\"load_end\"") == std::string::npos;
    const bool the_save_point = text.find("\"save_point\"") != std::string::npos;
    std::printf("state-cells-shape one_object=%s no_load_end=%s save_point=%s\n", yes_no(one_object),
                yes_no(no_load_end), yes_no(the_save_point));
    probe.check(one_object, "the state answer's text is one object");
    probe.check(no_load_end, "the state answer names no load_end cell");
    probe.check(the_save_point, "the state answer carries the save point this layer appends");
}

//   The state probe: the cells the state reading answers with, on a host of its own. It writes the two cells this
//   layer owns before it asks, so the reading has a save point and a project path to name; a probe that opens a session
//   later overwrites those two for itself.
void probe_the_state(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("state", host.the_session());

    const Identity the_known_save_point = [] {
        Identity identity;
        identity.bytes.fill(0x12);
        return identity;
    }();
    const std::string the_known_project_path = "instrument/project.mmdm";
    mmdm::operators::the_state().save_point.identity = the_known_save_point;
    mmdm::operators::the_state().project_path = the_known_project_path;

    const OperatorResult state = probe.ask(host, "state");
    const std::string state_text = state.reading.text;
    const std::string save_point = probe.text_cell(state_text, "save_point");
    const std::string project_path = probe.text_cell(state_text, "project_path");
    const bool dirty = probe.truth_cell(state_text, "dirty");
    std::printf("step=%d state-cells save_point=%s project_path=%s dirty=%s\n", probe.next_step(), save_point.c_str(),
                project_path.c_str(), yes_no(dirty));
    probe.check(save_point == the_known_save_point.hex(), "the state answer carries the save point this run wrote");
    check_the_state_cells(probe, state);
    probe.check(project_path == the_known_project_path, "the state answer carries the project path this run wrote");
    probe.check(dirty, "the state answer says the value moved since that save point");

    probe.say_done("state");
}

//   The rows probe: the panel's rows, read twice from one host and once more after the store's key is forged from
//   outside. It empties the row-model cell before it starts, so the build count it checks is its own and not a counter
//   an earlier probe left behind.
void probe_the_rows(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("rows", host.the_session());

    mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    store.row_model = mmdm::operators::DerivedStore::RowModelSlot{};

    const OperatorResult rows_first = probe.ask(host, "row_model");
    std::printf("step=%d row-model-cells has_model=%s rows_total=%s camera_rows=%s roots=%s\n", probe.next_step(),
                yes_no(probe.truth_cell(rows_first.reading.text, "has_model")),
                probe.number_cell(rows_first.reading.text, "rows_total").c_str(),
                probe.number_cell(rows_first.reading.text, "camera_rows").c_str(),
                probe.array_cell(rows_first.reading.text, "roots").c_str());
    probe.check(!probe.truth_cell(rows_first.reading.text, "has_model"),
                "the row model of the empty session says it holds no model");
    probe.check(probe.number_cell(rows_first.reading.text, "rows_total") == "1" &&
                    probe.number_cell(rows_first.reading.text, "camera_rows") == "1",
                "the row model of the empty session is the scene's camera lane and nothing else");
    probe.ask(host, "row_model");
    const mmdm::operators::DerivedStore::RowModelSlot &held_rows = store.row_model;
    std::printf("step=%d row-model-builds builds=%lld rows=%zu\n", probe.next_step(), held_rows.builds,
                held_rows.rows.rows.size());
    probe.check(held_rows.builds == 1, "two row model readings spelled the rows once: the store answered the second");

    //   The key, forged from outside: one cell of it moves and the store has to spell the rows again.
    store.row_model.assets = "forged-by-this-run";
    probe.ask(host, "row_model");
    std::printf("step=%d row-model-builds after-forge=%lld\n", probe.next_step(), store.row_model.builds);
    probe.check(store.row_model.builds == 2, "a forged key cell made the store spell the rows again");

    probe.say_done("rows");
}

//   The rig probe: the readings of a session with no model, on a host of its own, and the one pose the store keeps.
//   It empties the rig cell before it starts, so the change count it checks is its own.
void probe_the_rig(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("rig", host.the_session());

    mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    store.rig = mmdm::operators::DerivedStore::RigSlot{};

    //   The rig readings: a session with no model has no pose, no family to draw and no skeleton to write, and each
    //   of them says which of those it is missing instead of answering zeros.
    const OperatorResult properties = probe.ask(host, "properties");
    std::printf("step=%d properties-cells pose_ok=%s problem=%s\n", probe.next_step(),
                yes_no(probe.truth_cell(properties.reading.text, "ok")),
                probe.text_cell(properties.reading.text, "problem").c_str());
    probe.check(!probe.truth_cell(properties.reading.text, "ok"),
                "the properties reading of an empty session answers no pose");
    probe.check(probe.text_cell(properties.reading.text, "problem") != "-", "the pose says why it is not there");

    Params the_pixels;
    the_pixels["width"] = "800";
    the_pixels["height"] = "600";
    const OperatorResult handles = probe.ask_with(host, "handles", the_pixels);
    std::printf("step=%d handles-cells families_drawn=%s camera_gizmo_ok=%s camera_gizmo_pixel=%s\n", probe.next_step(),
                probe.number_cell(handles.reading.text, "families_drawn").c_str(),
                yes_no(probe.truth_cell(handles.reading.text, "camera_gizmo_ok")),
                probe.array_cell(handles.reading.text, "camera_gizmo_pixel").c_str());
    probe.check(probe.number_cell(handles.reading.text, "families_drawn") == "0",
                "the handles of a session with no model draw no family");
    probe.check(probe.truth_cell(handles.reading.text, "camera_gizmo_ok"),
                "the camera gizmo answers a pixel when the call carried a pixel pair");
    const OperatorResult handles_without_pixels = probe.ask(host, "handles");
    std::printf("step=%d handles-cells camera_gizmo_problem=%s\n", probe.next_step(),
                probe.text_cell(handles_without_pixels.reading.text, "camera_gizmo_problem").c_str());
    probe.check(!probe.truth_cell(handles_without_pixels.reading.text, "camera_gizmo_ok"),
                "the camera gizmo answers no pixel when the call carried none");
    probe.check(probe.text_cell(handles_without_pixels.reading.text, "camera_gizmo_problem").size() > 4,
                "the camera gizmo names the pixel pair it did not get instead of guessing one");

    const OperatorResult graph = probe.ask(host, "ik_graph");
    probe.check(graph.refused, "the graph reading of a session with no model is refused by name");

    Params the_product;
    the_product["output"] = "build/test-tmp/instrument/bones.jsonl";
    const OperatorResult bones = probe.ask_with(host, "dump_bones", the_product);
    probe.check(bones.refused, "the bone exit of a session with no model is refused by name");

    probe.ask(host, "model_usage");
    probe.ask(host, "model_usage");
    std::printf("step=%d rig-evaluations changes=%lld\n", probe.next_step(), store.rig.changes);
    probe.check(store.rig.changes == 1,
                "two model usage readings asked the rig for one pose: the store answered the second");

    //   The key, forged from outside: one cell of it moves and the rig has to evaluate again.
    store.rig.frame = 999;
    probe.ask(host, "model_usage");
    std::printf("step=%d rig-evaluations after-forge=%lld\n", probe.next_step(), store.rig.changes);
    probe.check(store.rig.changes == 2, "a forged key cell made the rig evaluate again");

    probe.say_done("rig");
}

//   The digest probe: the content digest of the one scope this layer can answer, the two scopes it cannot, and the
//   timeline the document itself carries. The digits are compared against the identity the value was built with, so
//   the reading and the value are one fact and not two.
void probe_the_digest(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("digest", host.the_session());

    Params the_edit_scope;
    the_edit_scope["scope"] = "edit_data";
    const OperatorResult digest = probe.ask_with(host, "digest", the_edit_scope);
    const std::string edit_identity = host.the_session().edit().identity().hex();
    probe.check(probe.text_cell(digest.reading.text, "scope") == "edit_data",
                "the digest answer names the scope this call asked for");
    probe.check(probe.text_cell(digest.reading.text, "value") == edit_identity,
                "the edit-data digest is the identity the value was built with");

    const OperatorResult digest_again = probe.ask_with(host, "digest", the_edit_scope);
    probe.check(probe.text_cell(digest_again.reading.text, "value") == probe.text_cell(digest.reading.text, "value"),
                "the same value digests to the same 64 hex digits");

    Params the_batch_scope;
    the_batch_scope["scope"] = "viewport_batch";
    const OperatorResult no_batch = probe.ask_with(host, "digest", the_batch_scope);
    probe.check(no_batch.refused, "the digest of a batch this layer cannot assemble is refused by name");

    const OperatorResult timeline = probe.ask(host, "timeline");
    std::printf("step=%d timeline-cells start_frame=%s end_frame=%s fps=%s end_pinned=%s camera_keys=%s\n",
                probe.next_step(), probe.number_cell(timeline.reading.text, "start_frame").c_str(),
                probe.number_cell(timeline.reading.text, "end_frame").c_str(),
                probe.number_cell(timeline.reading.text, "fps").c_str(),
                yes_no(probe.truth_cell(timeline.reading.text, "end_pinned")),
                probe.number_cell(timeline.reading.text, "camera_keys").c_str());
    probe.check(probe.number_cell(timeline.reading.text, "start_frame") == "0" &&
                    probe.number_cell(timeline.reading.text, "end_frame") == "0",
                "the timeline of the empty session starts and ends at frame 0");
    probe.check(!probe.truth_cell(timeline.reading.text, "end_pinned"), "the empty session's end is not pinned");
    probe.check(probe.number_cell(timeline.reading.text, "camera_keys") == "0",
                "the empty session's camera track holds no key");

    const OperatorResult content = probe.ask_with(host, "content_digest", the_edit_scope);
    probe.check(probe.text_cell(content.reading.text, "value") == edit_identity,
                "the operator's own face names the same digest as the reading-shaped one");

    probe.say_done("digest");
}

//   The ledger probe: this layer's store account, read once and then asked to keep the cap it already has. The account
//   is compared cell by cell against the store itself, so the reading cannot drift from the thing it names.
void probe_the_ledger(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("ledger", host.the_session());

    mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    const long long held_before = store.held_bytes();
    const long long budget_before = store.budget_bytes;
    const OperatorResult ledger = probe.ask(host, "derived_store");
    std::printf("step=%d ledger-cells held_bytes=%s budget_bytes=%s frames_held=%s evidence_slots=%s\n",
                probe.next_step(), probe.number_cell(ledger.reading.text, "held_bytes").c_str(),
                probe.number_cell(ledger.reading.text, "budget_bytes").c_str(),
                probe.number_cell(ledger.reading.text, "frames_held").c_str(),
                probe.number_cell(ledger.reading.text, "evidence_slots").c_str());
    probe.check(probe.number_cell(ledger.reading.text, "held_bytes") == std::to_string(held_before),
                "the account names the bytes the store holds");
    probe.check(probe.number_cell(ledger.reading.text, "budget_bytes") == std::to_string(budget_before),
                "the account names the cap the store settles to");
    probe.check(probe.number_cell(ledger.reading.text, "frames_held") ==
                    std::to_string(static_cast<long long>(store.frames.size())),
                "the account names the notebook entries the store holds");
    probe.check(store.held_bytes() == held_before, "reading the account filled nothing and dropped nothing");

    Params the_same_cap;
    the_same_cap["bytes"] = std::to_string(budget_before);
    const OperatorResult cap = probe.ask_with(host, "derived_store_budget", the_same_cap);
    probe.check(probe.number_cell(cap.reading.text, "budget_bytes") == std::to_string(budget_before),
                "the cap this call named is the cap the account answers with");
    probe.check(store.held_bytes() == held_before && store.budget_bytes == budget_before,
                "a cap neither filled nor dropped a cell");

    probe.say_done("ledger");
}

//   The history probe: the three writers, one scope at a time, on a host of its own. A call that is its own outermost
//   scope is one step, a script's writes close as one step, a scope that lands the value it started from is no step,
//   and undo and redo move the cursor and leave the view alone. The checks name depths relative to the depth this host
//   starts on, so a host that starts with a step already pushes its first step at depth_at_start + 1.
void probe_the_history(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("history", host.the_session());

    //   The three writers of the history, and the face each of them declares: the face is read off the answer type of
    //   its own implementation, so this line is the registration and the type saying the same thing.
    for (const char *name : {"push_checkpoint", "undo", "redo"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        probe.check(registered != nullptr, std::string("the registry holds '") + name + "'");
        if (registered == nullptr)
            continue;
        const mmdm::operators::Writes face = registered->declaration.writes;
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(face.history, "the writer's face names the history it writes");
        probe.check(face.document == (std::string(name) != "push_checkpoint"),
                    "the writer writes the edit data unless it is the checkpoint");
    }

    {
        const mmdm::operators::Operator *registered =
            mmdm::operators::Registry::instance().find("instrument_rewrite_the_camera_source");
        const bool there = registered != nullptr;
        probe.check(there, "the temporary edit-writing operator is in the registry by name");
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=instrument_rewrite_the_camera_source document=%s view=%s history=%s\n",
                    yes_no(face.document), yes_no(face.view), yes_no(face.history));
        probe.check(face.document && !face.view && !face.history,
                    "the face was read off the answer's own type: it writes the edit data and nothing else");
    }

    const std::size_t depth_at_start = host.the_session().history().depth();
    const std::size_t cursor_at_start = host.the_session().history().cursor();
    std::printf("step=%d history when=start edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(), depth_at_start, cursor_at_start);

    probe.ask(host, "instrument_rewrite_the_camera_source");
    std::printf("step=%d history when=after-one-call edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().depth() == depth_at_start + 1,
                "a call that is its own outermost scope pushed one cell");
    probe.check(host.the_session().history().history_cell_identity().hex() ==
                    host.the_session().edit().identity().hex(),
                "the cell the cursor now names is the value that call landed");

    Params the_same_value;
    the_same_value["leave_it_alone"] = "on";
    const std::string edit_before_the_same_value = host.the_session().edit().identity().hex();
    probe.ask_with(host, "instrument_rewrite_the_camera_source", the_same_value);
    std::printf("step=%d history when=after-a-value-that-did-not-move edit=%s depth=%zu cursor=%zu\n",
                probe.next_step(), probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().edit().identity().hex() == edit_before_the_same_value,
                "the instrument handed the value back as it was");
    probe.check(host.the_session().history().depth() == depth_at_start + 1,
                "a scope that landed the value it started from is no step");

    {
        mmdm::operators::OperatorDoor::Scope the_script;
        probe.ask(host, "instrument_rewrite_the_camera_source");
        probe.ask(host, "instrument_rewrite_the_camera_source");
        const OperatorResult no_step = probe.ask(host, "undo");
        probe.check(no_step.refused, "a script that wrote and has not closed has no step to undo");
        std::printf("step=%d history when=in-the-script edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                    probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                    host.the_session().history().depth(), host.the_session().history().cursor());
        probe.check(host.the_session().history().depth() == depth_at_start + 1,
                    "a script's writes are not steps while it is open");
    }
    std::printf("step=%d history when=after-the-script edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().depth() == depth_at_start + 2, "a script's two writes closed as one step");

    const std::string view_before_the_steps = host.the_session().view().identity().hex();
    const std::string edit_before_the_undo = host.the_session().edit().identity().hex();
    probe.ask(host, "undo");
    std::printf("step=%d history when=undone edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().depth() == depth_at_start + 2,
                "undo moved the cursor and not the number of steps");
    probe.check(host.the_session().history().cursor() == cursor_at_start + 1, "undo stepped the cursor back one cell");
    probe.check(host.the_session().edit().identity().hex() != edit_before_the_undo,
                "undo landed the cell the cursor now names");
    probe.check(host.the_session().history().history_cell_identity().hex() ==
                    host.the_session().edit().identity().hex(),
                "after an undo the value and the cell the cursor names are one value");
    probe.check(host.the_session().view().identity().hex() == view_before_the_steps, "undo wrote no view");

    probe.ask(host, "redo");
    std::printf("step=%d history when=redone edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().cursor() == cursor_at_start + 2,
                "redo stepped the cursor forward one cell");
    probe.check(host.the_session().edit().identity().hex() == edit_before_the_undo,
                "redo put back the value the undo took away");
    probe.check(host.the_session().view().identity().hex() == view_before_the_steps, "redo wrote no view");

    const OperatorResult nothing_to_redo = probe.ask(host, "redo");
    probe.check(nothing_to_redo.refused, "redo at the top of the history has nothing to redo");
    std::printf("step=%d history when=after-nothing-to-redo edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().depth() == depth_at_start + 2,
                "a refused step did not push or move anything");
    probe.check(host.the_session().history().cursor() == cursor_at_start + 2,
                "a refused step left the cursor where it stood");

    probe.say_done("history");
}

//   The loaders probe: the cells a call names land in the document's own cells, and a project goes out to a file and
//   comes back. It runs its calls inside one script scope, so none of them closes on a checkpoint of its own, and the
//   view and the history are moved over unwritten exactly as the loaders declare.
void probe_the_loaders(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("loaders", host.the_session());

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        //   The cells a call names land in the document's own cells, and nothing else moves.
        Params the_opening;
        the_opening["start"] = "10";
        the_opening["end"] = "20";
        the_opening["profile"] = "none";
        the_opening["camera_aspect"] = "1.5";
        probe.ask_with(host, "open_session", the_opening);
        const EditData &named = host.the_session().edit();
        std::printf(
            "step=%d opened-session-cells start=%d end_pinned=%s pinned_end=%d physics=%s substeps=%d"
            " aspect=%.1f project_path=%s\n",
            probe.next_step(), static_cast<int>(named.start_frame()), yes_no(named.project().timeline().end_pinned()),
            static_cast<int>(named.project().timeline().pinned_end()), yes_no(named.project().session().physics),
            named.project().session().substeps, static_cast<double>(named.project().viewport().camera_aspect),
            mmdm::operators::the_state().project_path.empty() ? "(cleared)" : "(kept)");
        probe.check(named.start_frame() == 10 && named.project().timeline().end_pinned() &&
                        named.project().timeline().pinned_end() == 20,
                    "the session the call named carries the timeline span it named");
        probe.check(!named.project().session().physics && named.project().session().substeps == 2,
                    "the profile 'none' landed as the stepper off, and the substep count is the empty document's own");
        probe.check(named.project().viewport().camera_aspect == 1.5f, "the camera aspect the call named landed");
        probe.check(mmdm::operators::the_state().project_path.empty() &&
                        mmdm::operators::the_state().save_point.identity == named.identity(),
                    "the opened session cleared the project path and set the save point to its own value");

        //   A project goes out to a file and comes back: the identity the new project was handed is the identity the
        //   same bytes load as, the state says where the file is and that the value stands at its save point, and the
        //   evidence refuses for the reason an empty project has - no current model - and not because nothing loaded.
        const std::string round_trip = "build/tmp/07a/round-trip.mmdm";
        const std::string not_a_project = "build/tmp/07a/not-a-project.mmdm";
        const std::string view_before_the_load = host.the_session().view().identity().hex();
        const std::string history_before_the_load = host.the_session().history().history_cell_identity().hex();
        std::error_code directory_error;
        std::filesystem::create_directories(std::filesystem::path(round_trip).parent_path(), directory_error);

        probe.ask(host, "new_project");
        const std::string made_identity = host.the_session().edit().identity().hex();
        std::printf("step=%d project-round-trip when=new identity=%s models=%zu camera_keys=%zu\n", probe.next_step(),
                    made_identity.c_str(), host.the_session().edit().models(),
                    host.the_session().edit().camera_keys().size());
        probe.check(host.the_session().edit().models() == 0 && host.the_session().edit().camera_keys().size() == 0,
                    "the project this run made holds no model and no camera key");

        Params the_save;
        the_save["path"] = round_trip;
        const OperatorResult saved = probe.ask_with(host, "save_project", the_save);
        const mmdm::operators::OperatorOutput *written = saved.outputs.empty() ? nullptr : &saved.outputs.front();
        std::printf("step=%d project-round-trip when=saved path=%s bytes=%lld sha256=%s\n", probe.next_step(),
                    written == nullptr ? "-" : written->path.c_str(), written == nullptr ? 0LL : written->bytes,
                    written == nullptr ? "-" : written->sha256.c_str());
        probe.check(written != nullptr && written->path == round_trip && written->bytes > 0,
                    "the save wrote the project file this run named, and the answer carries its bytes");

        Params the_open;
        the_open["path"] = round_trip;
        probe.ask_with(host, "open_project", the_open);
        const std::string opened_identity = host.the_session().edit().identity().hex();
        std::printf("step=%d project-round-trip when=opened identity=%s same=%s\n", probe.next_step(),
                    opened_identity.c_str(), yes_no(opened_identity == made_identity));
        probe.check(opened_identity == made_identity,
                    "the project this run saved loads back as the same edit data, byte for byte");

        std::printf("step=%d session when=after-load %s\n", probe.next_step(),
                    probe.identity_cells(host.the_session()).c_str());
        probe.check(host.the_session().view().identity().hex() == view_before_the_load,
                    "the load moved the view over unwritten");
        probe.check(host.the_session().history().history_cell_identity().hex() == history_before_the_load,
                    "the load moved the history over unwritten");

        //   The second round trip: the value the load handed over writes the same bytes, and those bytes load as the
        //   same value. "Opening a document and saving it again does not change it" is one promise, not two.
        const OperatorResult saved_again = probe.ask_with(host, "save_project", the_save);
        const mmdm::operators::OperatorOutput *written_again =
            saved_again.outputs.empty() ? nullptr : &saved_again.outputs.front();
        const bool the_same_bytes =
            written != nullptr && written_again != nullptr && written_again->sha256 == written->sha256;
        std::printf("step=%d project-round-trip when=saved-again path=%s bytes=%lld sha256=%s same-bytes=%s\n",
                    probe.next_step(), written_again == nullptr ? "-" : written_again->path.c_str(),
                    written_again == nullptr ? 0LL : written_again->bytes,
                    written_again == nullptr ? "-" : written_again->sha256.c_str(), yes_no(the_same_bytes));
        probe.check(the_same_bytes, "saving the value the load handed over writes the same bytes, byte for byte");

        probe.ask_with(host, "open_project", the_open);
        const std::string opened_again = host.the_session().edit().identity().hex();
        std::printf("step=%d project-round-trip when=opened-again identity=%s same=%s\n", probe.next_step(),
                    opened_again.c_str(), yes_no(opened_again == opened_identity));
        probe.check(opened_again == opened_identity,
                    "the bytes the second save wrote load as the same edit data as the first open");

        const OperatorResult loaded_state = probe.ask(host, "state");
        std::printf("step=%d state-cells when=after-load save_point=%s project_path=%s dirty=%s\n", probe.next_step(),
                    probe.text_cell(loaded_state.reading.text, "save_point").c_str(),
                    probe.text_cell(loaded_state.reading.text, "project_path").c_str(),
                    yes_no(probe.truth_cell(loaded_state.reading.text, "dirty")));
        probe.check(probe.text_cell(loaded_state.reading.text, "project_path") == round_trip,
                    "the state says the file this run opened is the session's project path");
        probe.check(!probe.truth_cell(loaded_state.reading.text, "dirty"),
                    "the state says the value stands at the save point this load wrote");
        check_the_state_cells(probe, loaded_state);

        const OperatorResult loaded_evidence = probe.ask(host, "evidence");
        const bool says_no_model = loaded_evidence.refusal.find("no current model") != std::string::npos;
        std::printf("step=%d evidence-cells when=after-load refused=%s says-no-current-model=%s\n", probe.next_step(),
                    yes_no(loaded_evidence.refused), yes_no(says_no_model));
        probe.check(loaded_evidence.refused && says_no_model,
                    "the evidence of the loaded project refuses over the model it has none of");

        //   A pinned end is a cell of the value and not of the run: it goes out to a file and comes back pinned at the
        //   same frame, with the same identity.
        const std::string pinned_path = "build/tmp/07a/pinned.mmdm";
        Params the_span;
        the_span["start"] = "10";
        the_span["end"] = "20";
        probe.ask_with(host, "open_session", the_span);
        const std::string pinned_identity = host.the_session().edit().identity().hex();
        Params the_pinned;
        the_pinned["path"] = pinned_path;
        probe.ask_with(host, "save_project", the_pinned);
        probe.ask_with(host, "open_project", the_pinned);
        const EditData &came_back = host.the_session().edit();
        const bool the_same_span = came_back.project().timeline().end_pinned() &&
                                   came_back.project().timeline().pinned_end() == 20 &&
                                   came_back.identity().hex() == pinned_identity;
        std::printf("step=%d pinned-round-trip start=%d end_pinned=%s pinned_end=%d same=%s\n", probe.next_step(),
                    static_cast<int>(came_back.start_frame()), yes_no(came_back.project().timeline().end_pinned()),
                    static_cast<int>(came_back.project().timeline().pinned_end()),
                    yes_no(came_back.identity().hex() == pinned_identity));
        probe.check(the_same_span,
                    "the pinned end the call named is the pinned end the file gives back, in the same edit data");

        //   The counter-proof, forged from outside: bytes on disk that are not a project are refused, and the value
        //   that was open is the value that stays - a refusal cannot blank the document it refused to replace.
        {
            std::ofstream broken(not_a_project, std::ios::binary);
            broken << "this is not a project file";
        }
        const std::string standing_identity = host.the_session().edit().identity().hex();
        Params the_broken;
        the_broken["path"] = not_a_project;
        const OperatorResult refused_open = probe.ask_with(host, "open_project", the_broken);
        std::printf("step=%d project-round-trip when=refused refused=%s same=%s\n", probe.next_step(),
                    yes_no(refused_open.refused),
                    yes_no(host.the_session().edit().identity().hex() == standing_identity));
        probe.check(refused_open.refused, "a file that is not a project is refused by name");
        probe.check(host.the_session().edit().identity().hex() == standing_identity,
                    "a refused open left the edit data as it was, cell for cell");

        std::error_code clean_error;
        std::filesystem::remove(std::filesystem::path(round_trip), clean_error);
        std::filesystem::remove(std::filesystem::path(not_a_project), clean_error);
        std::filesystem::remove(std::filesystem::path(pinned_path), clean_error);
        std::printf("step=%d project-round-trip when=cleaned path=%s gone=%s\n", probe.next_step(), round_trip.c_str(),
                    yes_no(!std::filesystem::exists(round_trip) && !std::filesystem::exists(not_a_project) &&
                           !std::filesystem::exists(pinned_path)));
        probe.check(!std::filesystem::exists(round_trip) && !std::filesystem::exists(not_a_project) &&
                        !std::filesystem::exists(pinned_path),
                    "the temporary project files this run wrote are gone");
    }

    probe.say_done("loaders");
}

//   The writes probe: what one landing does to the three cells, and what the close of an outermost scope does to the
//   store. It empties every cell a cap may drop before it measures the cap, so the only cells above the cap are the two
//   notebook entries it notes and the close is what drops them.
void probe_the_writes(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("writes", host.the_session());

    {
        const mmdm::operators::Operator *registered =
            mmdm::operators::Registry::instance().find("instrument_move_the_cursor");
        const bool there = registered != nullptr;
        probe.check(there, "the temporary operator is in the registry by name");
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=instrument_move_the_cursor document=%s view=%s history=%s\n", yes_no(face.document),
                    yes_no(face.view), yes_no(face.history));
        probe.check(face.view && !face.document && !face.history,
                    "the face was read off the answer's own type: it writes the view and nothing else");
    }

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        const OperatorResult appearance_before = probe.ask(host, "appearance");
        const std::string view_before = host.the_session().view().identity().hex();
        const std::string edit_before = host.the_session().edit().identity().hex();
        const std::string history_before = host.the_session().history().history_cell_identity().hex();
        const std::string view_key_before = probe.text_cell(appearance_before.reading.text, "view_key");
        std::printf("step=%d appearance-cells when=before view_key=%s frame=%s\n", probe.next_step(),
                    view_key_before.c_str(), probe.number_cell(appearance_before.reading.text, "frame").c_str());

        probe.ask(host, "evidence");

        std::printf("step=%d landing when=before %s\n", probe.next_step(),
                    probe.identity_cells(host.the_session()).c_str());
        probe.ask(host, "instrument_move_the_cursor");
        std::printf("step=%d landing when=after %s\n", probe.next_step(),
                    probe.identity_cells(host.the_session()).c_str());
        probe.check(host.the_session().view().identity().hex() != view_before,
                    "the landing replaced the view cell it wrote");
        probe.check(host.the_session().edit().identity().hex() == edit_before,
                    "the landing moved the edit data over unwritten");
        probe.check(host.the_session().history().history_cell_identity().hex() == history_before,
                    "the landing moved the history over unwritten");

        const OperatorResult appearance_after = probe.ask(host, "appearance");
        const std::string view_key_after = probe.text_cell(appearance_after.reading.text, "view_key");
        std::printf("step=%d appearance-cells when=after view_key=%s frame=%s\n", probe.next_step(),
                    view_key_after.c_str(), probe.number_cell(appearance_after.reading.text, "frame").c_str());
        probe.check(view_key_after == host.the_session().view().picture_key().hex(),
                    "the second appearance reading answers the view the landing wrote");
        probe.check(view_key_after != view_key_before, "the second appearance reading is not the first one");

        mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
        store.profile = mmdm::operators::DerivedStore::ProfileSlot{};
        store.timeline_end = mmdm::operators::DerivedStore::TimelineEndSlot{};
        store.parsed_graphs.clear();
        store.derived_graphs.clear();
        store.controller_graph = mmdm::operators::DerivedStore::ControllerGraphSlot{};
        store.row_model = mmdm::operators::DerivedStore::RowModelSlot{};
        store.frames.clear();
        store.product_evidence.clear();
        store.rig = mmdm::operators::DerivedStore::RigSlot{};
        const long long the_budget = store.held_bytes();
        store.budget_bytes = the_budget;
        store.frames[0] = mmdm::session::TimelineFrameState{};
        store.frames[1] = mmdm::session::TimelineFrameState{};
        probe.say_store("before");
        probe.check(store.held_bytes() > store.budget_bytes,
                    "the store holds more than its budget before the scope closes");
        probe.check(store.frames.size() == 2, "the store's notebook holds the two entries this run noted");
    }

    probe.say_store("after");
    {
        const mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
        probe.check(store.frames.empty(), "the outermost close dropped the notebook entries");
        probe.check(store.held_bytes() <= store.budget_bytes, "the outermost close settled the store to its budget");
    }

    probe.say_done("writes");
}

//   The two cells these probes read out of an answer: a count that may be absent (a reading that answered no text has
//   none, and -1 is what a check then goes red on), and the scene's order as the identities a reader sees.
long long the_count_cell(const Probe &probe, const std::string &text, const char *name) {
    const std::string cell = probe.number_cell(text, name);
    return cell == "-" ? -1 : std::stoll(cell);
}

//   One cell of the store account's dropped object: the same names are read twice in that text, so the search starts
//   after the marker only the second copy carries.
long long the_dropped_cell(const Probe &probe, const std::string &text, const char *name) {
    const std::size_t at = text.find("\"dropped\":{");
    if (at == std::string::npos)
        return -1;
    const std::string cell = probe.number_cell(text.substr(at), name);
    return cell == "-" ? -1 : std::stoll(cell);
}

std::string the_order_cell(const EditData &edit) {
    std::string order;
    for (const std::string &identity : mmdm::operators::the_model_order(edit))
        order += (order.empty() ? "" : ",") + identity;
    return order.empty() ? std::string("(none)") : order;
}

//   The scene probe: a project gains two models through the same road a project load reads its models through, the
//   bytes it saves load back as the same value, one move changes the order, three calls that name a model the wrong
//   way are refused by name, and the two models leave the scene again. Nothing in the store is emptied here: the two
//   cells this probe reads (the asset cache and the row model) are read as a difference against what stood when it
//   started, so whatever a probe before it left in them changes no reading of this one.
void probe_the_scene(Probe &probe) {
    mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("scene", host.the_session());

    for (const char *name : {"add_model", "delete_model", "move_model"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && face.document && !face.view && !face.history,
                    std::string("the face of '") + name + "' writes the edit data and nothing else");
    }

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        probe.ask(host, "new_project");
        const std::string before_the_models = host.the_session().edit().identity().hex();
        const long long rows_before = the_count_cell(probe, probe.ask(host, "row_model").reading.text, "rows_total");
        const long long cache_calls_before = store.assets.parses() + store.assets.hits();

        //   The counter-proof, forged from outside: a path that names no file is refused by name, and the empty
        //   project that was open is the value it was.
        Params a_missing_file;
        a_missing_file["path"] = "build/tmp/07b1/no-such-model.pmx";
        const OperatorResult refused_add = probe.ask_with(host, "add_model", a_missing_file);
        std::printf("step=%d scene when=refused-a-missing-file refused=%s same=%s\n", probe.next_step(),
                    yes_no(refused_add.refused),
                    yes_no(host.the_session().edit().identity().hex() == before_the_models));
        probe.check(refused_add.refused, "a model file this tree does not hold is refused by name");
        probe.check(host.the_session().edit().identity().hex() == before_the_models,
                    "a refused add left the edit data as it was, cell for cell");

        //   Two models, and both of them files this repository tracks: a chain that carries rigid bodies and joints,
        //   and a sample without IK. Two instances of one file would also do; two files make the order's two identities
        //   two different records as well. Nothing this probe reads depends on which of them it is: the row counts are
        //   read as a difference against the counts that stood before the adds.
        Params the_first_file;
        the_first_file["path"] = "assets/fixtures/chain-hang.pmx";
        const OperatorResult added = probe.ask_with(host, "add_model", the_first_file);
        const OperatorResult rows_after_the_first_add = probe.ask(host, "row_model");
        const long long rows_after_one_model =
            the_count_cell(probe, rows_after_the_first_add.reading.text, "rows_total");
        const long long bone_rows = the_count_cell(probe, rows_after_the_first_add.reading.text, "bone_rows");

        Params the_second_file;
        the_second_file["path"] = "assets/fixtures/arms-without-ik.pmx";
        const OperatorResult added_the_second = probe.ask_with(host, "add_model", the_second_file);
        const long long rows_after_two_models =
            the_count_cell(probe, probe.ask(host, "row_model").reading.text, "rows_total");
        std::printf("step=%d scene when=added ok=%s models=%zu identity_before=%s identity_after=%s"
                    " rows_total_before=%lld rows_total_after=%lld bone_rows=%lld rows_total_with_both=%lld"
                    " order=%s\n",
                    probe.next_step(), yes_no(added.ok && added_the_second.ok), host.the_session().edit().models(),
                    before_the_models.c_str(), host.the_session().edit().identity().hex().c_str(), rows_before,
                    rows_after_one_model, bone_rows, rows_after_two_models,
                    the_order_cell(host.the_session().edit()).c_str());
        probe.check(added.ok && added_the_second.ok, "add_model appended both model files this run named");
        probe.check(host.the_session().edit().models() == 2, "the scene holds the two models that were added");
        probe.check(host.the_session().edit().identity().hex() != before_the_models,
                    "adding a model moved the edit data's identity");
        probe.check(rows_after_one_model > rows_before,
                    "the row model grew by the rows the first model's own skeleton spells");
        probe.check(bone_rows > 0, "the first model brought its bones into the row model");
        probe.check(rows_after_two_models > rows_after_one_model, "the second model added its own rows");

        const long long parses_after_the_adds = store.assets.parses();
        const long long hits_after_the_adds = store.assets.hits();
        std::printf("step=%d scene when=assets parses=%lld hits=%lld assets=%zu cache-calls=%lld\n", probe.next_step(),
                    parses_after_the_adds, hits_after_the_adds, store.assets.asset_count(),
                    parses_after_the_adds + hits_after_the_adds - cache_calls_before);
        probe.check(parses_after_the_adds + hits_after_the_adds - cache_calls_before == 2,
                    "each of the two adds asked the store's one asset cache exactly once");

        const std::string the_scene_file = "build/tmp/07b1/scene.mmdm";
        std::error_code scene_error;
        std::filesystem::create_directories(std::filesystem::path(the_scene_file).parent_path(), scene_error);
        Params the_scene_save;
        the_scene_save["path"] = the_scene_file;
        probe.ask_with(host, "save_project", the_scene_save);
        const std::string saved_with_the_models = host.the_session().edit().identity().hex();
        Params the_scene_open;
        the_scene_open["path"] = the_scene_file;
        probe.ask_with(host, "open_project", the_scene_open);
        const std::string opened_with_the_models = host.the_session().edit().identity().hex();
        std::printf("step=%d scene when=round-trip identity=%s same=%s models=%zu\n", probe.next_step(),
                    opened_with_the_models.c_str(), yes_no(opened_with_the_models == saved_with_the_models),
                    host.the_session().edit().models());
        probe.check(opened_with_the_models == saved_with_the_models,
                    "the two models this run added travel through a project file and come back as the same edit data");
        std::printf("step=%d scene when=assets-after-the-open parses=%lld hits=%lld assets=%zu\n", probe.next_step(),
                    store.assets.parses(), store.assets.hits(), store.assets.asset_count());
        probe.check(store.assets.parses() == parses_after_the_adds && store.assets.hits() == hits_after_the_adds + 2,
                    "the load read both files out of the cache add_model filled: one hit per model, no parse");

        const std::vector<std::string> the_order_of_the_scene =
            mmdm::operators::the_model_order(host.the_session().edit());
        const std::string the_moved_model =
            the_order_of_the_scene.size() > 1 ? the_order_of_the_scene[1] : std::string();
        const std::string the_staying_model =
            the_order_of_the_scene.size() > 1 ? the_order_of_the_scene[0] : std::string();
        const std::string order_before_the_move = the_order_cell(host.the_session().edit());
        Params the_move;
        the_move["identity"] = the_moved_model;
        the_move["to"] = "0";
        const OperatorResult moved = probe.ask_with(host, "move_model", the_move);
        const std::string order_after_the_move = the_order_cell(host.the_session().edit());
        std::printf("step=%d scene when=moved identity=%s order_before=%s order_after=%s ok=%s\n", probe.next_step(),
                    the_moved_model.c_str(), order_before_the_move.c_str(), order_after_the_move.c_str(),
                    yes_no(moved.ok));
        probe.check(moved.ok && order_after_the_move != order_before_the_move,
                    "the move put the second model first and left the order otherwise alone");
        probe.check(the_order_of_the_scene.size() == 2 &&
                        mmdm::operators::the_model_order(host.the_session().edit()).front() == the_moved_model,
                    "the model the call named stands at position 0 and is still the model it was");
        const std::string standing_order = the_order_cell(host.the_session().edit());

        //   The same position again: the model already stands there, and a move that moves nothing is refused by name
        //   rather than answered as a step that did nothing.
        const OperatorResult refused_where_it_stands = probe.ask_with(host, "move_model", the_move);
        const bool says_it_already_stands =
            refused_where_it_stands.refusal.find("already stands at position 0") != std::string::npos;
        std::printf("step=%d scene when=refused-where-it-stands refused=%s says-it-already-stands-there=%s\n",
                    probe.next_step(), yes_no(refused_where_it_stands.refused), yes_no(says_it_already_stands));
        probe.check(refused_where_it_stands.refused && says_it_already_stands,
                    "a move to the position the model already stands on is refused by name");

        Params by_position;
        by_position["identity"] = "0";
        by_position["to"] = "1";
        const OperatorResult refused_position = probe.ask_with(host, "move_model", by_position);
        const bool position_is_not_an_identity =
            refused_position.refusal.find("position is not an identity") != std::string::npos;
        std::printf("step=%d scene when=refused-a-position refused=%s says-a-position-is-not-an-identity=%s\n",
                    probe.next_step(), yes_no(refused_position.refused), yes_no(position_is_not_an_identity));
        probe.check(refused_position.refused && position_is_not_an_identity,
                    "a move that names a position instead of an identity is refused by name");

        Params a_stranger;
        a_stranger["identity"] = "#99";
        a_stranger["to"] = "0";
        const OperatorResult refused_stranger = probe.ask_with(host, "move_model", a_stranger);
        const bool no_such_identity =
            refused_stranger.refusal.find("no model of this scene carries the identity") != std::string::npos;
        std::printf("step=%d scene when=refused-a-stranger refused=%s says-no-model-carries-it=%s\n", probe.next_step(),
                    yes_no(refused_stranger.refused), yes_no(no_such_identity));
        probe.check(refused_stranger.refused && no_such_identity,
                    "a move that names an identity this scene does not carry is refused by name");
        probe.check(the_order_cell(host.the_session().edit()) == standing_order,
                    "the three refused moves left the scene's order exactly as it stood");

        Params the_first_deletion;
        the_first_deletion["model"] = the_moved_model;
        const OperatorResult removed = probe.ask_with(host, "delete_model", the_first_deletion);
        std::printf("step=%d scene when=one-left ok=%s models=%zu order=%s\n", probe.next_step(), yes_no(removed.ok),
                    host.the_session().edit().models(), the_order_cell(host.the_session().edit()).c_str());
        probe.check(removed.ok && host.the_session().edit().models() == 1,
                    "one delete takes one of the two models out and leaves the other");

        Params the_last_deletion;
        the_last_deletion["model"] = the_staying_model;
        const OperatorResult removed_the_last = probe.ask_with(host, "delete_model", the_last_deletion);
        const OperatorResult state_after_the_deletion = probe.ask(host, "state");
        const OperatorResult rows_after_the_deletion = probe.ask(host, "row_model");
        std::printf("step=%d scene when=deleted ok=%s models=%zu instances=%s rows_total=%lld\n", probe.next_step(),
                    yes_no(removed_the_last.ok), host.the_session().edit().models(),
                    probe.number_cell(state_after_the_deletion.reading.text, "instances").c_str(),
                    the_count_cell(probe, rows_after_the_deletion.reading.text, "rows_total"));
        probe.check(removed_the_last.ok && host.the_session().edit().models() == 0,
                    "the second delete takes the last model out of the scene");
        probe.check(probe.number_cell(state_after_the_deletion.reading.text, "instances") == "0",
                    "the state reading says the scene holds 0 model instances again");
        probe.check(the_count_cell(probe, rows_after_the_deletion.reading.text, "rows_total") == rows_before,
                    "the row model is back to the rows an empty scene has");
        std::filesystem::remove(std::filesystem::path(the_scene_file), scene_error);
    }

    probe.say_done("scene");
}

//   The world probe: a session with one model standing on a timeline that reaches the frames this probe moves to, the
//   world brought to a frame, its account read, a frame behind the world reached from a snapshot, a cap that may not
//   take the world away, the reset the old front end allowed only in the real-time preview, the world built again after
//   it, the same frame reached twice, and one relative step of the cursor. The seven cells are read out of
//   world_diagnostics' own text: the account is the answer, and this probe keeps no second copy of it. Nothing here is
//   emptied first: no other probe moves a frame, so the build count this probe reads a difference from is the one its
//   own moves make.
void probe_the_world(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("world", host.the_session());

    struct Face {
        const char *name;
        bool view;
    };
    for (const Face &one : {Face{"world_diagnostics", false}, Face{"reset_physics", false}, Face{"set_frame", true},
                            Face{"step_frame", true}}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(one.name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", one.name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && !face.document && face.view == one.view && !face.history,
                    std::string("the face of '") + one.name + "' writes " +
                        (one.view ? "the view and nothing else" : "none of the three values"));
    }

    //   The build count everything below is read as a difference against: one, because the first move in the scope
    //   built the world once, and the calls after the scope close are read against the same number.
    long long builds_after_the_first = 0;
    {
        mmdm::operators::OperatorDoor::Scope the_script;

        //   A new project stands with its end on its start frame, so frame 10 is outside its timeline and the call is
        //   refused by name. That refusal is why this probe opens a session whose end it names, and it is read here so
        //   the step is the product's own sentence and not a reason written down in the instrument.
        probe.ask(host, "new_project");
        Params a_frame_a_new_project_cannot_reach;
        a_frame_a_new_project_cannot_reach["frame"] = "10";
        const OperatorResult past_the_end_of_a_new_project =
            probe.ask_with(host, "set_frame", a_frame_a_new_project_cannot_reach);
        std::printf("step=%d world when=a-new-project-at-frame-10 refused=%s says-it-not-in-the-segment=%s\n",
                    probe.next_step(), yes_no(past_the_end_of_a_new_project.refused),
                    yes_no(past_the_end_of_a_new_project.refusal.find("is not in [start, end] = [0, 0]") !=
                           std::string::npos));
        probe.check(past_the_end_of_a_new_project.refused &&
                        past_the_end_of_a_new_project.refusal.find("is not in [start, end] = [0, 0]") !=
                            std::string::npos,
                    "a new project's timeline ends on its start frame: set_frame(10) is refused by name, so the session"
                    " this probe moves opens with an end it names");

        //   A session whose end reaches the frames this probe moves to, and one model: the world is what the model's
        //   rigid bodies make of this frame's pose.
        Params the_session;
        the_session["start"] = "0";
        the_session["end"] = "30";
        probe.ask_with(host, "open_session", the_session);
        Params the_character_file;
        the_character_file["path"] = "assets/fixtures/chain-hang.pmx";
        probe.ask_with(host, "add_model", the_character_file);
        probe.check(host.the_session().edit().models() == 1, "the session this probe moves holds the one model it added");

        const std::string before = probe.ask(host, "world_diagnostics").reading.text;
        const long long builds_before = the_count_cell(probe, before, "world_builds");
        std::printf("step=%d world when=before-any-move world_builds=%lld steps=%lld substeps=%lld hit=%s\n",
                    probe.next_step(), builds_before, the_count_cell(probe, before, "steps"),
                    the_count_cell(probe, before, "substeps"), yes_no(probe.truth_cell(before, "hit")));
        probe.check(builds_before == 0 && the_count_cell(probe, before, "steps") == 0,
                    "a session nobody moved holds no world: no build and no step");
        //   The two refusals reset_physics can answer, read where each of them is the one that fires: the preview gate
        //   in the export preview (below), and the empty store in the real-time preview, where the call is allowed to
        //   do the work. The preview is put back where it stood so the rest of this phase is read under the export rule.
        Params the_real_time;
        the_real_time["name"] = mmdm::session::kPreviewRealTime;
        probe.ask_with(host, "set_preview", the_real_time);
        const OperatorResult refused_reset = probe.ask(host, "reset_physics");
        std::printf("step=%d world when=reset-without-a-world refused=%s says-there-is-nothing-to-reseed=%s\n",
                    probe.next_step(), yes_no(refused_reset.refused),
                    yes_no(refused_reset.refusal.find("nothing to reseed") != std::string::npos));
        probe.check(refused_reset.refused && refused_reset.refusal.find("nothing to reseed") != std::string::npos,
                    "in the real-time preview a store that holds no world has nothing to reseed: refused by name");
        Params the_export;
        the_export["name"] = mmdm::session::kPreviewExport;
        probe.ask_with(host, "set_preview", the_export);

        Params the_first_frame;
        the_first_frame["frame"] = "10";
        probe.ask_with(host, "set_frame", the_first_frame);
        const std::string after_the_first = probe.ask(host, "world_diagnostics").reading.text;
        builds_after_the_first = the_count_cell(probe, after_the_first, "world_builds");
        const long long steps_after_the_first = the_count_cell(probe, after_the_first, "steps");
        std::printf("step=%d world when=after-the-first-move world_builds=%lld steps=%lld substeps=%lld hit=%s\n",
                    probe.next_step(), builds_after_the_first, steps_after_the_first,
                    the_count_cell(probe, after_the_first, "substeps"), yes_no(probe.truth_cell(after_the_first, "hit")));
        probe.check(host.the_session().view().cursor() == 10, "set_frame put the cursor on the frame it named");
        probe.check(builds_after_the_first == builds_before + 1,
                    "the first move built the world once: world_builds grew by one");
        probe.check(steps_after_the_first > 0 && the_count_cell(probe, after_the_first, "substeps") > 0,
                    "the world walked that segment and took substeps under it");

        //   The reset the old front end allowed only in the real-time preview: this session is in the export preview,
        //   where every read that needs the world replays it from the start frame, so there is no history to reseed.
        const OperatorResult refused_in_export = probe.ask(host, "reset_physics");
        std::printf("step=%d world when=reset-in-the-export-preview refused=%s names-the-preview=%s names-the-other=%s\n",
                    probe.next_step(), yes_no(refused_in_export.refused),
                    yes_no(refused_in_export.refusal.find("'export'") != std::string::npos),
                    yes_no(refused_in_export.refusal.find("'real-time'") != std::string::npos));
        probe.check(refused_in_export.refused &&
                        refused_in_export.refusal.find("'export'") != std::string::npos &&
                        refused_in_export.refusal.find("'real-time'") != std::string::npos,
                    "in the export preview reset_physics is refused by name, and the refusal names both previews");

        //   A frame behind the world: the snapshot ring puts the world back on the newest one before it and the frames
        //   in between are walked again, this one included.
        Params a_frame_behind;
        a_frame_behind["frame"] = "5";
        probe.ask_with(host, "set_frame", a_frame_behind);
        const std::string after_the_rewind = probe.ask(host, "world_diagnostics").reading.text;
        std::printf("step=%d world when=a-frame-behind snapshot_restores=%lld replayed_frames=%lld substeps=%lld"
                    " world_builds=%lld cursor=%d\n",
                    probe.next_step(), the_count_cell(probe, after_the_rewind, "snapshot_restores"),
                    the_count_cell(probe, after_the_rewind, "replayed_frames"),
                    the_count_cell(probe, after_the_rewind, "substeps"),
                    the_count_cell(probe, after_the_rewind, "world_builds"), host.the_session().view().cursor());
        probe.check(the_count_cell(probe, after_the_rewind, "snapshot_restores") == 1,
                    "a frame behind the world was reached from a snapshot: the ring put it back once");
        probe.check(the_count_cell(probe, after_the_rewind, "replayed_frames") == 5,
                    "the frames between that snapshot and the target were walked again, the target included");
        probe.check(the_count_cell(probe, after_the_rewind, "world_builds") == builds_after_the_first,
                    "the snapshot answered the rewind: the world was not built again");
        probe.check(host.the_session().view().cursor() == 5, "the rewind put the cursor on the frame it named");

        //   The counter-proof, forged from outside: a frame the timeline does not reach is refused by name and the
        //   cursor stays where it stood.
        Params a_frame_past_the_end;
        a_frame_past_the_end["frame"] = "9999";
        const OperatorResult refused = probe.ask_with(host, "set_frame", a_frame_past_the_end);
        probe.check(refused.refused && host.the_session().view().cursor() == 5,
                    "a frame past the timeline's end is refused by name and moves no cursor");
        std::printf("step=%d world when=refused-a-frame-past-the-end refused=%s says-it-is-not-in-the-segment=%s\n",
                    probe.next_step(), yes_no(refused.refused),
                    yes_no(refused.refusal.find("is not in [start, end]") != std::string::npos));
    }

    //   A cap does not take the world away. These calls stand outside the scope above, so each one settles the store at
    //   its own close: with the cap at one byte everything the table names is dropped, and the world's row stands where
    //   it stood, counted as dropped no time at all. It is read while the export rule holds, because that is the rule
    //   that keeps a snapshot ring for the world to hold bytes in.
    const OperatorResult the_account_before_the_cap = probe.ask(host, "derived_store");
    const long long the_world_bytes = the_count_cell(probe, the_account_before_the_cap.reading.text, "world");
    Params a_tiny_cap;
    a_tiny_cap["bytes"] = "1";
    probe.ask_with(host, "derived_store_budget", a_tiny_cap);
    const std::string the_settled_account = probe.ask(host, "derived_store").reading.text;
    std::printf("step=%d world when=a-cap-of-one-byte world=%lld world_before=%lld dropped_world=%lld"
                " dropped_row_model=%lld held_bytes=%s budget_bytes=%s\n",
                probe.next_step(), the_count_cell(probe, the_settled_account, "world"), the_world_bytes,
                the_dropped_cell(probe, the_settled_account, "world"),
                the_dropped_cell(probe, the_settled_account, "row_model"),
                probe.number_cell(the_settled_account, "held_bytes").c_str(),
                probe.number_cell(the_settled_account, "budget_bytes").c_str());
    probe.check(the_world_bytes > 0, "the store's account carries a world row, and this world holds bytes");
    probe.check(the_count_cell(probe, the_settled_account, "world") == the_world_bytes,
                "a cap of one byte drops nothing of the world: its row stands where it stood");
    probe.check(the_dropped_cell(probe, the_settled_account, "world") == 0,
                "the world is counted as dropped no time at all: it is not in the table a cap walks");
    probe.check(the_dropped_cell(probe, the_settled_account, "row_model") > 0,
                "the same settle did drop the cells that table names");
    Params the_default_cap;
    the_default_cap["bytes"] = std::to_string(mmdm::operators::kDefaultDerivedBudgetBytes);
    probe.ask_with(host, "derived_store_budget", the_default_cap);

    //   The same store under the real-time preview: that rule keeps its own history, so the reset is the one the old
    //   front end allowed, and the next move builds the world again.
    Params the_real_time_preview;
    the_real_time_preview["name"] = mmdm::session::kPreviewRealTime;
    probe.ask_with(host, "set_preview", the_real_time_preview);
    probe.check(host.the_session().view().preview() == mmdm::session::kPreviewRealTime,
                "set_preview put the view's preview cell on the real-time one");
    const OperatorResult the_reset = probe.ask(host, "reset_physics");
    std::printf("step=%d world when=reset-in-the-real-time-preview ok=%s refused=%s\n", probe.next_step(),
                yes_no(the_reset.ok), yes_no(the_reset.refused));
    probe.check(the_reset.ok && !the_reset.refused, "in the real-time preview reset_physics throws the world away");
    const std::string after_the_reset = probe.ask(host, "world_diagnostics").reading.text;
    std::printf("step=%d world when=after-the-reset world_builds=%lld steps=%lld substeps=%lld\n",
                probe.next_step(), the_count_cell(probe, after_the_reset, "world_builds"),
                the_count_cell(probe, after_the_reset, "steps"),
                the_count_cell(probe, after_the_reset, "substeps"));
    probe.check(the_count_cell(probe, after_the_reset, "world_builds") == builds_after_the_first,
                "the store holds no world after the reset, and the build count it dropped is the same number");
    probe.check(the_count_cell(probe, after_the_reset, "substeps") == 0,
                "the account of the world that was dropped went with it: no substep of that world stands");

    Params the_next_frame;
    the_next_frame["frame"] = "11";
    probe.ask_with(host, "set_frame", the_next_frame);
    const std::string after_the_rebuild = probe.ask(host, "world_diagnostics").reading.text;
    const long long builds_after_the_rebuild = the_count_cell(probe, after_the_rebuild, "world_builds");
    std::printf("step=%d world when=after-the-second-move world_builds=%lld steps=%lld substeps=%lld hit=%s\n",
                probe.next_step(), builds_after_the_rebuild, the_count_cell(probe, after_the_rebuild, "steps"),
                the_count_cell(probe, after_the_rebuild, "substeps"),
                yes_no(probe.truth_cell(after_the_rebuild, "hit")));
    probe.check(host.the_session().view().cursor() == 11, "set_frame put the cursor on the frame it named");
    probe.check(builds_after_the_rebuild == builds_after_the_first + 1,
                "the move after the reset built the world again: world_builds grew by one more");
    probe.check(the_count_cell(probe, after_the_rebuild, "substeps") > 0,
                "the rebuilt world walked the frame it was built on");

    probe.ask_with(host, "set_frame", the_next_frame);
    const std::string the_same_frame = probe.ask(host, "world_diagnostics").reading.text;
    std::printf("step=%d world when=the-same-frame-again world_builds=%lld steps=%lld substeps=%lld hit=%s\n",
                probe.next_step(), the_count_cell(probe, the_same_frame, "world_builds"),
                the_count_cell(probe, the_same_frame, "steps"),
                the_count_cell(probe, the_same_frame, "substeps"), yes_no(probe.truth_cell(the_same_frame, "hit")));
    probe.check(probe.truth_cell(the_same_frame, "hit"),
                "a frame the world already stands on is a hit: it takes no substep");
    probe.check(the_count_cell(probe, the_same_frame, "substeps") == 0, "a hit takes no substep at all");
    probe.check(the_count_cell(probe, the_same_frame, "world_builds") == builds_after_the_rebuild,
                "a hit builds nothing");

    Params one_frame_on;
    one_frame_on["frames"] = "1";
    probe.ask_with(host, "step_frame", one_frame_on);
    const std::string after_the_step = probe.ask(host, "world_diagnostics").reading.text;
    std::printf("step=%d world when=after-one-step cursor=%d world_builds=%lld steps=%lld substeps=%lld\n",
                probe.next_step(), host.the_session().view().cursor(),
                the_count_cell(probe, after_the_step, "world_builds"),
                the_count_cell(probe, after_the_step, "steps"),
                the_count_cell(probe, after_the_step, "substeps"));
    probe.check(host.the_session().view().cursor() == 12, "step_frame moved the cursor one frame on");
    probe.check(the_count_cell(probe, after_the_step, "world_builds") == builds_after_the_rebuild,
                "one frame on needs no second build");
    probe.check(the_count_cell(probe, after_the_step, "substeps") > 0,
                "one frame on is one frame of the world, so its account took substeps");

    probe.say_done("world");
}

//   The view writes probe: the ten calls whose answer carries the view and nothing else, on a host of its own. The
//   session it makes carries one model and one camera key, because a bone selection and a key selection need a value
//   that holds them; that value is built here and nothing else about it moves. Every call of the ten moves the view's
//   identity and leaves the edit data and the history a byte as they stood, and the two refusals leave the view as it
//   stood.
void probe_the_view_writes(Probe &probe) {
    mmdm::CameraKeyframe the_camera_key;
    the_camera_key.frame = 5;
    the_camera_key.look_at = mmdm::Vec3{0.0f, 10.0f, 0.0f};
    the_camera_key.distance = -45.0f;
    the_camera_key.fov = 30;
    const std::vector<mmdm::CameraKeyframe> the_camera_keys{the_camera_key};
    const EditData the_value(
        mmdm::PersistentVector<mmdm::ModelValue>(), mmdm::PersistentVector<int>(),
        mmdm::CameraTrackValue("instrument",
                               mmdm::PersistentVector<mmdm::CameraKeyframe>::from_a_sequence(the_camera_keys)),
        mmdm::ProjectValue());
    //   The view this probe starts on is attached and its document is empty: attached, so that the one attach_view
    //   call it makes is the direction that also seats the editor camera, and empty, so that every cell the ten write
    //   is written by one of them and not by the value this run built.
    const View the_standing_view(-1, mmdm::session::Selection(), mmdm::GestureOverride(), mmdm::session::kPreviewExport,
                                 true, mmdm::EditorCamera());
    mmdm::host::SessionHost host{Session(the_value, the_standing_view, EditStack())};
    probe.say_a_new_host("view-writes", host.the_session());

    for (const char *name : {"attach_view", "discard_candidate_pose", "move_view", "play_pause", "select_bone",
                             "select_key", "select_model", "select_row", "set_preview", "switch_panel"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && face.view && !face.document && !face.history,
                    std::string("the face of '") + name +
                        "' writes the view and nothing else (it is read off the answer's own type)");
    }

    const auto the_view_wrote = [&probe, &host](const char *name, const Params &params) {
        const std::string view_before = host.the_session().view().identity().hex();
        const std::string edit_before = host.the_session().edit().identity().hex();
        const std::string history_before = host.the_session().history().history_cell_identity().hex();
        const OperatorResult answer = probe.ask_with(host, name, params);
        const bool the_view_moved = host.the_session().view().identity().hex() != view_before;
        const bool the_edit_stood = host.the_session().edit().identity().hex() == edit_before;
        const bool the_history_stood = host.the_session().history().history_cell_identity().hex() == history_before;
        std::printf("step=%d view-write name=%s ok=%s view_moved=%s edit_same=%s history_same=%s\n", probe.next_step(),
                    name, yes_no(answer.ok), yes_no(the_view_moved), yes_no(the_edit_stood), yes_no(the_history_stood));
        probe.check(answer.ok, std::string("the door ran '") + name + "' and it answered yes");
        probe.check(the_view_moved, std::string("'") + name + "' wrote the view: its identity moved");
        probe.check(the_edit_stood, std::string("'") + name + "' left the edit data alone, byte for byte");
        probe.check(the_history_stood, std::string("'") + name + "' left the history alone, byte for byte");
    };
    const auto the_view_was_held = [&probe, &host](const char *name, const Params &params) {
        const std::string view_before = host.the_session().view().identity().hex();
        const OperatorResult answer = probe.ask_with(host, name, params);
        const bool the_view_stood = host.the_session().view().identity().hex() == view_before;
        std::printf("step=%d view-write name=%s ok=%s refused=%s view_same=%s\n", probe.next_step(), name,
                    yes_no(answer.ok), yes_no(answer.refused), yes_no(the_view_stood));
        probe.check(answer.refused, std::string("'") + name + "' was refused by name");
        probe.check(the_view_stood, std::string("the refusal of '") + name + "' left the view where it stood");
    };

    Params the_model_file;
    the_model_file["path"] = "assets/fixtures/arms-without-ik.pmx";
    const OperatorResult added = probe.ask_with(host, "add_model", the_model_file);
    const std::string model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 0);
    std::printf("step=%d view-writes when=model ok=%s models=%zu identity=%s\n", probe.next_step(), yes_no(added.ok),
                host.the_session().edit().models(), model.c_str());
    probe.check(added.ok && host.the_session().edit().models() == 1,
                "the model whose bones and rows this probe names is in the scene");

    Params the_preview;
    the_preview["name"] = "real-time";
    the_view_wrote("set_preview", the_preview);

    Params the_orbit;
    the_orbit["gesture"] = "orbit";
    the_orbit["dx"] = "12";
    the_orbit["dy"] = "-6";
    the_view_wrote("move_view", the_orbit);
    probe.check(host.the_session().view().candidate().camera_at() != nullptr,
                "the attached gesture is held as a candidate framing on the scene camera");

    the_view_wrote("discard_candidate_pose", Params());
    probe.check(host.the_session().view().candidate().camera_at() == nullptr, "the candidate the orbit held is gone");

    //   The one attach_view call this probe makes goes the other way: attached to detached, which also seats the editor
    //   camera on the framing the scene camera had.
    the_view_wrote("attach_view", Params());
    probe.check(!host.the_session().view().attached() && host.the_session().view().editor_camera().active,
                "the detach let the view go and seated the editor camera on that framing");

    the_view_wrote("play_pause", Params());
    probe.check(host.the_session().view().playing(), "the playback cell the call wrote is the one this run reads");

    Params the_bone;
    the_bone["index"] = "0";
    the_bone["model"] = model;
    the_view_wrote("select_bone", the_bone);
    probe.check(host.the_session().view().selection().main_bone() == 0,
                "the bone the call named is the main selection");

    Params the_stranger = the_bone;
    the_stranger["index"] = "9999";
    the_view_was_held("select_bone", the_stranger);

    Params the_row;
    the_row["row"] = "bone:1";
    the_row["mode"] = "replace";
    the_view_wrote("select_row", the_row);
    probe.check(host.the_session().view().selection().main_bone() == 1,
                "the bone row the call named is the main selection");

    the_view_wrote("select_model", Params());
    probe.check(host.the_session().view().selection().empty(),
                "the model row cleared every mark of the selection and kept the model");

    Params the_key;
    the_key["row"] = "camera:0";
    the_key["frame"] = "5";
    the_view_wrote("select_key", the_key);
    std::printf(
        "step=%d view-writes when=key cursor=%d selected_key=%s/%d\n", probe.next_step(),
        static_cast<int>(host.the_session().view().cursor()),
        host.the_session().view().selection().key.present ? host.the_session().view().selection().key.row.c_str() : "-",
        static_cast<int>(host.the_session().view().selection().key.frame));
    probe.check(host.the_session().view().selection().key.present &&
                    host.the_session().view().selection().key.row == "camera:0" &&
                    host.the_session().view().selection().key.frame == 5,
                "the key the row holds at that frame is the selected key");
    probe.check(host.the_session().view().cursor() == 5, "the cursor stands on the frame that key stands on");

    Params the_panel;
    the_panel["panel"] = "viewport";
    the_panel["on"] = "off";
    const std::string panels_before = mmdm::session::the_view_flags_text(host.the_session().view().panels());
    the_view_wrote("switch_panel", the_panel);
    const std::string panels_after = mmdm::session::the_view_flags_text(host.the_session().view().panels());
    std::printf("step=%d view-writes when=panel-closed before=%s after=%s\n", probe.next_step(), panels_before.c_str(),
                panels_after.c_str());
    probe.check(!host.the_session().view().panels().viewport && panels_before != panels_after,
                "switch_panel off hid the viewport panel and the cells say so");

    the_panel["on"] = "on";
    const std::string panels_reopened_from = mmdm::session::the_view_flags_text(host.the_session().view().panels());
    the_view_wrote("switch_panel", the_panel);
    const std::string panels_reopened_to = mmdm::session::the_view_flags_text(host.the_session().view().panels());
    std::printf("step=%d view-writes when=panel-opened before=%s after=%s\n", probe.next_step(),
                panels_reopened_from.c_str(), panels_reopened_to.c_str());
    probe.check(host.the_session().view().panels().viewport, "switch_panel on showed the viewport panel again");

    Params no_such_panel;
    no_such_panel["panel"] = "no-such-panel";
    no_such_panel["on"] = "on";
    the_view_was_held("switch_panel", no_such_panel);

    probe.say_done("view-writes");
}

//   The first name a refusal's own list spells: the two by-name refusals below hand the probe the bone and the morph
//   this model carries, so the probe names a bone and a morph without carrying a copy of the fixture's own names.
std::string the_first_name_listed(const std::string &text, const char *counted) {
    const std::string key = std::string(" ") + counted + ": '";
    const std::size_t at = text.find(key);
    if (at == std::string::npos)
        return std::string();
    const std::size_t from = at + key.size();
    const std::size_t to = text.find('\'', from);
    return to == std::string::npos ? std::string() : text.substr(from, to - from);
}

//   The one view cell this probe writes for itself: which model the selection stands on. The model's identity is only
//   known after add_model has landed, so the probe stands the selection on it with its own write, the same way it writes
//   the cursor; the key it deletes below is selected with the product's own select_key.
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

//   The one view cell the picture probe writes for itself: the pixel pair of the viewport it draws on. The old headless
//   run hands its canvas in on every call (1280x800); the new layer keeps that pair in the view, so the probe puts it
//   there with its own write - the same way it writes the cursor.
AnswerWith<View> the_viewport_pixels_are(const Params &params, const EditData &, const View &view, const EditStack &) {
    AnswerWith<View> answer;
    mmdm::session::GizmoGesture gesture = view.gesture();
    (void)mmdm::operators::param_integer(params, "instrument_set_the_viewport_pixels", "width", &gesture.site.width);
    (void)mmdm::operators::param_integer(params, "instrument_set_the_viewport_pixels", "height", &gesture.site.height);
    answer.view() = mmdm::session::write_the_gesture(view, gesture);
    return answer;
}

//   The edit-writes probe: one project with the chain fixture in it, then every one of the thirteen write doors once.
//   Each call is read on its own three cells - the edit data moved, the view and the history cell did not - and the
//   refusals are read the same way: a call refused by name leaves the value byte for byte where it stood.
void probe_the_edit_writes(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("edit-writes", host.the_session());

    //   Twelve doors write the edit data alone; delete_key writes the edit data and the view (it clears the selected
    //   key), and its face says so because the face is read off the answer type.
    struct Face {
        const char *name;
        bool view;
    };
    for (const Face &one : {Face{"delete_key", true}, Face{"keypose", false}, Face{"motion_delete_camera_key", false},
                            Face{"motion_delete_key", false}, Face{"motion_restore_morph_record", false},
                            Face{"motion_restore_record", false}, Face{"motion_set_camera_key", false},
                            Face{"motion_set_key", false}, Face{"motion_set_morph_key", false},
                            Face{"set_controller_value", false}, Face{"set_key_curve", false},
                            Face{"set_profile", false}, Face{"switch_physics", false}}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(one.name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", one.name, yes_no(face.document),
                    yes_no(face.view), yes_no(face.history));
        probe.check(there && face.document && face.view == one.view && !face.history,
                    std::string("the face of '") + one.name + "' writes " +
                        (one.view ? "the edit data and the view, and no history" : "the edit data and nothing else"));
    }

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        //   One call, one reading: the edit data moved, and the two cells this family does not write are byte for byte
        //   the ones they were.
        const auto the_write_moves_the_value = [&](const char *name, const Params &params) {
            const std::string view_before = host.the_session().view().identity().hex();
            const std::string edit_before = host.the_session().edit().identity().hex();
            const std::string history_before = host.the_session().history().history_cell_identity().hex();
            const OperatorResult answer = probe.ask_with(host, name, params);
            const bool moved = host.the_session().edit().identity().hex() != edit_before;
            const bool view_still = host.the_session().view().identity().hex() == view_before;
            const bool history_still = host.the_session().history().history_cell_identity().hex() == history_before;
            std::printf("step=%d edit-writes when=%s ok=%s moved=%s view_still=%s history_still=%s edit_before=%s"
                        " edit_after=%s\n",
                        probe.next_step(), name, yes_no(answer.ok && !answer.refused), yes_no(moved),
                        yes_no(view_still), yes_no(history_still), edit_before.substr(0, 16).c_str(),
                        probe.identity_prefix(host.the_session().edit().identity()).c_str());
            probe.check(answer.ok && !answer.refused, std::string("'") + name + "' ran and did not refuse");
            probe.check(moved, std::string("'") + name + "' moved the edit data");
            probe.check(view_still, std::string("'") + name + "' left the view's identity alone");
            probe.check(history_still, std::string("'") + name + "' left the history cell alone");
            return answer;
        };
        //   The one door of the family whose face carries the view too: the edit data moves, the view moves with it
        //   (the selected key goes), and the history cell does not.
        const auto the_write_moves_two_cells = [&](const char *name, const Params &params) {
            const std::string view_before = host.the_session().view().identity().hex();
            const std::string edit_before = host.the_session().edit().identity().hex();
            const std::string history_before = host.the_session().history().history_cell_identity().hex();
            const bool selected_before = host.the_session().view().selection().key.present;
            const OperatorResult answer = probe.ask_with(host, name, params);
            const bool moved = host.the_session().edit().identity().hex() != edit_before;
            const bool view_moved = host.the_session().view().identity().hex() != view_before;
            const bool history_still = host.the_session().history().history_cell_identity().hex() == history_before;
            const bool selected_after = host.the_session().view().selection().key.present;
            std::printf("step=%d edit-writes when=%s ok=%s moved=%s view_moved=%s history_still=%s selected_key=%s->%s"
                        " edit_before=%s edit_after=%s\n",
                        probe.next_step(), name, yes_no(answer.ok && !answer.refused), yes_no(moved),
                        yes_no(view_moved), yes_no(history_still), selected_before ? "held" : "empty",
                        selected_after ? "held" : "empty", edit_before.substr(0, 16).c_str(),
                        probe.identity_prefix(host.the_session().edit().identity()).c_str());
            probe.check(answer.ok && !answer.refused, std::string("'") + name + "' ran and did not refuse");
            probe.check(moved, std::string("'") + name + "' moved the edit data");
            probe.check(view_moved, std::string("'") + name + "' moved the view, which is the second cell its face names");
            probe.check(history_still, std::string("'") + name + "' left the history cell alone");
            probe.check(selected_before && !selected_after,
                        "the key the view had selected is cleared once the key it named is gone");
            return answer;
        };
        const auto the_refusal_leaves_the_value = [&](const char *name, const Params &params) {
            const std::string edit_before = host.the_session().edit().identity().hex();
            const OperatorResult answer = probe.ask_with(host, name, params);
            const bool same = host.the_session().edit().identity().hex() == edit_before;
            std::printf("step=%d edit-writes when=refused-%s refused=%s same=%s\n", probe.next_step(), name,
                        yes_no(answer.refused), yes_no(same));
            probe.check(answer.refused && same, std::string("a refused '") + name + "' left the edit data as it was");
            return answer;
        };

        probe.ask(host, "new_project");
        Params the_model_file;
        the_model_file["path"] = "assets/fixtures/chain-hang.pmx";
        probe.ask_with(host, "add_model", the_model_file);
        probe.ask(host, "instrument_stand_on_the_first_model");

        //   Five refusals by name: a bone this model does not carry, a morph it does not carry, a profile nobody has, a
        //   camera frame with no key and a curve on a frame with no key. The first two hand the probe the names it
        //   uses below, out of the refusal's own list.
        Params no_such_bone;
        no_such_bone["bone"] = "no-such-bone";
        no_such_bone["frame"] = "10";
        no_such_bone["translation"] = "0,0,0";
        const OperatorResult refused_bone = the_refusal_leaves_the_value("motion_set_key", no_such_bone);
        const std::string bone = the_first_name_listed(refused_bone.refusal, "bones");
        Params no_such_morph;
        no_such_morph["morph"] = "no-such-morph";
        no_such_morph["frame"] = "20";
        no_such_morph["weight"] = "0.5";
        const OperatorResult refused_morph = the_refusal_leaves_the_value("motion_set_morph_key", no_such_morph);
        const std::string morph = the_first_name_listed(refused_morph.refusal, "morph(s)");
        Params no_such_profile;
        no_such_profile["profile"] = "no-such-profile";
        the_refusal_leaves_the_value("set_profile", no_such_profile);
        Params no_camera_key;
        no_camera_key["frame"] = "99";
        the_refusal_leaves_the_value("motion_delete_camera_key", no_camera_key);
        Params no_curve_key;
        no_curve_key["bone"] = bone;
        no_curve_key["frame"] = "99";
        no_curve_key["channel"] = "rotation";
        no_curve_key["curve"] = "10,20,30,40";
        the_refusal_leaves_the_value("set_key_curve", no_curve_key);
        probe.check(!bone.empty(), "the refusal of a bone name lists the bones this model carries");
        probe.check(!morph.empty(), "the refusal of a morph name lists the morphs this model carries");

        //   The two recorded keys refuse by name when there is no recorded value to read: no step above the one this
        //   session stands on yet, so nothing has been recorded. A refusal is a reading too: the value stands still.
        Params no_step_yet;
        no_step_yet["bone"] = bone;
        no_step_yet["frame"] = "10";
        the_refusal_leaves_the_value("motion_restore_record", no_step_yet);
        Params no_step_yet_morph;
        no_step_yet_morph["morph"] = morph;
        no_step_yet_morph["frame"] = "20";
        the_refusal_leaves_the_value("motion_restore_morph_record", no_step_yet_morph);

        Params the_key;
        the_key["bone"] = bone;
        the_key["frame"] = "10";
        the_key["translation"] = "1,2,3";
        the_key["rotation"] = "0,0,0,1";
        the_write_moves_the_value("motion_set_key", the_key);

        Params the_curve;
        the_curve["bone"] = bone;
        the_curve["frame"] = "10";
        the_curve["channel"] = "rotation";
        the_curve["curve"] = "10,20,30,40";
        the_write_moves_the_value("set_key_curve", the_curve);

        Params the_controller;
        the_controller["name"] = bone;
        the_controller["frame"] = "12";
        the_controller["position"] = "4,5,6";
        the_write_moves_the_value("set_controller_value", the_controller);

        //   The pose this frame stands on is pinned BETWEEN the two keys around it: frame 10 carries (1,2,3) and frame
        //   12 carries (4,5,6), so the numbers the answer names below can only come from this motion's own sampling at
        //   frame 11 and from nowhere else - a copy of a neighbour would be one of those two, and neither is (2.5,...).
        Params the_pose;
        the_pose["bone"] = bone;
        the_pose["frame"] = "11";
        the_write_moves_the_value("keypose", the_pose);

        Params the_camera_key;
        the_camera_key["frame"] = "30";
        the_camera_key["look_at"] = "0,10,0";
        the_camera_key["angle"] = "0,0,0";
        the_camera_key["distance"] = "-30";
        the_camera_key["fov"] = "30";
        the_camera_key["perspective"] = "on";
        the_write_moves_the_value("motion_set_camera_key", the_camera_key);

        Params the_camera_delete;
        the_camera_delete["frame"] = "30";
        the_write_moves_the_value("motion_delete_camera_key", the_camera_delete);

        //   The one cell switch_physics writes is the document's own physics cell: read before and after, and the
        //   profile's name is the real name on both sides (the switch never writes a name of its own).
        const std::string state_before = probe.ask(host, "state").reading.text;
        const bool physics_before = probe.truth_cell(state_before, "physics");
        Params the_physics;
        the_physics["on"] = "off";
        the_write_moves_the_value("switch_physics", the_physics);
        const std::string state_after = probe.ask(host, "state").reading.text;
        const bool physics_after = probe.truth_cell(state_after, "physics");
        std::printf("step=%d edit-writes when=physics before=%s after=%s profile_before=%s profile_after=%s\n",
                    probe.next_step(), yes_no(physics_before), yes_no(physics_after),
                    probe.text_cell(state_before, "profile").c_str(), probe.text_cell(state_after, "profile").c_str());
        probe.check(physics_before && !physics_after, "switch_physics off turned the document's physics cell off");
        probe.check(probe.text_cell(state_before, "profile") == probe.text_cell(state_after, "profile"),
                    "switch_physics left the profile's name exactly as it stood");

        Params the_profile;
        the_profile["profile"] = "stable";
        the_write_moves_the_value("set_profile", the_profile);

        Params the_morph_key;
        the_morph_key["morph"] = morph;
        the_morph_key["frame"] = "20";
        the_morph_key["weight"] = "0.5";
        the_write_moves_the_value("motion_set_morph_key", the_morph_key);

        //   One step of the history, so the two recorded keys have a value to be read out of: the record of a key is
        //   the key the value one step back carries.
        std::printf("step=%d edit-writes when=checkpoint depth=%zu cursor=%zu\n", probe.next_step(),
                    host.the_session().history().depth(), host.the_session().history().cursor());
        probe.ask(host, "push_checkpoint");

        Params the_bone_delete;
        the_bone_delete["bone"] = bone;
        the_bone_delete["frame"] = "10";
        the_write_moves_the_value("motion_delete_key", the_bone_delete);

        Params the_bone_record;
        the_bone_record["bone"] = bone;
        the_bone_record["frame"] = "10";
        the_write_moves_the_value("motion_restore_record", the_bone_record);

        //   A frame neither the value nor the recorded value holds: the refusal is the other half of "the record is
        //   what the value one step back carries".
        Params no_recorded_key;
        no_recorded_key["bone"] = bone;
        no_recorded_key["frame"] = "40";
        the_refusal_leaves_the_value("motion_restore_record", no_recorded_key);

        //   The morph key is deleted the way the window deletes it: the key the view has selected, selected here with
        //   the product's own select_key.
        Params the_selection;
        the_selection["row"] = mmdm::session::RowIdentity{mmdm::session::RowKind::Morph, 0, std::string(), 0}.text();
        the_selection["frame"] = "20";
        probe.ask_with(host, "select_key", the_selection);
        the_write_moves_two_cells("delete_key", Params());

        Params the_morph_record;
        the_morph_record["morph"] = morph;
        the_morph_record["frame"] = "20";
        the_write_moves_the_value("motion_restore_morph_record", the_morph_record);
    }

    probe.say_done("edit-writes");
}

//   The picture probe: the three calls that answer for the picture - what one viewport pixel has under it, the frame
//   drawn into a file, and the four display switches that say what a frame looks like - on a host of its own. The
//   session it makes holds one model and a timeline that reaches frame 30, because a picture is drawn on a frame the
//   session can stand on. The reading and the file write no cell of the three values, and the same frame draws the same
//   bytes twice, which is what makes the picture the value's and not the clock's; the switches write the view and
//   nothing else.
void probe_the_picture(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("picture", host.the_session());

    struct Face {
        const char *name;
        bool view;
    };
    for (const Face &one : {Face{"pick", false}, Face{"render_frame", false}, Face{"render_display", true}}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(one.name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", one.name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && !face.document && face.view == one.view && !face.history,
                    std::string("the face of '") + one.name +
                        (one.view ? "' writes the view and nothing else" : "' writes none of the three values") +
                        " (it is read off the answer's own type)");
    }

    probe.ask(host, "new_project");
    Params the_session;
    the_session["start"] = "0";
    the_session["end"] = "30";
    probe.ask_with(host, "open_session", the_session);
    Params the_character_file;
    the_character_file["path"] = "assets/fixtures/chain-hang.pmx";
    probe.ask_with(host, "add_model", the_character_file);
    Params the_frame;
    the_frame["frame"] = "15";
    probe.ask_with(host, "set_frame", the_frame);
    //   A picture is drawn at the size of the viewport the view carries, so the probe puts the pair there first: the
    //   same cell a window writes when the pointer reports it.
    Params the_canvas;
    the_canvas["width"] = "64";
    the_canvas["height"] = "64";
    probe.ask_with(host, "instrument_set_the_viewport_pixels", the_canvas);
    probe.check(host.the_session().edit().models() == 1 && host.the_session().view().cursor() == 15 &&
                    host.the_session().view().gesture().site.width == 64 &&
                    host.the_session().view().gesture().site.height == 64,
                "the session this probe draws holds the one model it added, stands on frame 15, and carries the 64x64"
                " viewport it was told about");

    const std::string view_before = host.the_session().view().identity().hex();
    const std::string edit_before = host.the_session().edit().identity().hex();
    const std::string history_before = host.the_session().history().history_cell_identity().hex();
    const std::string model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 0);

    const std::string picture_path = "build/tmp/06b/picture.png";
    std::error_code directory_error;
    std::filesystem::create_directories(std::filesystem::path(picture_path).parent_path(), directory_error);

    //   The same call twice, on the same frame: the answer names the file and its bytes, and the second draw has to
    //   give back the very same bytes. Nothing between the two draws moves the value.
    const auto draw = [&probe, &host, &picture_path](const char *when) {
        Params the_picture;
        the_picture["output"] = picture_path;
        the_picture["device"] = "cpu";
        const OperatorResult drawn = probe.ask_with(host, "render_frame", the_picture);
        const mmdm::operators::OperatorOutput *written = drawn.outputs.empty() ? nullptr : &drawn.outputs.front();
        std::printf("step=%d picture when=%s path=%s bytes=%lld sha256=%s\n", probe.next_step(), when,
                    written == nullptr ? "-" : written->path.c_str(), written == nullptr ? 0LL : written->bytes,
                    written == nullptr ? "-" : written->sha256.c_str());
        probe.check(written != nullptr && written->path == picture_path && written->bytes > 0 &&
                        !written->sha256.empty(),
                    std::string("the picture drawn ") + when +
                        " is on disk and the answer carries its path, its bytes and its sha256");
        return written == nullptr ? std::string() : written->sha256;
    };
    const std::string drawn_once = draw("once");
    const std::string drawn_again = draw("again-on-the-same-frame");

    std::uintmax_t on_disk = 0;
    std::error_code size_error;
    on_disk = std::filesystem::file_size(std::filesystem::path(picture_path), size_error);
    std::printf("step=%d picture when=the-two-draws-compared same=%s bytes_on_disk=%llu\n", probe.next_step(),
                yes_no(!drawn_once.empty() && drawn_once == drawn_again), static_cast<unsigned long long>(on_disk));
    probe.check(!drawn_once.empty() && drawn_once == drawn_again,
                "the same frame draws the same bytes: the picture is a function of the value, not of the clock");

    //   Two pixels of that same 64x64 frame: the middle of it, and a corner of it. What is under each is the answer's
    //   own reading and is printed as it comes; the corner of a frame drawn at this size holds no marker.
    const auto pick_the_pixel = [&probe, &host, &model](const char *where, int x, int y) {
        Params the_pick;
        the_pick["x"] = std::to_string(x);
        the_pick["y"] = std::to_string(y);
        the_pick["width"] = "64";
        the_pick["height"] = "64";
        the_pick["model"] = model;
        const OperatorResult picked = probe.ask_with(host, "pick", the_pick);
        const std::string &text = picked.reading.text;
        std::printf("step=%d pick when=%s hit=%s handle=%s shape=%s bone=%s bone_name=%s controller=%s depth=%s"
                    " t=%s candidates=%s hits=%s\n",
                    probe.next_step(), where, yes_no(probe.truth_cell(text, "hit")),
                    probe.text_cell(text, "handle").c_str(), probe.text_cell(text, "shape").c_str(),
                    probe.number_cell(text, "bone").c_str(), probe.text_cell(text, "bone_name").c_str(),
                    probe.text_cell(text, "controller").c_str(), probe.number_cell(text, "depth").c_str(),
                    probe.number_cell(text, "t").c_str(), probe.number_cell(text, "candidates").c_str(),
                    probe.number_cell(text, "hits").c_str());
        return picked;
    };
    const OperatorResult the_middle = pick_the_pixel("the-middle", 32, 32);
    probe.check(!the_middle.refused,
                "the middle of the frame is answered as a reading: what is under it is the answer's own sentence");

    // The chain this fixture hangs is driven from its own fixed root, and a bone the physics drives is not a marker: the
    // two bones a pointer can take hold hang below the middle of the frame, so the pixel their markers do cover is asked
    // about as well - a pick that never hits would prove nothing about the hit side.
    const OperatorResult the_hanging = pick_the_pixel("the-hanging-bone", 32, 56);
    probe.check(probe.truth_cell(the_hanging.reading.text, "hit") && !the_hanging.refused,
                "the pixel the hanging bone's marker covers is a hit, and the answer names the bone it belongs to");

    const OperatorResult the_corner = pick_the_pixel("the-corner", 1, 1);
    probe.check(!probe.truth_cell(the_corner.reading.text, "hit") && !the_corner.refused,
                "the corner of that frame is under no marker, and the pick says so without failing");

    std::printf("step=%d picture when=after-the-readings-and-the-file %s\n", probe.next_step(),
                probe.identity_cells(host.the_session()).c_str());
    probe.check(host.the_session().edit().identity().hex() == edit_before,
                "the pick and the picture left the edit data alone, byte for byte");
    probe.check(host.the_session().view().identity().hex() == view_before,
                "the pick and the picture left the view alone, byte for byte (a pick moves no selection)");
    probe.check(host.the_session().history().history_cell_identity().hex() == history_before,
                "the pick and the picture left the history alone, byte for byte");

    //   The four display switches: one cell of the view, read before and after the one call that writes it. The line
    //   before is the cell itself (this layer has no reading that prints the four), the line after is the same cell plus
    //   what the answer says it wrote - and the two agree.
    const auto say_the_switches = [&probe, &host](const char *when, const std::string &answer_text) {
        const mmdm::cpu_render::DisplayOptions &display = host.the_session().view().display();
        const bool overlay = host.the_session().view().overlay();
        const auto on_off = [](bool cell) { return cell ? "on" : "off"; };
        std::printf("step=%d display when=%s gizmo=%s grid=%s axes=%s overlay=%s view_identity=%s\n", probe.next_step(),
                    when, on_off(display.gizmo), on_off(display.grid), on_off(display.axes), on_off(overlay),
                    host.the_session().view().identity().hex().c_str());
        return "display: gizmo=" + std::string(on_off(display.gizmo)) + " grid=" + on_off(display.grid) +
               " axes=" + on_off(display.axes) + " overlay=" + on_off(overlay) +
               (answer_text.empty() ? std::string() : "; the answer says " + answer_text);
    };
    const std::string switches_before = say_the_switches("before", std::string());
    const std::string view_before_the_display = host.the_session().view().identity().hex();
    const std::string edit_before_the_display = host.the_session().edit().identity().hex();
    const std::string history_before_the_display = host.the_session().history().history_cell_identity().hex();

    Params the_display;
    the_display["gizmo"] = "off";
    the_display["grid"] = "off";
    the_display["overlay"] = "on";
    const OperatorResult shown = probe.ask_with(host, "render_display", the_display);
    const std::string switches_after = say_the_switches("after", shown.reading.text);
    const bool the_view_moved = host.the_session().view().identity().hex() != view_before_the_display;
    const bool the_switches_are_the_ones_the_answer_names = shown.reading.text.find("gizmo=off") != std::string::npos &&
                                                            shown.reading.text.find("grid=off") != std::string::npos &&
                                                            shown.reading.text.find("axes=on") != std::string::npos &&
                                                            shown.reading.text.find("overlay=on") != std::string::npos;
    probe.check(the_view_moved, "render_display wrote the view: its identity moved");
    probe.check(switches_after.find("gizmo=off grid=off axes=on overlay=on") != std::string::npos,
                "the three switches this call named are the ones the view holds now, and the fourth (axes) is the one"
                " it did not name");
    probe.check(the_switches_are_the_ones_the_answer_names, "the answer's line names the four switches it wrote");
    probe.check(switches_before.find("gizmo=on grid=on axes=on overlay=off") != std::string::npos,
                "the view stood on the four display switches the new view is made with before this call");
    probe.check(host.the_session().edit().identity().hex() == edit_before_the_display,
                "render_display left the edit data alone, byte for byte");
    probe.check(host.the_session().history().history_cell_identity().hex() == history_before_the_display,
                "render_display left the history alone, byte for byte (a way of looking is not a step)");

    //   The counter-proof, forged from outside: a call that names none of the four is refused by name and the view stays
    //   where it stood - "a call that changes nothing is refused rather than counted as a press".
    const std::string view_before_the_refusal = host.the_session().view().identity().hex();
    const OperatorResult refused_display = probe.ask_with(host, "render_display", Params());
    std::printf("step=%d display when=refused-naming-none refused=%s view_same=%s\n", probe.next_step(),
                yes_no(refused_display.refused),
                yes_no(host.the_session().view().identity().hex() == view_before_the_refusal));
    probe.check(refused_display.refused && refused_display.refusal.find("at least one of --gizmo") != std::string::npos,
                "render_display refuses a call that names none of the four switches, by name");
    probe.check(host.the_session().view().identity().hex() == view_before_the_refusal,
                "that refusal left the view where it stood, byte for byte");

    std::error_code clean_error;
    std::filesystem::remove(std::filesystem::path(picture_path), clean_error);
    std::printf("step=%d picture when=cleaned path=%s gone=%s\n", probe.next_step(), picture_path.c_str(),
                yes_no(!std::filesystem::exists(picture_path)));
    probe.check(!std::filesystem::exists(picture_path), "the picture file this run drew is gone");

    probe.say_done("picture");
}

//   How many rows of a row-model reading hold at least one key on their own key_frames cell. The answer's own text is
//   the reading, so the count is taken out of it rather than out of a second copy of the rows the probe would keep.
long long the_rows_holding_a_key(const std::string &text) {
    const std::string cell = "\"key_frames\":[";
    long long holding = 0;
    for (std::size_t at = text.find(cell); at != std::string::npos; at = text.find(cell, at + cell.size())) {
        if (text.compare(at + cell.size(), 1, "]") != 0)
            holding++;
    }
    return holding;
}

//   The motion loaders' probe: one project with the chain fixture in it, a VMD's bone and morph keys into that model's
//   motion, the same value through a project file and back, a camera track onto the same scene, and the two refusals
//   each of the two calls makes by name. The view's current model is a cell this layer's add_model leaves alone, so the
//   probe stands the selection on the model it added with its own view write; the cells it reads (the row model, the
//   value's identity) are read against what stood before its own calls, so nothing another probe left behind changes a
//   reading of this one.
void probe_the_motion_loaders(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("motion-loaders", host.the_session());

    for (const char *name : {"open_motion", "open_camera"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && face.document && !face.view && !face.history,
                    std::string("the face of '") + name + "' writes the edit data and nothing else");
    }

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        probe.ask(host, "new_project");
        Params the_model_file;
        the_model_file["path"] = "assets/fixtures/chain-hang.pmx";
        probe.ask_with(host, "add_model", the_model_file);
        probe.ask(host, "instrument_stand_on_the_first_model");

        const long long end_frame_before = the_count_cell(probe, probe.ask(host, "state").reading.text, "end_frame");
        const std::string before_the_motion = host.the_session().edit().identity().hex();
        const std::string view_before_the_motion = host.the_session().view().identity().hex();
        const std::string history_before_the_motion = host.the_session().history().history_cell_identity().hex();
        const std::string rows_before_the_motion = probe.ask(host, "row_model").reading.text;
        const long long rows_before = the_count_cell(probe, rows_before_the_motion, "rows_total");
        const long long keyed_rows_before = the_rows_holding_a_key(rows_before_the_motion);

        Params the_motion_file;
        the_motion_file["path"] = "assets/fixtures/chain-hang.vmd";
        const OperatorResult opened = probe.ask_with(host, "open_motion", the_motion_file);
        const EditData &with_the_motion = host.the_session().edit();
        const mmdm::ModelValue *the_model = with_the_motion.model_at(0);
        const std::size_t bone_keys = the_model == nullptr ? 0 : the_model->motion().bone_keyframe_count();
        const std::size_t morph_keys = the_model == nullptr ? 0 : the_model->motion().morph_keyframe_count();
        const std::string rows_after_the_motion = probe.ask(host, "row_model").reading.text;
        const long long rows_after = the_count_cell(probe, rows_after_the_motion, "rows_total");
        const long long keyed_rows_after = the_rows_holding_a_key(rows_after_the_motion);
        const OperatorResult state_after_the_motion = probe.ask(host, "state");
        const long long end_frame_after = the_count_cell(probe, state_after_the_motion.reading.text, "end_frame");
        const std::string motion_identity = with_the_motion.identity().hex();
        std::printf(
            "step=%d motion-loaders when=open_motion ok=%s edit_before=%s edit_after=%s view_still=%s"
            " history_still=%s rows_total_before=%lld rows_total_after=%lld keyed_rows_before=%lld"
            " keyed_rows_after=%lld bone_keys=%zu morph_keys=%zu has_motion=%s end_frame_before=%lld"
            " end_frame_after=%lld\n",
            probe.next_step(), yes_no(opened.ok), before_the_motion.c_str(), motion_identity.c_str(),
            yes_no(host.the_session().view().identity().hex() == view_before_the_motion),
            yes_no(host.the_session().history().history_cell_identity().hex() == history_before_the_motion), rows_before,
            rows_after, keyed_rows_before, keyed_rows_after, bone_keys, morph_keys,
            yes_no(probe.truth_cell(state_after_the_motion.reading.text, "has_motion")), end_frame_before,
            end_frame_after);
        probe.check(opened.ok, "open_motion landed the file's bone and morph keys on the model this scene is on");
        probe.check(motion_identity != before_the_motion, "loading a motion moved the edit data's identity");
        probe.check(host.the_session().view().identity().hex() == view_before_the_motion &&
                        host.the_session().history().history_cell_identity().hex() == history_before_the_motion,
                    "loading a motion moved the view and the history over unwritten");
        probe.check(keyed_rows_before == 0 && keyed_rows_after > 0,
                    "the rows carrying a key grew from none to the rows the file's tracks land on");
        probe.check(bone_keys > 0, "the model's motion carries the bone keys of the file");
        probe.check(opened.reading.text.find("bone keys " + std::to_string(bone_keys)) != std::string::npos &&
                        opened.reading.text.find("morph keys " + std::to_string(morph_keys)) != std::string::npos,
                    "the answer names the keys the value now carries");
        probe.check(probe.truth_cell(state_after_the_motion.reading.text, "has_motion"),
                    "the state reading says the current model carries a motion");
        probe.check(end_frame_after > end_frame_before,
                    "the timeline's end followed the keys: the end frame the state reads grew with the file's last key");

        //   The keys the file brought are keys of the value: a project file takes them out and a load brings the same
        //   edit data back, down to the same 64 hex digits.
        const std::string the_project_file = "build/tmp/07a2/motion.mmdm";
        std::error_code directory_error;
        std::filesystem::create_directories(std::filesystem::path(the_project_file).parent_path(), directory_error);
        Params the_save;
        the_save["path"] = the_project_file;
        probe.ask_with(host, "save_project", the_save);
        Params the_open;
        the_open["path"] = the_project_file;
        probe.ask_with(host, "open_project", the_open);
        const EditData &came_back = host.the_session().edit();
        const mmdm::ModelValue *the_landed_model = came_back.model_at(0);
        std::printf("step=%d motion-loaders when=round-trip identity=%s same=%s models=%zu bone_keys=%zu\n",
                    probe.next_step(), came_back.identity().hex().c_str(),
                    yes_no(came_back.identity().hex() == motion_identity), came_back.models(),
                    the_landed_model == nullptr ? 0 : the_landed_model->motion().bone_keyframe_count());
        probe.check(came_back.identity().hex() == motion_identity,
                    "the motion travels through a project file and comes back as the same edit data");
        probe.check(the_landed_model != nullptr && the_landed_model->motion().bone_keyframe_count() == bone_keys,
                    "the bone keys the file brought are the keys the loaded project carries");
        //   The three numbers that say where the document ends are one fact, and a load writes them the way a save does:
        //   the frame a pin stands on is the end the document stands on, and an unpinned document's two end records are
        //   the same number. A load that wrote the start frame into that cell would move this value's identity against
        //   the very same value saved out of the session - a spelling, not a document.
        const mmdm::TimelineValue &came_back_timeline = came_back.project().timeline();
        const bool ends_are_one_fact = !came_back_timeline.end_pinned() &&
                                       came_back_timeline.pinned_end() == came_back.project().end_record() &&
                                       came_back.project().end_record() == came_back.project().end_live();
        std::printf("step=%d motion-loaders when=loaded-ends pinned=%s pinned_end=%d end_record=%d end_live=%d"
                    " start=%d\n",
                    probe.next_step(), yes_no(came_back_timeline.end_pinned()),
                    static_cast<int>(came_back_timeline.pinned_end()), came_back.project().end_record(),
                    came_back.project().end_live(), static_cast<int>(came_back_timeline.start_frame()));
        probe.check(ends_are_one_fact,
                    "the load wrote the document's three end numbers from the keys, the way a save writes them");

        //   The camera half: the keys land on the scene, the model keeps its own motion, and the scene's track goes
        //   from empty to the frames the file covers.
        const std::string before_the_camera = host.the_session().edit().identity().hex();
        const std::size_t camera_keys_before = host.the_session().edit().camera_keys().size();
        Params the_camera_file;
        the_camera_file["path"] = "assets/fixtures/camera-only.vmd";
        const OperatorResult camera_opened = probe.ask_with(host, "open_camera", the_camera_file);
        const EditData &with_the_camera = host.the_session().edit();
        const mmdm::ModelValue *the_model_after_the_camera = with_the_camera.model_at(0);
        std::printf("step=%d motion-loaders when=open_camera ok=%s camera_keys_before=%zu camera_keys_after=%zu"
                    " edit_before=%s edit_after=%s model_bone_keys=%zu\n",
                    probe.next_step(), yes_no(camera_opened.ok), camera_keys_before, with_the_camera.camera_keys().size(),
                    before_the_camera.c_str(), with_the_camera.identity().hex().c_str(),
                    the_model_after_the_camera == nullptr
                        ? 0
                        : the_model_after_the_camera->motion().bone_keyframe_count());
        probe.check(camera_opened.ok && camera_keys_before == 0 && with_the_camera.camera_keys().size() > 0,
                    "open_camera put the file's camera keys on the scene's own track");
        probe.check(with_the_camera.identity().hex() != before_the_camera,
                    "opening a camera track moved the edit data's identity");
        probe.check(with_the_camera.models() == 1 && the_model_after_the_camera != nullptr &&
                        the_model_after_the_camera->motion().bone_keyframe_count() == bone_keys,
                    "the camera track touched no model: the model keeps the motion it had");

        //   The counter-proof, forged from outside: a path that names no file and a file that is not a VMD are refused
        //   by name by both calls, and the value that was open is the value that stays.
        const std::string the_missing = "build/tmp/07a2/no-such-motion.vmd";
        const std::string the_not_a_vmd = "build/tmp/07a2/not-a-vmd.vmd";
        {
            std::ofstream broken(the_not_a_vmd, std::ios::binary);
            broken << "this file is not a VMD at all, and it is longer than the 30 byte signature";
        }
        for (const char *name : {"open_motion", "open_camera"}) {
            for (const std::string &path : {the_missing, the_not_a_vmd}) {
                const std::string standing = host.the_session().edit().identity().hex();
                Params the_call;
                the_call["path"] = path;
                const OperatorResult refused = probe.ask_with(host, name, the_call);
                const bool names_the_head = refused.refusal.find("not a VMD file") != std::string::npos;
                std::printf("step=%d motion-loaders when=refused name=%s path=%s refused=%s same=%s says=%s\n",
                            probe.next_step(), name, path.c_str(), yes_no(refused.refused),
                            yes_no(host.the_session().edit().identity().hex() == standing),
                            yes_no(path == the_not_a_vmd ? names_the_head : !refused.refusal.empty()));
                probe.check(refused.refused, std::string("the file ") + path + " is refused by name by " + name);
                probe.check(host.the_session().edit().identity().hex() == standing,
                            "a refused " + std::string(name) + " left the edit data as it was, cell for cell");
                probe.check(path == the_not_a_vmd ? names_the_head : !refused.refusal.empty(),
                            "the refusal of " + path + " says what is wrong with the file");
            }
        }

        std::error_code clean_error;
        std::filesystem::remove(std::filesystem::path(the_project_file), clean_error);
        std::filesystem::remove(std::filesystem::path(the_not_a_vmd), clean_error);
        std::printf("step=%d motion-loaders when=cleaned project=%s not_a_vmd=%s gone=%s\n", probe.next_step(),
                    the_project_file.c_str(), the_not_a_vmd.c_str(),
                    yes_no(!std::filesystem::exists(the_project_file) && !std::filesystem::exists(the_not_a_vmd)));
        probe.check(!std::filesystem::exists(the_project_file) && !std::filesystem::exists(the_not_a_vmd),
                    "the temporary files this run wrote are gone");
    }

    probe.say_done("motion-loaders");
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

    {
        mmdm::operators::Operator stand_on_the_model{"instrument_stand_on_the_first_model",
                                                     mmdm::operators::OperatorVisibility::Internal};
        stand_on_the_model.set_the_implementation(the_selection_stands_on_the_first_model);
        stand_on_the_model.summary = "the instrument's own write of the view: the selection stands on the first model";
        mmdm::operators::add_operator(stand_on_the_model);
    }
    register_the_gizmo_doors();

    {
        mmdm::operators::Operator set_the_canvas{"instrument_set_the_viewport_pixels",
                                                 mmdm::operators::OperatorVisibility::Internal};
        set_the_canvas.set_the_implementation(the_viewport_pixels_are);
        set_the_canvas.summary = "the instrument's own write of the view: the pixel pair of the viewport a picture is"
                                 " drawn on";
        set_the_canvas.params = {mmdm::operators::OperatorParam{"width", true, "the viewport's width in pixels", "",
                                                                mmdm::operators::ParamType::Integer, false},
                                 mmdm::operators::OperatorParam{"height", true, "the viewport's height in pixels", "",
                                                                mmdm::operators::ParamType::Integer, false}};
        mmdm::operators::add_operator(set_the_canvas);
    }

    std::array<Probe, 16> probes;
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
