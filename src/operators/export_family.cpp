#include "operators/export_family.h"

#include "bake/engine.h"
#include "session/edit_data.h"
#include "core/export_report.h"
#include "core/file_ops.h"
#include "core/log_line.h"
#include "core/path_text.h"
#include "core/physics_profile.h"
#include "core/progress.h"
#include "core/switch.h"
#include "eval/vmd_draft.h"
#include "io/nanoem_support.h"
#include "operators/derived_store.h"
#include "operators/operator.h"
#include "operators/registry.h"
#include "operators/answer.h"
#include "operators/bytes_on_disk.h"
#include "operators/export_table.h"
#include "operators/reading_text.h"
#include "operators/state.h"
#include "operators/values.h"
#include "report/digest.h"
#include "report/manifest.h"
#include "io/text_spelling.h"

#include <cstdint>
#include <exception>
#include <filesystem>
#include <memory>
#include <string>
#include <system_error>
#include <thread>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

namespace {

//   The table's own bookkeeping, in one place: every reader takes the table's mutex, and the flights are joined
//   there too, so a finished flight never stays in the table for longer than the next reader.

//   A flight whose worker has reached its own end is joined and let go of here: the table holds threads, and a
//   thread nobody joins is one the process would end under.
void reap_the_finished_flights(ExportTable &table) {
    for (auto it = table.flying.begin(); it != table.flying.end();) {
        if (!(*it)->done.load()) {
            ++it;
            continue;
        }
        if ((*it)->worker.joinable())
            (*it)->worker.join();
        it = table.flying.erase(it);
    }
}

std::shared_ptr<ExportFlight> the_one_in_flight(ExportTable &table) {
    std::lock_guard<std::mutex> lock(table.mutex);
    reap_the_finished_flights(table);
    return table.flying.empty() ? nullptr : table.flying.back();
}

ExportProgress the_last_report(ExportTable &table) {
    std::lock_guard<std::mutex> lock(table.mutex);
    reap_the_finished_flights(table);
    if (!table.last)
        return ExportProgress{};
    std::lock_guard<std::mutex> flight_lock(table.last->mutex);
    return table.last->report;
}

bool ask_the_flights_to_stop(ExportTable &table) {
    std::lock_guard<std::mutex> lock(table.mutex);
    reap_the_finished_flights(table);
    bool asked = false;
    for (const std::shared_ptr<ExportFlight> &flight : table.flying) {
        std::lock_guard<std::mutex> flight_lock(flight->mutex);
        if (flight->report.finished)
            continue;
        flight->cancel.store(true);
        asked = true;
    }
    return asked;
}

std::string the_cancel_landing(const ExportProgress &report) {
    if (report.frame_last <= 0)
        return "before frame 1 of " + std::to_string(report.frame_total);
    if (report.stages > 0 && !report.stage.empty() && report.frame_last >= report.frame_total) {
        return "after frame " + std::to_string(report.frame_last) + " of " + std::to_string(report.frame_total) +
               " (the frame bake was complete), inside the '" + report.stage + "' stage at step " +
               std::to_string(report.stage_step) + "/" + std::to_string(report.stage_steps);
    }
    return "at frame " + std::to_string(report.frame_last) + " of " + std::to_string(report.frame_total);
}

std::string the_cancelled_verdict(const ExportFlight &flight, const ExportProgress &report) {
    return "export baked VMD " + io::quote(report.product_path) + ": CANCELLED " + the_cancel_landing(report) +
           " (a cancel was asked for while the bake was running) - NOTHING WAS INSTALLED: the target " +
           io::quote(report.product_path) +
           (flight.target_existed ? " was not written by a single byte (the file that was already there still holds"
                                    " the same bytes)"
                                  : " was not created at all") +
           ", no part file was left behind, and the temporary directory " + io::quote(report.scratch) +
           " and the motion it held are deleted as the bake winds down; an export is not an undoable action, so none"
           " of the three values was touched";
}

//   The worker's only entry into the flight: fold one event into the record, and notice a cancel at the next frame
//   boundary - the frames after it are not progress of this flight. The cancel is not the end of the job: the bake
//   still has to reach its own end, and only then does the record say finished.
void fold_the_export_event(const std::shared_ptr<ExportFlight> &flight, const OperatorProgress &event) {
    std::lock_guard<std::mutex> lock(flight->mutex);
    ExportProgress &report = flight->report;
    if (report.finished || report.cancelled)
        return;
    if (event.kind == OperatorProgress::Kind::Frames) {
        if (report.frames == 0) {
            report.frame_first = event.done;
        } else {
            if (event.done < report.frame_last)
                report.monotone = false;
            if (event.done != report.frame_last + 1)
                report.per_frame = false;
        }
        ++report.frames;
        report.frame_last = event.done;
        report.frame_total = event.total;
    } else {
        ++report.stages;
        report.stage = event.stage;
        report.stage_step = event.step;
        report.stage_steps = event.steps;
    }
    if (!flight->cancel.load())
        return;
    report.cancelled = true;
    report.cancel_frame = report.frame_last;
    report.problem = the_cancelled_verdict(*flight, report);
}

void mark_the_cancel(const std::shared_ptr<ExportFlight> &flight) {
    std::lock_guard<std::mutex> lock(flight->mutex);
    ExportProgress &report = flight->report;
    if (report.finished)
        return;
    report.cancelled = true;
    report.finished = true;
    report.cancel_frame = report.frame_last;
    report.problem = the_cancelled_verdict(*flight, report);
}

void note_the_flight_failed(const std::shared_ptr<ExportFlight> &flight, const std::filesystem::path &scratch,
                            const std::string &why) {
    {
        std::lock_guard<std::mutex> lock(flight->mutex);
        if (flight->report.finished)
            return;
        flight->report.finished = true;
        flight->report.problem = why;
    }
    std::error_code error;
    std::filesystem::remove_all(scratch, error);
}

//   The product the bake wrote takes the target's name in one rename: it is read back here, because what lands is
//   those bytes and not the bake's word for them.
std::string install_the_baked_product(const BakedProduct &product, const std::filesystem::path &target,
                                      long long events, long long *bytes_out, std::string *sha_out) {
    if (!product.ok) {
        return std::string("the bake did not run to a product (the verdict of the library call is negative: ") +
               (product.problem.empty() ? std::string("it named no reason") : product.problem) +
               "); NOT ONE BYTE WAS WRITTEN OUT";
    }
    if (product.vmd_path.empty()) {
        return "the bake reports success, yet it did NOT NAME which product it wrote - without that name there is"
               " nothing to install, and success is not reported; NOT ONE BYTE WAS WRITTEN OUT";
    }
    std::vector<std::uint8_t> bytes;
    std::string read_error;
    if (!nanoem_support::read_binary_file(product.vmd_path, bytes, read_error)) {
        return "the bake reports success, yet its product " + io::quote(product.vmd_path) +
               " cannot be read back:" + read_error + "; NOT ONE BYTE WAS WRITTEN OUT";
    }
    if (bytes.empty())
        return "the product the bake wrote is an EMPTY file (0 bytes) - an empty product is not a product; NOT ONE"
               " BYTE WAS WRITTEN OUT";
    std::string problem;
    if (!install_the_bytes(to_utf8(target), bytes, &problem))
        return "the product could not take the target's name:" + problem;
    const std::string sha = sha256_of_bytes(bytes);
    report_export_commit(to_utf8(target), static_cast<long long>(bytes.size()), sha, events);
    *bytes_out = static_cast<long long>(bytes.size());
    *sha_out = sha;
    return {};
}

//   The worker's wrap-up: one verdict into the record, the temporary directory gone, none of the three values touched.
void wrap_the_export_up(const std::shared_ptr<ExportFlight> &flight, const BakedProduct &product,
                        const std::filesystem::path &scratch, const std::filesystem::path &target) {
    std::error_code cleanup_error;
    if (flight->cancel.load()) {
        mark_the_cancel(flight);
        std::filesystem::remove_all(scratch, cleanup_error);
        return;
    }
    std::string problem;
    long long bytes = 0;
    std::string sha;
    {
        std::lock_guard<std::mutex> lock(flight->mutex);
        if (flight->report.finished)
            return;
        problem =
            install_the_baked_product(product, target, flight->report.frames + flight->report.stages, &bytes, &sha);
    }
    if (problem.empty()) {
        std::lock_guard<std::mutex> lock(flight->mutex);
        flight->report.product_bytes = bytes;
        flight->report.product_sha256 = sha;
        flight->report.ok = true;
        flight->report.finished = true;
        std::filesystem::remove_all(scratch, cleanup_error);
        return;
    }
    {
        std::lock_guard<std::mutex> lock(flight->mutex);
        flight->report.problem = problem;
        flight->report.finished = true;
    }
    std::filesystem::remove_all(scratch, cleanup_error);
}

void run_the_export(const std::shared_ptr<ExportFlight> &flight, const BakeRequest &request,
                    const std::filesystem::path &scratch, const std::filesystem::path &target) {
    set_operator_progress_sink([flight](const OperatorProgress &event) { fold_the_export_event(flight, event); });
    BakedProduct product;
    try {
        product = bake_the_model(request);
    } catch (const std::exception &error) {
        product.ok = false;
        product.problem = std::string("an exception was thrown INSIDE THE WORKER THREAD:") + error.what();
    } catch (...) {
        product.ok = false;
        product.problem = "an exception was thrown INSIDE THE WORKER THREAD: (not a std::exception)";
    }
    clear_operator_progress_sink();
    wrap_the_export_up(flight, product, scratch, target);
}

//   The bake's arguments, one per cell: the motion this call materialised, the range the timeline ends at, and the
//   profile the document's own cell names. A document with the physics cell off bakes the plain FK motion whatever
//   profile it names.
BakeRequest the_bake_request(const EditData &edit, const std::string &model_source, const std::string &motion_path,
                             const std::string &scratch) {
    BakeRequest request;
    request.model = model_source;
    request.motion = motion_path;
    request.output_dir = scratch;
    request.start = std::to_string(static_cast<int>(edit.start_frame()));
    request.end = std::to_string(static_cast<int>(the_timeline_end(edit)));
    const ProjectSessionOptions &options = edit.project().session();
    if (!options.physics) {
        request.physics = Switch::Off;
        return request;
    }
    const PhysicsProfile &profile = the_resolved_profile(edit);
    request.physics = Switch::On;
    request.profile = profile.is_named_file() ? profile.source_path : options.profile;
    std::string digest_error;
    request.profile_sha256 = profile_source_sha256(profile, &digest_error);
    const Vec3 &gravity = edit.project().gravity();
    request.gravity = io::number_text(gravity.x) + "," + io::number_text(gravity.y) + "," + io::number_text(gravity.z);
    request.substeps = std::to_string(options.substeps);
    return request;
}

Answer export_progress(const Params &, const EditData &, const session::View &, const session::EditStack &,
                       State &state) {
    Answer answer;
    answer.reading.shape = AnswerShape::ExportProgress;
    const ExportProgress report = the_last_report(state.exports);
    answer.reading.text = the_export_progress_text(report);
    if (!report.started) {
        answer.refuse("export_progress: refusing: no export has been started in this run, so there is no progress of"
                      " one to read; nothing was read and nothing was written");
        return answer;
    }
    answer.log.assign(1, log_line(LogLevel::Ok, "export_progress: " + the_export_progress_line(report) +
                                                    "; this is a reading: not one accounting line was written"));
    return answer;
}

Answer cancel_export(const Params &, const EditData &, const session::View &, const session::EditStack &,
                     State &state) {
    Answer answer;
    answer.reading.shape = AnswerShape::ExportProgress;
    const bool asked = ask_the_flights_to_stop(state.exports);
    const ExportProgress report = the_last_report(state.exports);
    answer.reading.text = the_export_progress_text(report);
    if (!asked) {
        answer.refuse("cancel export: refusing: the export is not under way in this run (no bake is running), so there"
                      " is nothing to cancel; nothing was done");
        return answer;
    }
    answer.log.assign(
        1, log_line(LogLevel::Ok,
                    "cancel export: the flight that is running was asked to stop - the worker notices it at the next"
                    " frame boundary, installs nothing (the file that was already there keeps its bytes), deletes its"
                    " temporary directory as it winds down, and the reading export_progress says where the cancel"
                    " landed; this run stays busy until that bake reaches its own end. " +
                        the_export_progress_line(report)));
    return answer;
}

Answer export_baked_vmd(const Params &params, const EditData &edit, const session::View &view,
                        const session::EditStack &, State &state) {
    Answer answer;
    answer.reading.shape = AnswerShape::ExportProgress;
    ExportTable &table = state.exports;
    const ExportProgress carried = the_last_report(table);
    answer.reading.text = the_export_progress_text(carried);
    if (the_one_in_flight(table) != nullptr) {
        answer.refuse("export baked VMD: an export is ALREADY RUNNING (the previous one has not finished) - only one"
                      " at a time, two bakes would land in the same temporary directory and trample the first"
                      " product. Read export_progress for where it stands (" +
                      the_export_progress_line(carried) +
                      "), or ask cancel_export to stop it, and come back once it has finished.");
        return answer;
    }
    if (edit.models() == 0) {
        answer.refuse("export baked VMD: this scene holds no model - what is baked is the motion of ONE model, named"
                      " by the identity the readings report, so with no model there is nothing to collapse into pure"
                      " FK. Import a .pmx first, or open a project that carries one.");
        return answer;
    }
    std::size_t model = 0;
    std::string refusal;
    if (!the_model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model,
                                &refusal)) {
        answer.refuse("export baked VMD: refusing: " + refusal + "; nothing was written");
        return answer;
    }
    const std::string resolved = param_text(params, "path");
    if (resolved.empty()) {
        answer.refuse("export baked VMD: refusing: this call names no path, and the product is written to a file -"
                      " name one (nothing was written)");
        return answer;
    }
    const ModelValue *held = edit.model_at(model);
    if (held == nullptr) {
        answer.refuse("export baked VMD: refusing: no model of this scene carries position " + std::to_string(model) +
                      "; nothing was written");
        return answer;
    }
    if (held->motion().empty() && held->record().motion_source().empty()) {
        answer.refuse("export baked VMD: refusing: model " + std::to_string(model) +
                      " carries no motion yet - what is baked is that model's OWN motion, and with no motion there is"
                      " nothing to collapse into pure FK. Open a .vmd on it first, or open a project whose file"
                      " carries that model's keys; nothing was written");
        return answer;
    }
    const std::filesystem::path target = from_utf8(resolved);
    std::error_code error;
    const std::filesystem::path parent = target.parent_path();
    if (!parent.empty() && !std::filesystem::is_directory(parent, error)) {
        answer.refuse("export baked VMD " + io::quote(resolved) +
                      ": the DIRECTORY to write into does not exist:" + io::quote(parent.string()) +
                      " - create the directory first, then export; this layer does NOT create the directory for you,"
                      " and leaves NO half product behind.");
        return answer;
    }
    if (std::filesystem::is_directory(target, error)) {
        answer.refuse("export baked VMD " + io::quote(resolved) +
                      ": the target is already a DIRECTORY, so nothing can be written into it - the product path"
                      " must point at a file (this layer does not guess which one you meant).");
        return answer;
    }
    std::error_code probe_error;
    const bool target_existed = std::filesystem::is_regular_file(target, probe_error);
    const std::string model_source = held->record().source_path();
    if (model_source.empty()) {
        answer.refuse("export baked VMD " + io::quote(resolved) + ": model " + std::to_string(model) +
                      " records no source file on disk, so the bones and shapes of that model cannot be read to bake"
                      " them; nothing was written out.");
        return answer;
    }
    bind_the_assets(edit);
    const ModelAsset *asset = the_asset_of(edit, model);
    if (asset == nullptr) {
        answer.refuse("export baked VMD: refusing: the source file model " + std::to_string(model) +
                      " records cannot be read as a model (" + io::quote(model_source) + "); nothing was written out.");
        return answer;
    }
    const MotionReproduction motion =
        reproduce_motion(held->motion(), asset->name, std::vector<CameraKeyframe>(), std::vector<std::uint8_t>());
    if (!motion.ok) {
        answer.refuse("export baked VMD: encoding the motion of " + the_model_cell(edit, asset, model) +
                      " into VMD failed:" + motion.error +
                      " (the only encoder is reproduce_motion) - not one byte"
                      " was written out.");
        return answer;
    }
    const std::filesystem::path temp_root = std::filesystem::temp_directory_path(error);
    if (error) {
        answer.refuse("export baked VMD: cannot get the system temporary directory (" + system_error_text(error) +
                      ") - the bake needs an output directory and without it there is nothing to run (not one byte"
                      " was written out).");
        return answer;
    }
    std::error_code absolute_error;
    const std::filesystem::path absolute_target = std::filesystem::absolute(target, absolute_error);
    const std::string scratch_key = to_utf8(absolute_error ? target : absolute_target);
    const std::filesystem::path scratch =
        temp_root / ("mmdm-export-baked-vmd-" + sha256_of_text(scratch_key).substr(0, 16) + "-" + unique_suffix("run"));
    std::filesystem::remove_all(scratch, error);
    std::filesystem::create_directories(scratch, error);
    if (error) {
        answer.refuse("export baked VMD: cannot create the temporary directory " + io::quote(scratch.string()) + ":" +
                      system_error_text(error) + " (not one byte was written out)");
        return answer;
    }
    const std::filesystem::path model_motion = scratch / "model-motion.vmd";
    std::string write_error;
    if (!write_the_bytes(to_utf8(model_motion), motion.bytes, &write_error)) {
        std::filesystem::remove_all(scratch, error);
        answer.refuse("export baked VMD: cannot write the temporary motion file " + io::quote(model_motion.string()) +
                      ":" + write_error + " (the temporary directory has been deleted; not one byte was written out)");
        return answer;
    }
    const BakeRequest request = the_bake_request(edit, model_source, model_motion.string(), scratch.string());
    const std::shared_ptr<ExportFlight> flight = std::make_shared<ExportFlight>();
    flight->target_existed = target_existed;
    {
        std::lock_guard<std::mutex> lock(flight->mutex);
        ExportProgress &report = flight->report;
        report.started = true;
        report.frame_total =
            static_cast<long long>(the_timeline_end(edit)) - static_cast<long long>(edit.start_frame()) + 1;
        report.product_path = resolved;
        report.scratch = scratch.string();
    }
    try {
        flight->worker = std::thread([flight, request, scratch, target]() {
            try {
                run_the_export(flight, request, scratch, target);
            } catch (const std::exception &caught) {
                note_the_flight_failed(
                    flight, scratch, std::string("an exception was thrown INSIDE THE WORKER THREAD:") + caught.what());
            } catch (...) {
                note_the_flight_failed(flight, scratch,
                                       "an exception was thrown INSIDE THE WORKER THREAD: (not a std::exception)");
            }
            flight->done.store(true);
        });
    } catch (const std::exception &thread_error) {
        std::filesystem::remove_all(scratch, error);
        answer.refuse("export baked VMD " + io::quote(resolved) +
                      ": cannot start the WORKER THREAD:" + thread_error.what() +
                      " (the bake did not run - not one byte was written out by this run; the"
                      " temporary directory has been deleted)");
        return answer;
    }
    {
        std::lock_guard<std::mutex> lock(table.mutex);
        reap_the_finished_flights(table);
        table.flying.push_back(flight);
        table.last = flight;
    }
    const ExportProgress started = the_last_report(table);
    answer.reading.text = the_export_progress_text(started);
    answer.log.assign(
        1,
        log_line(LogLevel::Ok,
                 "export baked VMD " + io::quote(resolved) + ": STARTED on a worker thread for " +
                     the_model_cell(edit, asset, model) +
                     " - this call answered as soon as the bake began and does NOT wait for it: the flight covers " +
                     std::to_string(started.frame_total) + " frame(s) and the product " + io::quote(resolved) +
                     " is not there yet; the motion handed to the bake is THAT MODEL'S OWN MOTION (materialised " +
                     std::to_string(motion.bytes.size()) + " bytes sha256=" + sha256_of_bytes(motion.bytes) +
                     ", the single encoder reproduce_motion) - its bone and morph keys and no camera key at all,"
                     " because the scene's camera track is the scene's and has its own door (export_camera); the"
                     " product is installed by ONE rename when the bake finishes, and until then the file that is"
                     " already there keeps its bytes; * this export CAN BE CANCELLED: a cancel is noticed at the next"
                     " frame boundary, nothing half-written is left on disk, and the file that was already there is"
                     " untouched byte for byte *; the reading export_progress answers the frames, the stage, whether"
                     " it is finished, the product path and any problem, and a second export while this one runs is"
                     " refused by name"));
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_the_implementation<decltype(&export_progress)>.empty());
static_assert(writes_of_the_implementation<decltype(&cancel_export)>.empty());
static_assert(writes_of_the_implementation<decltype(&export_baked_vmd)>.empty());
//   All three reach the export table this layer holds, so all three carry the state and none of them is pure.
static_assert(touches_the_state_of_the_implementation<decltype(&export_progress)>);
static_assert(touches_the_state_of_the_implementation<decltype(&cancel_export)>);
static_assert(touches_the_state_of_the_implementation<decltype(&export_baked_vmd)>);

