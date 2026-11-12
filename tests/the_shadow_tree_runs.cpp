#include "core/edit_data.h"
#include "core/log_line.h"
#include "core/merkle.h"
#include "host_next/session_host.h"
#include "operators_next/derived_store.h"
#include "operators_next/loaders_family.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/answer.h"
#include "operators_next/door.h"
#include "operators_next/state.h"
#include "operators_next/rig_family.h"
#include "operators_next/row_model.h"
#include "operators_next/scene_family.h"
#include "operators_next/state_family.h"
#include "operators_next/values.h"
#include "operators_next/writing_family.h"
#include "session/frame_cells.h"
#include "session/undo.h"
#include "session/view.h"
#include "session/view_write.h"
#include "session_next/session.h"

#include <cstddef>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <system_error>

namespace {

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

long long count_cell(const std::string &text, const char *name) {
    const std::string cell = number_cell(text, name);
    return cell == "-" ? -1 : std::stoll(cell);
}

std::string order_cell(const EditData &edit) {
    std::string order;
    for (const std::string &identity : mmdm::operators::the_model_order(edit))
        order += (order.empty() ? "" : ",") + identity;
    return order.empty() ? std::string("(none)") : order;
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
    mmdm::operators::register_the_writing_family();
    mmdm::operators::register_the_loaders_family();
    mmdm::operators::register_the_scene_family();
    {
        std::string names;
        for (const std::string &one : mmdm::operators::Registry::instance().names())
            names += (names.empty() ? "" : ",") + one;
        std::printf("registry names=%s\n", names.c_str());
        check(mmdm::operators::Registry::instance().find("state") != nullptr, "the registry holds 'state'");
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

        //   The cells a call names land in the document's own cells, and nothing else moves.
        Params the_opening;
        the_opening["start"] = "10";
        the_opening["end"] = "20";
        the_opening["profile"] = "none";
        the_opening["camera_aspect"] = "1.5";
        ask_with(host, "open_session", the_opening);
        const EditData &named = host.the_session().edit();
        std::printf("step=%d opened-session-cells start=%d end_pinned=%s pinned_end=%d physics=%s substeps=%d"
                    " aspect=%.1f project_path=%s\n",
                    next_step(), static_cast<int>(named.start_frame()), yes_no(named.project().timeline().end_pinned()),
                    static_cast<int>(named.project().timeline().pinned_end()),
                    yes_no(named.project().session().physics), named.project().session().substeps,
                    static_cast<double>(named.project().viewport().camera_aspect),
                    mmdm::operators::the_state().project_path.empty() ? "(cleared)" : "(kept)");
        check(named.start_frame() == 10 && named.project().timeline().end_pinned() &&
                  named.project().timeline().pinned_end() == 20,
              "the session the call named carries the timeline span it named");
        check(!named.project().session().physics && named.project().session().substeps == 2,
              "the profile 'none' landed as the stepper off, and the substep count is the empty document's own");
        check(named.project().viewport().camera_aspect == 1.5f, "the camera aspect the call named landed");
        check(mmdm::operators::the_state().project_path.empty() &&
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

        ask(host, "new_project");
        const std::string made_identity = host.the_session().edit().identity().hex();
        std::printf("step=%d project-round-trip when=new identity=%s models=%zu camera_keys=%zu\n", next_step(),
                    made_identity.c_str(), host.the_session().edit().models(),
                    host.the_session().edit().camera_keys().size());
        check(host.the_session().edit().models() == 0 && host.the_session().edit().camera_keys().size() == 0,
              "the project this run made holds no model and no camera key");

        Params the_save;
        the_save["path"] = round_trip;
        const OperatorResult saved = ask_with(host, "save_project", the_save);
        const mmdm::operators::OperatorOutput *written = saved.outputs.empty() ? nullptr : &saved.outputs.front();
        std::printf("step=%d project-round-trip when=saved path=%s bytes=%lld sha256=%s\n", next_step(),
                    written == nullptr ? "-" : written->path.c_str(), written == nullptr ? 0LL : written->bytes,
                    written == nullptr ? "-" : written->sha256.c_str());
        check(written != nullptr && written->path == round_trip && written->bytes > 0,
              "the save wrote the project file this run named, and the answer carries its bytes");

        Params the_open;
        the_open["path"] = round_trip;
        ask_with(host, "open_project", the_open);
        const std::string opened_identity = host.the_session().edit().identity().hex();
        std::printf("step=%d project-round-trip when=opened identity=%s same=%s\n", next_step(),
                    opened_identity.c_str(), yes_no(opened_identity == made_identity));
        check(opened_identity == made_identity,
              "the project this run saved loads back as the same edit data, byte for byte");

        std::printf("step=%d session when=after-load %s\n", next_step(), identity_cells(host.the_session()).c_str());
        check(host.the_session().view().identity().hex() == view_before_the_load,
              "the load moved the view over unwritten");
        check(host.the_session().history().history_cell_identity().hex() == history_before_the_load,
              "the load moved the history over unwritten");

        //   The second round trip: the value the load handed over writes the same bytes, and those bytes load as the
        //   same value. "Opening a document and saving it again does not change it" is one promise, not two.
        const OperatorResult saved_again = ask_with(host, "save_project", the_save);
        const mmdm::operators::OperatorOutput *written_again =
            saved_again.outputs.empty() ? nullptr : &saved_again.outputs.front();
        const bool the_same_bytes =
            written != nullptr && written_again != nullptr && written_again->sha256 == written->sha256;
        std::printf("step=%d project-round-trip when=saved-again path=%s bytes=%lld sha256=%s same-bytes=%s\n",
                    next_step(), written_again == nullptr ? "-" : written_again->path.c_str(),
                    written_again == nullptr ? 0LL : written_again->bytes,
                    written_again == nullptr ? "-" : written_again->sha256.c_str(), yes_no(the_same_bytes));
        check(the_same_bytes, "saving the value the load handed over writes the same bytes, byte for byte");

        ask_with(host, "open_project", the_open);
        const std::string opened_again = host.the_session().edit().identity().hex();
        std::printf("step=%d project-round-trip when=opened-again identity=%s same=%s\n", next_step(),
                    opened_again.c_str(), yes_no(opened_again == opened_identity));
        check(opened_again == opened_identity,
              "the bytes the second save wrote load as the same edit data as the first open");

        const OperatorResult loaded_state = ask(host, "state");
        std::printf("step=%d state-cells when=after-load save_point=%s project_path=%s dirty=%s\n", next_step(),
                    text_cell(loaded_state.reading.text, "save_point").c_str(),
                    text_cell(loaded_state.reading.text, "project_path").c_str(),
                    yes_no(truth_cell(loaded_state.reading.text, "dirty")));
        check(text_cell(loaded_state.reading.text, "project_path") == round_trip,
              "the state says the file this run opened is the session's project path");
        check(!truth_cell(loaded_state.reading.text, "dirty"),
              "the state says the value stands at the save point this load wrote");

        const OperatorResult loaded_evidence = ask(host, "evidence");
        const bool says_no_model = loaded_evidence.refusal.find("no current model") != std::string::npos;
        std::printf("step=%d evidence-cells when=after-load refused=%s says-no-current-model=%s\n", next_step(),
                    yes_no(loaded_evidence.refused), yes_no(says_no_model));
        check(loaded_evidence.refused && says_no_model,
              "the evidence of the loaded project refuses over the model it has none of");

        //   A pinned end is a cell of the value and not of the run: it goes out to a file and comes back pinned at the
        //   same frame, with the same identity.
        const std::string pinned_path = "build/tmp/07a/pinned.mmdm";
        Params the_span;
        the_span["start"] = "10";
        the_span["end"] = "20";
        ask_with(host, "open_session", the_span);
        const std::string pinned_identity = host.the_session().edit().identity().hex();
        Params the_pinned;
        the_pinned["path"] = pinned_path;
        ask_with(host, "save_project", the_pinned);
        ask_with(host, "open_project", the_pinned);
        const EditData &came_back = host.the_session().edit();
        const bool the_same_span = came_back.project().timeline().end_pinned() &&
                                   came_back.project().timeline().pinned_end() == 20 &&
                                   came_back.identity().hex() == pinned_identity;
        std::printf("step=%d pinned-round-trip start=%d end_pinned=%s pinned_end=%d same=%s\n", next_step(),
                    static_cast<int>(came_back.start_frame()), yes_no(came_back.project().timeline().end_pinned()),
                    static_cast<int>(came_back.project().timeline().pinned_end()),
                    yes_no(came_back.identity().hex() == pinned_identity));
        check(the_same_span,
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
        const OperatorResult refused_open = ask_with(host, "open_project", the_broken);
        std::printf("step=%d project-round-trip when=refused refused=%s same=%s\n", next_step(),
                    yes_no(refused_open.refused),
                    yes_no(host.the_session().edit().identity().hex() == standing_identity));
        check(refused_open.refused, "a file that is not a project is refused by name");
        check(host.the_session().edit().identity().hex() == standing_identity,
              "a refused open left the edit data as it was, cell for cell");

        std::error_code clean_error;
        std::filesystem::remove(std::filesystem::path(round_trip), clean_error);
        std::filesystem::remove(std::filesystem::path(not_a_project), clean_error);
        std::filesystem::remove(std::filesystem::path(pinned_path), clean_error);
        std::printf("step=%d project-round-trip when=cleaned path=%s gone=%s\n", next_step(), round_trip.c_str(),
                    yes_no(!std::filesystem::exists(round_trip) && !std::filesystem::exists(not_a_project) &&
                           !std::filesystem::exists(pinned_path)));
        check(!std::filesystem::exists(round_trip) && !std::filesystem::exists(not_a_project) &&
                  !std::filesystem::exists(pinned_path),
              "the temporary project files this run wrote are gone");

        //   The scene trio: a project gains a model through the same door a project load reads its models through, the
        //   bytes it saves load back as the same value, the model moves, two calls that name a model the way a position
        //   does are refused by name, and the model leaves the scene again.
        {
            for (const char *name : {"add_model", "delete_model", "move_model"}) {
                const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
                const bool there = registered != nullptr;
                const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
                std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document),
                            yes_no(face.view), yes_no(face.history));
                check(there && face.document && !face.view && !face.history,
                      std::string("the face of '") + name + "' writes the edit data and nothing else");
            }

            ask(host, "new_project");
            const std::string before_the_model = host.the_session().edit().identity().hex();
            const OperatorResult rows_before_the_model = ask(host, "row_model");
            const long long rows_before = count_cell(rows_before_the_model.reading.text, "rows_total");

            //   The counter-proof, forged from outside: a path that names no file is refused by name, and the empty
            //   project that was open is the value it was.
            Params a_missing_file;
            a_missing_file["path"] = "build/tmp/07b1/no-such-model.pmx";
            const OperatorResult refused_add = ask_with(host, "add_model", a_missing_file);
            std::printf("step=%d scene when=refused-a-missing-file refused=%s same=%s\n", next_step(),
                        yes_no(refused_add.refused),
                        yes_no(host.the_session().edit().identity().hex() == before_the_model));
            check(refused_add.refused, "a model file this tree does not hold is refused by name");
            check(host.the_session().edit().identity().hex() == before_the_model,
                  "a refused add left the edit data as it was, cell for cell");

            Params the_model_file;
            the_model_file["path"] = ".dsh/tda/miku.pmx";
            const OperatorResult added = ask_with(host, "add_model", the_model_file);
            const OperatorResult rows_after_the_model = ask(host, "row_model");
            const long long rows_after = count_cell(rows_after_the_model.reading.text, "rows_total");
            const long long bone_rows = count_cell(rows_after_the_model.reading.text, "bone_rows");
            std::printf("step=%d scene when=added ok=%s models=%zu identity_before=%s identity_after=%s"
                        " rows_total_before=%lld rows_total_after=%lld bone_rows=%lld\n",
                        next_step(), yes_no(added.ok), host.the_session().edit().models(), before_the_model.c_str(),
                        host.the_session().edit().identity().hex().c_str(), rows_before, rows_after, bone_rows);
            check(added.ok, "add_model appended the model this run named");
            check(host.the_session().edit().models() == 1, "the scene the new project opened holds one model");
            check(host.the_session().edit().identity().hex() != before_the_model,
                  "adding a model moved the edit data's identity");
            check(rows_after > rows_before, "the row model grew by the rows the added model's own skeleton spells");
            check(bone_rows > 0, "the added model brought its bones into the row model");
            const mmdm::session::ParsedAssetCache &assets_after_the_add = mmdm::operators::the_derived_store().assets;
            const long long parses_after_the_add = assets_after_the_add.parses();
            std::printf("step=%d scene when=assets parses=%lld hits=%lld assets=%zu\n", next_step(),
                        parses_after_the_add, assets_after_the_add.hits(), assets_after_the_add.asset_count());
            check(parses_after_the_add == 1 && assets_after_the_add.asset_count() == 1,
                  "the file add_model read is the one parsed asset the store holds");

            const std::string the_scene_file = "build/tmp/07b1/scene.mmdm";
            std::error_code scene_error;
            std::filesystem::create_directories(std::filesystem::path(the_scene_file).parent_path(), scene_error);
            Params the_scene_save;
            the_scene_save["path"] = the_scene_file;
            ask_with(host, "save_project", the_scene_save);
            const std::string saved_with_a_model = host.the_session().edit().identity().hex();
            Params the_scene_open;
            the_scene_open["path"] = the_scene_file;
            ask_with(host, "open_project", the_scene_open);
            const std::string opened_with_a_model = host.the_session().edit().identity().hex();
            std::printf("step=%d scene when=round-trip identity=%s same=%s models=%zu\n", next_step(),
                        opened_with_a_model.c_str(), yes_no(opened_with_a_model == saved_with_a_model),
                        host.the_session().edit().models());
            check(opened_with_a_model == saved_with_a_model,
                  "the model this run added travels through a project file and comes back as the same edit data");
            const mmdm::session::ParsedAssetCache &assets_after_the_open = mmdm::operators::the_derived_store().assets;
            std::printf("step=%d scene when=assets-after-the-open parses=%lld hits=%lld assets=%zu\n", next_step(),
                        assets_after_the_open.parses(), assets_after_the_open.hits(),
                        assets_after_the_open.asset_count());
            check(assets_after_the_open.parses() == parses_after_the_add,
                  "the load read the file a model names through the cache add_model filled, not a second parse");

            const std::string the_named_model = mmdm::operators::the_model_order(host.the_session().edit()).front();
            Params the_move;
            the_move["identity"] = the_named_model;
            the_move["to"] = "0";
            const std::string order_before_the_move = order_cell(host.the_session().edit());
            const OperatorResult moved = ask_with(host, "move_model", the_move);
            std::printf("step=%d scene when=moved identity=%s order_before=%s order_after=%s ok=%s\n", next_step(),
                        the_named_model.c_str(), order_before_the_move.c_str(),
                        order_cell(host.the_session().edit()).c_str(), yes_no(moved.ok));
            check(moved.ok && host.the_session().edit().models() == 1,
                  "the move of the one model this scene holds ran and kept the scene");
            const std::string standing_order = order_cell(host.the_session().edit());

            Params by_position;
            by_position["identity"] = "0";
            by_position["to"] = "0";
            const OperatorResult refused_position = ask_with(host, "move_model", by_position);
            const bool position_is_not_an_identity =
                refused_position.refusal.find("position is not an identity") != std::string::npos;
            std::printf("step=%d scene when=refused-a-position refused=%s says-a-position-is-not-an-identity=%s\n",
                        next_step(), yes_no(refused_position.refused), yes_no(position_is_not_an_identity));
            check(refused_position.refused && position_is_not_an_identity,
                  "a move that names a position instead of an identity is refused by name");

            Params a_stranger;
            a_stranger["identity"] = "#99";
            a_stranger["to"] = "0";
            const OperatorResult refused_stranger = ask_with(host, "move_model", a_stranger);
            const bool no_such_identity =
                refused_stranger.refusal.find("no model of this scene carries the identity") != std::string::npos;
            std::printf("step=%d scene when=refused-a-stranger refused=%s says-no-model-carries-it=%s\n", next_step(),
                        yes_no(refused_stranger.refused), yes_no(no_such_identity));
            check(refused_stranger.refused && no_such_identity,
                  "a move that names an identity this scene does not carry is refused by name");
            check(order_cell(host.the_session().edit()) == standing_order,
                  "the two refused moves left the scene's order exactly as it stood");

            Params the_deletion;
            the_deletion["model"] = the_named_model;
            const OperatorResult removed = ask_with(host, "delete_model", the_deletion);
            const OperatorResult state_after_the_deletion = ask(host, "state");
            const OperatorResult rows_after_the_deletion = ask(host, "row_model");
            std::printf("step=%d scene when=deleted ok=%s models=%zu instances=%s rows_total=%lld\n", next_step(),
                        yes_no(removed.ok), host.the_session().edit().models(),
                        number_cell(state_after_the_deletion.reading.text, "instances").c_str(),
                        count_cell(rows_after_the_deletion.reading.text, "rows_total"));
            check(removed.ok && host.the_session().edit().models() == 0,
                  "delete_model took the one model out of the scene");
            check(number_cell(state_after_the_deletion.reading.text, "instances") == "0",
                  "the state reading says the scene holds 0 model instances again");
            check(count_cell(rows_after_the_deletion.reading.text, "rows_total") == rows_before,
                  "the row model is back to the rows an empty scene has");
            std::filesystem::remove(std::filesystem::path(the_scene_file), scene_error);
        }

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

    std::printf("instrument done steps=%d failures=%d\n", steps, failures);
    if (failures == 0)
        return 0;
    std::printf("[FAIL] instrument: %d step(s) reported failure\n", failures);
    return 2;
}
