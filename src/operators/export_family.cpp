#include "operators/export_family.h"

#include "bake/engine.h"
#include "session/edit_data.h"
#include "core/export_report.h"
#include "core/file_ops.h"
#include "core/path_text.h"
#include "core/physics_profile.h"
#include "core/progress.h"
#include "core/switch.h"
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
#include "core/text_builder.h"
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
void reap_finished_flights(ExportTable &table) {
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

std::shared_ptr<ExportFlight> one_in_flight(ExportTable &table) {
    std::lock_guard<std::mutex> lock(table.mutex);
    reap_finished_flights(table);
    return table.flying.empty() ? nullptr : table.flying.back();
}

ExportProgress last_report(ExportTable &table) {
    std::lock_guard<std::mutex> lock(table.mutex);
    reap_finished_flights(table);
    if (!table.last)
        return ExportProgress{};
    std::lock_guard<std::mutex> flight_lock(table.last->mutex);
    return table.last->report;
}

bool ask_flights_to_stop(ExportTable &table) {
    std::lock_guard<std::mutex> lock(table.mutex);
    reap_finished_flights(table);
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

std::string cancel_landing(const ExportProgress &report) {
    if (report.frame_last <= 0)
        return TextBuilder().literal("before frame 1 of ").integer(report.frame_total).take();
    if (report.stages > 0 && !report.stage.empty() && report.frame_last >= report.frame_total) {
        return TextBuilder()
            .literal("after frame ")
            .integer(report.frame_last)
            .literal(" of ")
            .integer(report.frame_total)
            .literal(" (the frame bake was complete), inside the '")
            .literal(report.stage)
            .literal("' stage at step ")
            .integer(report.stage_step)
            .literal("/")
            .integer(report.stage_steps)
            .take();
    }
    return TextBuilder()
        .literal("at frame ")
        .integer(report.frame_last)
        .literal(" of ")
        .integer(report.frame_total)
        .take();
}

std::string cancelled_verdict(const ExportFlight &flight, const ExportProgress &report) {
    TextBuilder why;
    why.literal("export baked VMD ")
        .literal(io::quote(report.product_path))
        .literal(": CANCELLED ")
        .literal(cancel_landing(report))
        .literal(" (a cancel was asked for while the bake was running) - NOTHING WAS INSTALLED: the target ")
        .literal(io::quote(report.product_path))
        .literal(flight.target_existed
                     ? " was not written by a single byte (the file that was already there still holds the same bytes)"
                     : " was not created at all")
        .literal(", no part file was left behind, and the temporary directory ")
        .literal(io::quote(report.scratch))
        .literal(" and the motion it held are deleted as the bake winds down; an export is not an undoable action, so"
                 " none of the three values was touched");
    return why.take();
}

//   The worker's only entry into the flight: fold one event into the record, and notice a cancel at the next frame
//   boundary - the frames after it are not progress of this flight. The cancel is not the end of the job: the bake
//   still has to reach its own end, and only then does the record say finished.
void fold_export_event(const std::shared_ptr<ExportFlight> &flight, const OperatorProgress &event) {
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
    report.problem = cancelled_verdict(*flight, report);
}

void mark_cancel(const std::shared_ptr<ExportFlight> &flight) {
    std::lock_guard<std::mutex> lock(flight->mutex);
    ExportProgress &report = flight->report;
    if (report.finished)
        return;
    report.cancelled = true;
    report.finished = true;
    report.cancel_frame = report.frame_last;
    report.problem = cancelled_verdict(*flight, report);
}

void note_flight_failed(const std::shared_ptr<ExportFlight> &flight, const std::filesystem::path &scratch,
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

//   The product the bake wrote takes the target's name in one rename, and the manifest that describes it lands beside
//   it under the same name: both are read back here, because what lands is those bytes and not the bake's word for
//   them. The manifest goes first, so the last thing that lands is the product itself; a product whose manifest did
//   not land is not a product, and the manifest this call just wrote is taken back with it.
std::string install_baked_product(const BakedProduct &product, const std::filesystem::path &target,
                                  const std::filesystem::path &manifest_target, long long events, long long *bytes_out,
                                  std::string *sha_out) {
    if (!product.ok) {
        return TextBuilder()
            .literal("the bake did not run to a product (the verdict of the library call is negative: ")
            .literal(product.problem.empty() ? "it named no reason" : product.problem)
            .literal("); NOT ONE BYTE WAS WRITTEN OUT")
            .take();
    }
    if (product.vmd_path.empty()) {
        return TextBuilder()
            .literal("the bake reports success, yet it did NOT NAME which product it wrote - without that name there is"
                     " nothing to install, and success is not reported; NOT ONE BYTE WAS WRITTEN OUT")
            .take();
    }
    if (product.manifest_path.empty()) {
        return TextBuilder()
            .literal("the bake reports success, yet it did NOT NAME the manifest that travels with its product -"
                     " without it the product does not say what it was baked from, so it is not installed; NOT ONE"
                     " BYTE WAS WRITTEN OUT")
            .take();
    }
    std::vector<std::uint8_t> bytes;
    std::string read_error;
    if (!nanoem_support::read_binary_file(product.vmd_path, bytes, read_error)) {
        return TextBuilder()
            .literal("the bake reports success, yet its product ")
            .literal(io::quote(product.vmd_path))
            .literal(" cannot be read back:")
            .literal(read_error)
            .literal("; NOT ONE BYTE WAS WRITTEN OUT")
            .take();
    }
    if (bytes.empty())
        return TextBuilder()
            .literal("the product the bake wrote is an EMPTY file (0 bytes) - an empty product is not a product; NOT"
                     " ONE BYTE WAS WRITTEN OUT")
            .take();
    std::vector<std::uint8_t> manifest_bytes;
    if (!nanoem_support::read_binary_file(product.manifest_path, manifest_bytes, read_error)) {
        return TextBuilder()
            .literal("the bake reports success, yet its manifest ")
            .literal(io::quote(product.manifest_path))
            .literal(" cannot be read back:")
            .literal(read_error)
            .literal("; NOT ONE BYTE WAS WRITTEN OUT")
            .take();
    }
    if (manifest_bytes.empty())
        return TextBuilder()
            .literal("the manifest the bake wrote is an EMPTY file (0 bytes) - a product without its manifest is not"
                     " installed; NOT ONE BYTE WAS WRITTEN OUT")
            .take();
    std::string problem;
    if (!install_bytes(to_utf8(manifest_target), manifest_bytes, &problem))
        return TextBuilder()
            .literal("the manifest could not take its name ")
            .literal(io::quote(to_utf8(manifest_target)))
            .literal(":")
            .literal(problem)
            .literal(" (the product itself was not installed either)")
            .take();
    if (!install_bytes(to_utf8(target), bytes, &problem)) {
        std::error_code cleanup_error;
        std::filesystem::remove(manifest_target, cleanup_error);
        return TextBuilder()
            .literal("the product could not take the target's name:")
            .literal(problem)
            .literal(" (the manifest this call had just written has been removed, so the two never disagree about"
                     " which file the document describes)")
            .take();
    }
    const std::string sha = sha256_of_bytes(bytes);
    report_export_commit(to_utf8(target), static_cast<long long>(bytes.size()), sha, events);
    *bytes_out = static_cast<long long>(bytes.size());
    *sha_out = sha;
    return {};
}

//   The worker's wrap-up: one verdict into the record, the temporary directory gone, none of the three values touched.
void wrap_export_up(const std::shared_ptr<ExportFlight> &flight, const BakedProduct &product,
                    const std::filesystem::path &scratch, const std::filesystem::path &target,
                    const std::filesystem::path &manifest_target) {
    std::error_code cleanup_error;
    if (flight->cancel.load()) {
        mark_cancel(flight);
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
        problem = install_baked_product(product, target, manifest_target, flight->report.frames + flight->report.stages,
                                        &bytes, &sha);
    }
    if (problem.empty()) {
        std::lock_guard<std::mutex> lock(flight->mutex);
        flight->report.product_bytes = bytes;
        flight->report.product_sha256 = sha;
        flight->report.world_models = product.world_models;
        flight->report.world_rigid_bodies = product.world_rigid_bodies;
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

void run_export(const std::shared_ptr<ExportFlight> &flight, const BakeRequest &request,
                const std::filesystem::path &scratch, const std::filesystem::path &target,
                const std::filesystem::path &manifest_target) {
    set_operator_progress_sink([flight](const OperatorProgress &event) { fold_export_event(flight, event); });
    BakedProduct product;
    try {
        product = bake_model(request);
    } catch (const std::exception &error) {
        product.ok = false;
        product.problem = std::string("an exception was thrown INSIDE THE WORKER THREAD:") + error.what();
    } catch (...) {
        product.ok = false;
        product.problem = "an exception was thrown INSIDE THE WORKER THREAD: (not a std::exception)";
    }
    clear_operator_progress_sink();
    wrap_export_up(flight, product, scratch, target, manifest_target);
}

//   The window this call writes, off its two optional cells: the left bound defaults to the session's start frame and
//   the right one to the largest frame any key reaches. The seed is not one of them - the world is always built at the
//   start frame - so a window may cut the product short but never move where its values come from.
struct BakeWindow {
    FrameIndex first = 0;
    FrameIndex last = 0;
};

//   A window a bake may run: inside the frames a frame number can hold, at or after the start frame, and with the end
//   no earlier than the beginning. None of the three is moved into range: a window this layer cannot run is refused by
//   name before anything on disk is touched.
bool bake_window(const Params &params, const EditData &edit, BakeWindow *window, std::string *refusal) {
    constexpr long long kFarthestFrame = 2147483647;
    const long long start = static_cast<long long>(edit.start_frame());
    long long first = start;
    long long last = static_cast<long long>(max_key_frame(edit));
    if (param_named(params, "first_frame"))
        first = param_integer(params, "first_frame");
    if (param_named(params, "last_frame"))
        last = param_integer(params, "last_frame");
    if (first < start) {
        *refusal = TextBuilder()
                       .literal("the write window cannot begin at frame ")
                       .integer(first)
                       .literal(", which is before this session's start frame ")
                       .integer(start)
                       .literal(" (the bake's world is seeded there and walked forward, so no earlier frame has a"
                                " value to write)")
                       .take();
        return false;
    }
    if (first > kFarthestFrame || last < 0 || last > kFarthestFrame) {
        *refusal = TextBuilder()
                       .literal("the write window first_frame..last_frame must be whole numbers in [0, ")
                       .integer(kFarthestFrame)
                       .literal("], got ")
                       .integer(first)
                       .literal("..")
                       .integer(last)
                       .take();
        return false;
    }
    if (last < first) {
        *refusal = TextBuilder()
                       .literal("the write window cannot end at frame ")
                       .integer(last)
                       .literal(", which is before the frame it begins at (")
                       .integer(first)
                       .literal(")")
                       .take();
        return false;
    }
    window->first = static_cast<FrameIndex>(first);
    window->last = static_cast<FrameIndex>(last);
    return true;
}

//   The bake's arguments, one per cell: the slice this session's scene composes (every row's action handed over by
//   copy, so the worker samples memory the session can no longer move under it, and every row's asset by the path its
//   record names), the row of it the product carries, the seed the world is built at with the window its product
//   keeps, and the profile the document's own cell names. A document with the physics cell off bakes the plain FK
//   motion whatever profile it names.
BakeRequest bake_request(const EditData &edit, std::size_t written, const std::string &scratch,
                         const std::string &product_name, const BakeWindow &window) {
    BakeRequest request;
    request.world.reserve(edit.models());
    for (std::size_t position = 0; position < edit.models(); position++) {
        const ModelValue *model = edit.model_at(position);
        BakeWorldRow row;
        row.asset_path = model == nullptr ? std::string() : model->record().source_path();
        row.motion = model == nullptr ? MotionValue() : model->motion();
        row.model_identity = model == nullptr ? 0 : model->model_identity();
        request.world.push_back(std::move(row));
    }
    request.written_model = written;
    request.output_dir = scratch;
    request.product_name = product_name;
    request.seed = static_cast<long long>(edit.start_frame());
    request.from = static_cast<long long>(window.first);
    request.to = static_cast<long long>(window.last);
    const ProjectSessionOptions &options = edit.project().session();
    if (!options.physics) {
        request.physics = Switch::Off;
        return request;
    }
    const PhysicsProfile &profile = resolved_profile(edit);
    request.physics = Switch::On;
    request.profile = profile.is_named_file() ? profile.source_path : options.profile;
    std::string digest_error;
    request.profile_sha256 = profile_source_sha256(profile, &digest_error);
    request.gravity = edit.project().gravity();
    request.substeps = options.substeps;
    return request;
}

//   Where one export stands, as the numbers the window's progress row is written from: whether a bake is running, the
//   frames it delivered, the stage it is inside, whether it finished, was cancelled or failed, the product once one
//   landed, the temporary directory, and the problem when it did not.
void write_export_progress_data(OperatorData data, const ExportProgress &report) {
    data.key("running").truth(report.running());
    data.key("started").truth(report.started);
    data.key("finished").truth(report.finished);
    data.key("ok").truth(report.ok);
    data.key("cancelled").truth(report.cancelled);
    data.key("frames").integer(report.frames);
    data.key("frame_first").integer(report.frame_first);
    data.key("frame_last").integer(report.frame_last);
    data.key("frame_total").integer(report.frame_total);
    data.key("per_frame").truth(report.per_frame);
    data.key("monotone").truth(report.monotone);
    data.key("stages").integer(report.stages);
    data.key("stage").text(report.stage);
    data.key("stage_step").integer(report.stage_step);
    data.key("stage_steps").integer(report.stage_steps);
    data.key("cancel_frame").integer(report.cancel_frame);
    data.key("product").text(report.product_path);
    data.key("bytes").integer(report.product_bytes);
    data.key("sha256").text(report.product_sha256);
    data.key("scratch").text(report.scratch);
    data.key("problem").text(report.problem);
    data.key("world_models").integer(report.world_models);
    data.key("world_rigid_bodies").integer(report.world_rigid_bodies);
}

//   A flight this call has just started: the progress cell as it stands, plus the action that was handed to the bake -
//   that model's own motion, by its content identity and its key count, and no camera key at all.
void write_export_started_data(OperatorData data, const ExportProgress &report, const MotionValue &motion) {
    write_export_progress_data(data, report);
    data.key("motion_identity").text(motion.identity().hex());
    data.key("motion_keys")
        .integer(static_cast<long long>(motion.bone_keyframe_count() + motion.morph_keyframe_count()));
}

Answer export_progress(const Params &, OperatorData data, const EditData &, const session::View &,
                       const session::EditStack &, State &state) {
    Answer answer;
    const ExportProgress report = last_report(state.exports);
    if (!report.started) {
        answer.refuse(
            TextBuilder().literal("export_progress: refusing: no export has been started in this run, so there is no"
                                  " progress of one to read; nothing was read and nothing was written"));
        return answer;
    }
    write_export_progress_data(data, report);
    return answer;
}

Answer cancel_export(const Params &, OperatorData data, const EditData &, const session::View &,
                     const session::EditStack &, State &state) {
    Answer answer;
    const bool asked = ask_flights_to_stop(state.exports);
    if (!asked) {
        answer.refuse(
            TextBuilder().literal("cancel export: refusing: the export is not under way in this run (no bake is"
                                  " running), so there is nothing to cancel; nothing was done"));
        return answer;
    }
    write_export_progress_data(data, last_report(state.exports));
    return answer;
}

Answer export_baked_vmd(const Params &params, OperatorData data, const EditData &edit, const session::View &view,
                        const session::EditStack &, State &state) {
    Answer answer;
    ExportTable &table = state.exports;
    const ExportProgress carried = last_report(table);
    if (one_in_flight(table) != nullptr) {
        answer.refuse(
            TextBuilder().literal("export baked VMD: an export is ALREADY RUNNING (the previous one has not"
                                  " finished) - only one at a time, two bakes would land in the same temporary"
                                  " directory and trample the first product. Read export_progress for where it"
                                  " stands, or ask cancel_export to stop it, and come back once it has finished."));
        return answer;
    }
    if (edit.models() == 0) {
        answer.refuse(
            TextBuilder().literal("export baked VMD: this scene holds no model - what is baked is the motion of ONE"
                                  " model, named by the identity the readings report, so with no model there is"
                                  " nothing to collapse into pure FK. Import a .pmx first, or open a project that"
                                  " carries one."));
        return answer;
    }
    std::size_t model = 0;
    std::string refusal;
    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
        answer.refuse(
            TextBuilder().literal("export baked VMD: refusing: ").literal(refusal).literal("; nothing was written"));
        return answer;
    }
    const std::string resolved{param_text(params, "path")};
    if (resolved.empty()) {
        answer.refuse(
            TextBuilder().literal("export baked VMD: refusing: this call names no path, and the product is written to"
                                  " a file - name one (nothing was written)"));
        return answer;
    }
    const ModelValue *held = edit.model_at(model);
    if (held == nullptr) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD: refusing: no model of this scene carries position ")
                          .integer(static_cast<long long>(model))
                          .literal("; nothing was written"));
        return answer;
    }
    if (held->motion().empty()) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD: refusing: model ")
                          .integer(static_cast<long long>(model))
                          .literal(" carries no motion yet - what is baked is the motion that model has in this"
                                   " scene, and with no motion there is nothing to collapse into pure FK. Open a .vmd"
                                   " on it first, or open a project whose file carries that model's keys; nothing was"
                                   " written"));
        return answer;
    }
    BakeWindow window;
    std::string window_refusal;
    if (!bake_window(params, edit, &window, &window_refusal)) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD: refusing: ")
                          .literal(window_refusal)
                          .literal("; nothing was written and no temporary directory was made"));
        return answer;
    }
    const std::filesystem::path target = from_utf8(resolved);
    //   The manifest that travels with the product: the product's own name in the same directory, so two products in
    //   one directory never share one manifest, and a reader who finds the VMD finds what it was baked from beside it.
    const std::size_t last_slash = resolved.find_last_of("/\\");
    const std::size_t last_dot = resolved.find_last_of('.');
    const std::string product_stem =
        last_dot != std::string::npos && (last_slash == std::string::npos || last_dot > last_slash)
            ? resolved.substr(0, last_dot)
            : resolved;
    const std::filesystem::path manifest_target =
        from_utf8(TextBuilder().literal(product_stem).literal(".manifest.json").take());
    const std::string product_name = resolved.substr(last_slash == std::string::npos ? 0 : last_slash + 1);
    std::error_code error;
    const std::filesystem::path parent = target.parent_path();
    if (!parent.empty() && !std::filesystem::is_directory(parent, error)) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD ")
                          .literal(io::quote(resolved))
                          .literal(": the DIRECTORY to write into does not exist:")
                          .literal(io::quote(parent.string()))
                          .literal(" - create the directory first, then export; this layer does NOT create the"
                                   " directory for you, and leaves NO half product behind."));
        return answer;
    }
    if (std::filesystem::is_directory(target, error)) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD ")
                          .literal(io::quote(resolved))
                          .literal(": the target is already a DIRECTORY, so nothing can be written into it - the"
                                   " product path must point at a file (this layer does not guess which one you"
                                   " meant)."));
        return answer;
    }
    std::error_code probe_error;
    const bool target_existed = std::filesystem::is_regular_file(target, probe_error);
    const std::string model_source = held->record().source_path();
    if (model_source.empty()) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD ")
                          .literal(io::quote(resolved))
                          .literal(": model ")
                          .integer(static_cast<long long>(model))
                          .literal(" records no source file on disk, so the bones and shapes of that model cannot be"
                                   " read to bake them; nothing was written out."));
        return answer;
    }
    bind_assets(edit);
    const ModelAsset *asset = asset_of(edit, model);
    if (asset == nullptr) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD: refusing: the source file model ")
                          .integer(static_cast<long long>(model))
                          .literal(" records cannot be read as a model (")
                          .literal(io::quote(model_source))
                          .literal("); nothing was written out."));
        return answer;
    }
    const std::filesystem::path temp_root = std::filesystem::temp_directory_path(error);
    if (error) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD: cannot get the system temporary directory (")
                          .literal(system_error_text(error))
                          .literal(") - the bake needs an output directory and without it there is nothing to run"
                                   " (not one byte was written out)."));
        return answer;
    }
    std::error_code absolute_error;
    const std::filesystem::path absolute_target = std::filesystem::absolute(target, absolute_error);
    const std::string scratch_key = to_utf8(absolute_error ? target : absolute_target);
    const std::filesystem::path scratch = temp_root / TextBuilder()
                                                          .literal("mmdm-export-baked-vmd-")
                                                          .literal(sha256_of_text(scratch_key).substr(0, 16))
                                                          .literal("-")
                                                          .literal(unique_suffix("run"))
                                                          .take();
    std::filesystem::remove_all(scratch, error);
    std::filesystem::create_directories(scratch, error);
    if (error) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD: cannot create the temporary directory ")
                          .literal(io::quote(scratch.string()))
                          .literal(":")
                          .literal(system_error_text(error))
                          .literal(" (not one byte was written out)"));
        return answer;
    }
    const BakeRequest request = bake_request(edit, model, scratch.string(), product_name, window);
    const std::shared_ptr<ExportFlight> flight = std::make_shared<ExportFlight>();
    flight->target_existed = target_existed;
    {
        std::lock_guard<std::mutex> lock(flight->mutex);
        ExportProgress &report = flight->report;
        report.started = true;
        report.frame_total = static_cast<long long>(window.last) - static_cast<long long>(edit.start_frame()) + 1;
        report.product_path = resolved;
        report.scratch = scratch.string();
    }
    try {
        flight->worker = std::thread([flight, request, scratch, target, manifest_target]() {
            try {
                run_export(flight, request, scratch, target, manifest_target);
            } catch (const std::exception &caught) {
                note_flight_failed(flight, scratch,
                                   std::string("an exception was thrown INSIDE THE WORKER THREAD:") + caught.what());
            } catch (...) {
                note_flight_failed(flight, scratch,
                                   "an exception was thrown INSIDE THE WORKER THREAD: (not a std::exception)");
            }
            flight->done.store(true);
        });
    } catch (const std::exception &thread_error) {
        std::filesystem::remove_all(scratch, error);
        answer.refuse(TextBuilder()
                          .literal("export baked VMD ")
                          .literal(io::quote(resolved))
                          .literal(": cannot start the WORKER THREAD:")
                          .literal(thread_error.what())
                          .literal(" (the bake did not run - not one byte was written out by this run; the temporary"
                                   " directory has been deleted)"));
        return answer;
    }
    {
        std::lock_guard<std::mutex> lock(table.mutex);
        reap_finished_flights(table);
        table.flying.push_back(flight);
        table.last = flight;
    }
    write_export_started_data(data, last_report(table), held->motion());
    return answer;
}