template <class Implementation>
Operator an_export_operator(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_the_implementation(run);
    return op;
}

}

void register_the_export_family() {
    Operator progress = an_export_operator("export_progress", OperatorVisibility::Internal, export_progress);
    progress.summary = "where the export this run is running (or the one it ran last) stands, read now: whether one is"
                       " running at all, the frames delivered (+1 per frame, monotonically non-decreasing), the stage"
                       " it is inside, whether it has finished, was cancelled or failed, the product path with its"
                       " byte count and sha256 once one landed, the temporary directory, and the problem when it did"
                       " not. It writes nothing, and the window's progress row is written from this one answer. With"
                       " no export started in this run it is refused by name";
    progress.answer_data = AnswerData{
        "where the export this run is running - or the one it ran last - stands, read now",
        {{"running", DataType::Boolean},      {"started", DataType::Boolean},    {"finished", DataType::Boolean},
         {"ok", DataType::Boolean},           {"cancelled", DataType::Boolean},  {"frames", DataType::Integer},
         {"frame_first", DataType::Integer},  {"frame_last", DataType::Integer}, {"frame_total", DataType::Integer},
         {"per_frame", DataType::Boolean},    {"monotone", DataType::Boolean},   {"stages", DataType::Integer},
         {"stage", DataType::Text},           {"stage_step", DataType::Integer}, {"stage_steps", DataType::Integer},
         {"cancel_frame", DataType::Integer}, {"product", DataType::Text},       {"bytes", DataType::Integer},
         {"sha256", DataType::Text},          {"scratch", DataType::Text},       {"problem", DataType::Text}}};
    add_operator(progress);

    Operator cancel = an_export_operator("cancel_export", OperatorVisibility::Internal, cancel_export);
    cancel.summary = "ask the export that is running to stop: the worker notices at the next frame boundary, installs"
                     " nothing (the file that was already there keeps its bytes) and deletes its temporary directory"
                     " as it winds down, while the reading export_progress names where the cancel landed; this run is"
                     " free for another export right away. With no export running there is nothing to cancel, and the"
                     " call is refused by name";
    cancel.answer_data = AnswerData{
        "where the export this run is running - or the one it ran last - stands, read now",
        {{"running", DataType::Boolean},      {"started", DataType::Boolean},    {"finished", DataType::Boolean},
         {"ok", DataType::Boolean},           {"cancelled", DataType::Boolean},  {"frames", DataType::Integer},
         {"frame_first", DataType::Integer},  {"frame_last", DataType::Integer}, {"frame_total", DataType::Integer},
         {"per_frame", DataType::Boolean},    {"monotone", DataType::Boolean},   {"stages", DataType::Integer},
         {"stage", DataType::Text},           {"stage_step", DataType::Integer}, {"stage_steps", DataType::Integer},
         {"cancel_frame", DataType::Integer}, {"product", DataType::Text},       {"bytes", DataType::Integer},
         {"sha256", DataType::Text},          {"scratch", DataType::Text},       {"problem", DataType::Text}}};
    add_operator(cancel);

    Operator export_now = an_export_operator("export_baked_vmd", OperatorVisibility::Visible, export_baked_vmd);
    export_now.summary =
        "bake the motion of the model this call names and write it as a VMD: the product carries that model's bones"
        " and shapes and no camera key at all (the scene's camera track has its own door, export_camera). Left out"
        " (or None) means the current model: export_baked_vmd(model, path)";
    export_now.params = {OperatorParam{"model", false,
                                       "which model this call is about, by the identity the readings report (#3);"
                                       " left out means the model the selection stands on",
                                       "", ParamType::Text, false},
                         OperatorParam{"path", true, "where to write the baked VMD", "", ParamType::Text, false}};
    export_now.answer_data = AnswerData{
        "where the export this run is running - or the one it ran last - stands, read now",
        {{"running", DataType::Boolean},      {"started", DataType::Boolean},    {"finished", DataType::Boolean},
         {"ok", DataType::Boolean},           {"cancelled", DataType::Boolean},  {"frames", DataType::Integer},
         {"frame_first", DataType::Integer},  {"frame_last", DataType::Integer}, {"frame_total", DataType::Integer},
         {"per_frame", DataType::Boolean},    {"monotone", DataType::Boolean},   {"stages", DataType::Integer},
         {"stage", DataType::Text},           {"stage_step", DataType::Integer}, {"stage_steps", DataType::Integer},
         {"cancel_frame", DataType::Integer}, {"product", DataType::Text},       {"bytes", DataType::Integer},
         {"sha256", DataType::Text},          {"scratch", DataType::Text},       {"problem", DataType::Text}}};
    add_operator(export_now);
}

}
}
