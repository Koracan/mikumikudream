#include "core/edit_data.h"
#include "core/log_line.h"
#include "core/merkle.h"
#include "host_next/session_host.h"
#include "operators_next/answer.h"
#include "operators_next/derived_store.h"
#include "operators_next/digest_family.h"
#include "operators_next/edit_writes.h"
#include "operators_next/door.h"
#include "operators_next/history_family.h"
#include "operators_next/ledger_family.h"
#include "operators_next/loaders_family.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/rig_family.h"
#include "operators_next/row_model.h"
#include "operators_next/scene_family.h"
#include "operators_next/state.h"
#include "operators_next/state_family.h"
#include "operators_next/values.h"
#include "operators_next/writing_family.h"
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

//   The parts every probe shares: its own step and failure counters, the calls it makes on the host it made, and the
//   cells it reads out of an answer's own text. One probe owns one family's readings, so a family's steps move no other
//   family's counts and no part of the instrument is shared mutable state.
class Probe {
  public:
    //   The line a probe opens with: the session it made, and the two checks that say this session starts empty. The
    //   cells are printed rather than only checked, because the readings below name identities this line is the origin
    //   of.
    void say_a_new_host(const char *family, const Session &the_session) {
        std::printf("probe=%s host=new %s models=%zu depth=%zu cursor=%zu\n", family,
                    identity_cells(the_session).c_str(), the_session.edit().models(), the_session.history().depth(),
                    the_session.history().cursor());
        check(the_session.edit().models() == 0, std::string("the host '") + family + "' made holds no model");
        check(the_session.history().depth() == 0, std::string("the host '") + family + "' made holds no step");
    }

    void say_done(const char *family) const {
        std::printf("probe=%s done steps=%d failures=%d\n", family, steps_, failures_);
    }

    void check(bool ok, const std::string &what) {
        std::printf("[%s] %s\n", ok ? " ok " : "FAIL", what.c_str());
        if (!ok)
            failures_++;
    }

    int steps() const { return steps_; }
    int failures() const { return failures_; }

    int next_step() { return ++steps_; }

    void say_store(const char *when) {
        const mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
        std::printf("step=%d store when=%s held_bytes=%lld budget_bytes=%lld frames=%zu\n", next_step(), when,
                    store.held_bytes(), store.budget_bytes, store.frames.size());
    }

    OperatorResult ask(mmdm::host::SessionHost &host, const char *name) { return ask_with(host, name, Params()); }

    OperatorResult ask_with(mmdm::host::SessionHost &host, const char *name, const Params &params) {
        OperatorResult answer;
        const CallStatus status = host.call(name, params, answer);
        say_reading(next_step(), name, status, answer);
        check(status == CallStatus::Ran, std::string("the door ran '") + name + "'");
        return answer;
    }

    //   The instrument reads the answer's own text instead of keeping a second copy of the cells beside it: the text
    //   is the answer.
    std::string text_cell(const std::string &text, const char *name) const {
        const std::string key = std::string("\"") + name + "\":\"";
        const std::size_t at = text.find(key);
        if (at == std::string::npos)
            return std::string("-");
        const std::size_t from = at + key.size();
        const std::size_t to = text.find('"', from);
        return to == std::string::npos ? std::string("-") : text.substr(from, to - from);
    }

    std::string number_cell(const std::string &text, const char *name) const {
        const std::string key = std::string("\"") + name + "\":";
        const std::size_t at = text.find(key);
        if (at == std::string::npos)
            return std::string("-");
        const std::size_t from = at + key.size();
        const std::size_t to = text.find_first_of(",}", from);
        return to == std::string::npos ? std::string("-") : text.substr(from, to - from);
    }

    std::string array_cell(const std::string &text, const char *name) const {
        const std::string key = std::string("\"") + name + "\":[";
        const std::size_t at = text.find(key);
        if (at == std::string::npos)
            return std::string("-");
        const std::size_t from = at + key.size() - 1;
        const std::size_t to = text.find(']', from);
        return to == std::string::npos ? std::string("-") : text.substr(from, to - from + 1);
    }

    bool truth_cell(const std::string &text, const char *name) const {
        return text.find(std::string("\"") + name + "\":true") != std::string::npos;
    }

    std::string identity_prefix(const Identity &identity) const { return identity.hex().substr(0, 16); }

    std::string identity_cells(const Session &the_session) const {
        return "view_identity=" + the_session.view().identity().hex() +
               " edit_identity=" + the_session.edit().identity().hex() +
               " history_cell=" + the_session.history().history_cell_identity().hex();
    }

  private:
    //   One line per call: the name it was made by, the shape it answered with, how the door judged it, the cells this
    //   run names as that reading's key, and the answer's own text.
    void say_reading(int step, const char *name, CallStatus status, const OperatorResult &answer) const {
        const std::string why = answer.refusal.empty() ? std::string("-") : answer.refusal;
        std::printf("step=%d reading name=%s shape=%s door=%s ok=%s refused=%s refusal=\"%s\" text=%s\n", step, name,
                    shape_name(answer.reading.shape), mmdm::operators::call_status_text(status, answer.ok).c_str(),
                    yes_no(answer.ok), yes_no(answer.refused), why.c_str(), answer.reading.text.c_str());
    }

    int steps_ = 0;
    int failures_ = 0;
};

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