//   The face and the purity are read off the implementations, never written in a declaration: these lines are what
//   proves it.
static_assert(writes_of_implementation<decltype(&export_progress)>.empty());
static_assert(writes_of_implementation<decltype(&cancel_export)>.empty());
static_assert(writes_of_implementation<decltype(&export_baked_vmd)>.empty());
//   All three reach the export table this layer holds, so all three carry the state and none of them is pure.
static_assert(touches_state_of_implementation<decltype(&export_progress)>);
static_assert(touches_state_of_implementation<decltype(&cancel_export)>);
static_assert(touches_state_of_implementation<decltype(&export_baked_vmd)>);

template <class Implementation>
Operator an_export_operator(const char *name, OperatorVisibility visibility, Implementation run) {
    Operator op{name, visibility};
    op.set_implementation(run);
    return op;
}

}

void register_export_family() {
    Operator progress = an_export_operator("export_progress", OperatorVisibility::Visible, export_progress);
    progress.summary = "where the export this run is running (or the one it ran last) stands, read now: whether one is"
                       " running at all, the frames delivered (+1 per frame, monotonically non-decreasing), the stage"
                       " it is inside, whether it has finished, was cancelled or failed, the product path with its"
                       " byte count and sha256 once one landed, the temporary directory, and the problem when it did"
                       " not. It writes nothing, and the window's export popup is written from this one answer. With"
                       " no export started in this run it is refused by name";
    progress.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_export_progress_data(data, ExportProgress{});
    };
    add_operator(progress);

    Operator cancel = an_export_operator("cancel_export", OperatorVisibility::Visible, cancel_export);
    cancel.summary = "ask the export that is running to stop: the worker notices at the next frame boundary, installs"
                     " nothing (the file that was already there keeps its bytes) and deletes its temporary directory"
                     " as it winds down, while the reading export_progress names where the cancel landed; this run is"
                     " free for another export right away. With no export running there is nothing to cancel, and the"
                     " call is refused by name";
    cancel.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_export_progress_data(data, ExportProgress{});
    };
    add_operator(cancel);

    Operator export_now = an_export_operator("export_baked_vmd", OperatorVisibility::Visible, export_baked_vmd);
    export_now.summary =
        "bake the motion the model this call names has in this scene and write it as a VMD, with the manifest that"
        " says what it was baked from beside it (path's own name with .manifest.json): the world the bake walks is"
        " the whole scene's, so the other models' rigid bodies collide with this one's, and the product carries that"
        " one model's bones and shapes and no camera key at all (the scene's camera track has its own door,"
        " export_camera). The product carries the frames first_frame..last_frame, which default to this session's"
        " start frame and the largest frame any key reaches; the world is always seeded at the start frame and walked"
        " to last_frame, so cutting the product short changes which frames are written, never where their values come"
        " from. Left out (or None) means the current model: export_baked_vmd(model, path, first_frame, last_frame)";
    export_now.params = {OperatorParam{"model", false,
                                       "which model this call is about, by the identity the readings report (#3);"
                                       " left out means the model the selection stands on",
                                       "", ParamType::Text, false},
                         OperatorParam{"path", true, "where to write the baked VMD", "", ParamType::Text, false},
                         OperatorParam{"first_frame", false,
                                       "the first frame the product carries, as a whole number no earlier than this"
                                       " session's start frame; left out means the start frame itself. A frame before"
                                       " the start frame is refused by name, because the world is seeded there and"
                                       " walked forward",
                                       "", ParamType::Integer, false},
                         OperatorParam{"last_frame", false,
                                       "the last frame the product carries, as a whole number no earlier than"
                                       " first_frame; left out means the largest frame any key reaches. A frame past"
                                       " that one is a normal frame with no key, and a frame before first_frame is"
                                       " refused by name",
                                       "", ParamType::Integer, false}};
    export_now.declares_data = [](io::DataSink &sink) {
        OperatorData data(sink);
        write_export_started_data(data, ExportProgress{}, MotionValue{});
    };
    add_operator(export_now);
}

}
}