//   The two cells this probe reads out of the scene: a count that may be absent (a reading that answered no text has
//   none, and -1 is what a check then goes red on), and the scene's order as the identities a reader sees.
long long the_count_cell(const Probe &probe, const std::string &text, const char *name) {
    const std::string cell = probe.number_cell(text, name);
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

        //   Two models: the character the ticket names, and a sample this tree carries. Two instances of one file would
        //   also do; two files make the order's two identities two different records as well.
        Params the_character_file;
        the_character_file["path"] = ".dsh/tda/miku.pmx";
        const OperatorResult added = probe.ask_with(host, "add_model", the_character_file);
        const OperatorResult rows_after_the_first_add = probe.ask(host, "row_model");
        const long long rows_after_one_model =
            the_count_cell(probe, rows_after_the_first_add.reading.text, "rows_total");
        const long long bone_rows = the_count_cell(probe, rows_after_the_first_add.reading.text, "bone_rows");

        Params the_sample_file;
        the_sample_file["path"] = "assets/fixtures/arms-without-ik.pmx";
        const OperatorResult added_the_sample = probe.ask_with(host, "add_model", the_sample_file);
        const long long rows_after_two_models =
            the_count_cell(probe, probe.ask(host, "row_model").reading.text, "rows_total");
        std::printf("step=%d scene when=added ok=%s models=%zu identity_before=%s identity_after=%s"
                    " rows_total_before=%lld rows_total_after=%lld bone_rows=%lld rows_total_with_both=%lld"
                    " order=%s\n",
                    probe.next_step(), yes_no(added.ok && added_the_sample.ok), host.the_session().edit().models(),
                    before_the_models.c_str(), host.the_session().edit().identity().hex().c_str(), rows_before,
                    rows_after_one_model, bone_rows, rows_after_two_models,
                    the_order_cell(host.the_session().edit()).c_str());
        probe.check(added.ok && added_the_sample.ok, "add_model appended both model files this run named");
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

//   The two view cells this probe writes for itself: which model the selection stands on, and which key the view has
//   selected. A call that writes the edit data leaves the view alone, so these two are the probe's own (the same shape
//   as the cursor writer above).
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

AnswerWith<View> the_key_is_selected(const Params &params, const EditData &, const View &view, const EditStack &) {
    mmdm::session::Selection selection = view.selection();
    selection.key.present = true;
    selection.key.row = mmdm::operators::param_text(params, "row");
    selection.key.frame = static_cast<mmdm::FrameIndex>(std::stoi(mmdm::operators::param_text(params, "frame")));
    AnswerWith<View> answer;
    answer.view() = mmdm::session::write_the_selection(view, selection);
    return answer;
}

//   The edit-writes probe: one project with the chain fixture in it, then every one of the thirteen write doors once.
//   Each call is read on its own three cells - the edit data moved, the view and the history cell did not - and the
//   refusals are read the same way: a call refused by name leaves the value byte for byte where it stood.
void probe_the_edit_writes(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("edit-writes", host.the_session());

    const char *const the_writers[] = {"delete_key",          "keypose",              "motion_delete_camera_key",
                                       "motion_delete_key",   "motion_restore_morph_record", "motion_restore_record",
                                       "motion_set_camera_key", "motion_set_key",     "motion_set_morph_key",
                                       "set_controller_value", "set_key_curve",      "set_profile",
                                       "switch_physics"};
    for (const char *name : the_writers) {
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

        Params the_key;
        the_key["bone"] = bone;
        the_key["frame"] = "10";
        the_key["translation"] = "1,2,3";
        the_key["rotation"] = "0,0,0,1";
        the_write_moves_the_value("motion_set_key", the_key);

        Params the_pose;
        the_pose["bone"] = bone;
        the_pose["frame"] = "11";
        the_write_moves_the_value("keypose", the_pose);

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

        //   The morph key is deleted the way the window deletes it: the key the view has selected.
        Params the_selection;
        the_selection["row"] = mmdm::session::RowIdentity{mmdm::session::RowKind::Morph, 0, std::string(), 0}.text();
        the_selection["frame"] = "20";
        probe.ask_with(host, "instrument_select_a_key", the_selection);
        the_write_moves_the_value("delete_key", Params());

        Params the_morph_record;
        the_morph_record["morph"] = morph;
        the_morph_record["frame"] = "20";
        the_write_moves_the_value("motion_restore_morph_record", the_morph_record);
    }

    probe.say_done("edit-writes");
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

        mmdm::operators::Operator select_a_key{"instrument_select_a_key",
                                               mmdm::operators::OperatorVisibility::Internal};
        select_a_key.set_the_implementation(the_key_is_selected);
        select_a_key.summary = "the instrument's own write of the view: the key this row and frame name is the selected"
                               " key";
        select_a_key.params = {
            mmdm::operators::OperatorParam{"row", true, "the row identity of the key this probe selects", "",
                                           mmdm::operators::ParamType::Text, false},
            mmdm::operators::OperatorParam{"frame", true, "the frame of the key this probe selects", "",
                                           mmdm::operators::ParamType::Integer, false}};
        mmdm::operators::add_operator(select_a_key);
    }

    std::array<Probe, 10> probes;
    probe_the_state(probes[0]);
    probe_the_rows(probes[1]);
    probe_the_rig(probes[2]);
    probe_the_digest(probes[3]);
    probe_the_ledger(probes[4]);
    probe_the_history(probes[5]);
    probe_the_loaders(probes[6]);
    probe_the_writes(probes[7]);
    probe_the_scene(probes[8]);
    probe_the_edit_writes(probes[9]);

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
