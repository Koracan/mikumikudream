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

#include <algorithm>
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

//   One product this call writes: where it lands, the manifest that travels beside it, the model it carries (by the
//   identity the readings write down and by its own name), and whether a file was already at that target, which the
//   cancel verdict counts and nothing else reads.
struct ExportTarget {
    std::filesystem::path path;
    std::filesystem::path manifest;
    std::string identity;
    std::string name;
    bool existed = false;
};

//   The table's own bookkeeping, in one place: every reader takes the table's mutex, and the threads are joined there
//   too.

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
    for (const std::shared_ptr<ExportFlight> &flight : table.flying) {
        std::lock_guard<std::mutex> flight_lock(flight->mutex);
        if (!flight->report.finished)
            return flight;
    }
    return nullptr;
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
    TextBuilder targets;
    for (std::size_t at = 0; at < flight.targets.size(); at++) {
        if (at != 0)
            targets.literal(", ");
        targets.literal(io::quote(flight.targets[at]));
    }
    const long long wanted = static_cast<long long>(flight.targets.size());
    const long long existed = std::min(flight.targets_existed, wanted);
    TextBuilder why;
    why.literal("export baked VMD: CANCELLED ")
        .literal(cancel_landing(report))
        .literal(" (a cancel was asked for while the bake was running) - NOTHING WAS INSTALLED: none of the ")
        .integer(wanted)
        .literal(" target(s) (")
        .literal(flight.targets.empty() ? std::string("(none)") : targets.take())
        .literal(") was written by a single byte - the ")
        .integer(existed)
        .literal(" that were already there still hold their own bytes, and the ")
        .integer(wanted - existed)
        .literal(" that were not were never created -, no part file was left behind, and the temporary directory ")
        .literal(io::quote(report.scratch))
        .literal(" and the motions it held are deleted as the bake winds down; an export is not an undoable action, so"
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

std::string read_a_product_file(const std::string &path, const char *what, std::vector<std::uint8_t> *bytes) {
    std::string read_error;
    if (!nanoem_support::read_binary_file(path, *bytes, read_error)) {
        return TextBuilder()
            .literal(what)
            .literal(" ")
            .literal(io::quote(path))
            .literal(" cannot be read back:")
            .literal(read_error)
            .take();
    }
    if (bytes->empty()) {
        return TextBuilder()
            .literal(what)
            .literal(" ")
            .literal(io::quote(path))
            .literal(" is an EMPTY file (0 bytes)")
            .take();
    }
    return {};
}

//   One file this call puts in place: where it lands, and - because a batch that cannot finish puts every target back the
//   way it found it - whether the call created it and the bytes that were already there.
struct InstalledFile {
    std::string path;
    bool created = false;
    std::vector<std::uint8_t> previous;
};

//   Undo what a batch has already put in place, newest first: a file this call created is removed, a file that was
//   already there gets its own bytes back. Answers the files that could not be put back, named.
std::string put_installed_files_back(std::vector<InstalledFile> &installed) {
    TextBuilder failed;
    for (auto it = installed.rbegin(); it != installed.rend(); ++it) {
        std::error_code ignored;
        if (it->created) {
            std::filesystem::remove(from_utf8(it->path), ignored);
            continue;
        }
        std::string write_error;
        if (write_bytes(it->path, it->previous, &write_error))
            continue;
        if (!failed.value().empty())
            failed.literal(", ");
        failed.literal(io::quote(it->path));
    }
    return failed.take();
}

//   The products a bake wrote take their targets' names, every manifest first so the last thing that lands is a product
//   itself, and both are read back here, because what lands is those bytes and not the bake's word for them. A batch is
//   all or nothing: an install that fails anywhere puts every file it had already written back the way it found it.
std::string install_baked_products(const BakedBatch &batch, const std::vector<ExportTarget> &targets, long long events,
                                   std::vector<ExportProduct> *landed) {
    const auto nothing_installed = [&targets](const std::string &why) {
        return TextBuilder()
            .literal(why)
            .literal("; NOTHING WAS INSTALLED - 0 of ")
            .integer(static_cast<long long>(targets.size()))
            .literal(" product(s)")
            .take();
    };
    if (!batch.ok) {
        return nothing_installed(
            TextBuilder()
                .literal("the bake did not run to a product for every model this call names (the verdict of the "
                         "library call is negative: ")
                .literal(batch.problem.empty() ? "it named no reason" : batch.problem)
                .literal(")")
                .take());
    }
    if (batch.products.size() != targets.size()) {
        return nothing_installed(TextBuilder()
                                     .literal("the bake reports success with ")
                                     .integer(static_cast<long long>(batch.products.size()))
                                     .literal(" product(s) for the ")
                                     .integer(static_cast<long long>(targets.size()))
                                     .literal(" model(s) this call names")
                                     .take());
    }
    std::vector<std::vector<std::uint8_t>> vmd_bytes(targets.size());
    std::vector<std::vector<std::uint8_t>> manifest_bytes(targets.size());
    for (std::size_t at = 0; at < targets.size(); at++) {
        const BakedProduct &product = batch.products[at];
        if (product.vmd_path.empty()) {
            return nothing_installed(
                TextBuilder()
                    .literal("the bake reports success, yet it did NOT NAME which product it wrote for the model ")
                    .literal(targets[at].identity)
                    .literal(" - without that name there is nothing to install, and success is not reported")
                    .take());
        }
        if (product.manifest_path.empty()) {
            return nothing_installed(
                TextBuilder()
                    .literal("the bake reports success, yet it did NOT NAME the manifest that travels with the "
                             "product of the model ")
                    .literal(targets[at].identity)
                    .literal(" - without it the product does not say what it was baked from, so it is not installed")
                    .take());
        }
        if (const std::string problem = read_a_product_file(product.vmd_path, "the product", &vmd_bytes[at]);
            !problem.empty()) {
            return nothing_installed(problem);
        }
        if (const std::string problem = read_a_product_file(product.manifest_path, "the manifest", &manifest_bytes[at]);
            !problem.empty()) {
            return nothing_installed(problem);
        }
    }
    //   Every file this call puts in place, manifests first and then the products, and what was at each of those names
    //   before the call touched anything: the probe decides what a rollback removes and what it puts back, so it is read
    //   before the first byte lands and never again.
    const std::size_t planned = targets.size() * 2;
    std::vector<const std::vector<std::uint8_t> *> bytes_of;
    std::vector<InstalledFile> prepared;
    bytes_of.reserve(planned);
    prepared.reserve(planned);
    for (std::size_t at = 0; at < targets.size(); at++)
        bytes_of.push_back(&manifest_bytes[at]);
    for (std::size_t at = 0; at < targets.size(); at++)
        bytes_of.push_back(&vmd_bytes[at]);
    for (std::size_t at = 0; at < planned; at++) {
        InstalledFile one;
        one.path = to_utf8(at < targets.size() ? targets[at].manifest : targets[at - targets.size()].path);
        std::error_code probe_error;
        one.created = !std::filesystem::is_regular_file(from_utf8(one.path), probe_error);
        if (!one.created) {
            std::string read_error;
            if (!nanoem_support::read_binary_file(one.path, one.previous, read_error)) {
                return nothing_installed(TextBuilder()
                                             .literal("the file that is already at ")
                                             .literal(io::quote(one.path))
                                             .literal(" cannot be read back (")
                                             .literal(read_error)
                                             .literal("), so a batch that had to put it back could not")
                                             .take());
            }
        }
        prepared.push_back(std::move(one));
    }
    std::vector<InstalledFile> installed;
    for (std::size_t at = 0; at < prepared.size(); at++) {
        std::string problem;
        if (!install_bytes(prepared[at].path, *bytes_of[at], &problem)) {
            const std::size_t product = at % targets.size();
            const bool a_manifest = at < targets.size();
            const std::string not_put_back = put_installed_files_back(installed);
            TextBuilder why;
            why.literal(a_manifest ? "the manifest of the model " : "the product of the model ")
                .literal(targets[product].identity)
                .literal(" could not take its name ")
                .literal(io::quote(prepared[at].path))
                .literal(": ")
                .literal(problem)
                .literal(a_manifest
                             ? " (no product was installed, and every file this call had already put in place was put"
                               " back as it was)"
                             : " (every file this call had already put in place was put back as it was)");
            if (!not_put_back.empty())
                why.literal("; except ").literal(not_put_back).literal(", which could not be put back");
            return nothing_installed(why.take());
        }
        installed.push_back(std::move(prepared[at]));
        if (at < targets.size())
            continue;
        const std::size_t product = at - targets.size();
        ExportProduct one;
        one.path = installed.back().path;
        one.manifest = to_utf8(targets[product].manifest);
        one.bytes = static_cast<long long>(vmd_bytes[product].size());
        one.sha256 = sha256_of_bytes(vmd_bytes[product]);
        one.model_identity = targets[product].identity;
        one.model_name = targets[product].name;
        report_export_commit(one.path, one.bytes, one.sha256, events);
        landed->push_back(one);
    }
    return {};
}

//   The worker's wrap-up: one verdict into the record, the temporary directory gone, none of the three values touched.
void wrap_export_up(const std::shared_ptr<ExportFlight> &flight, const BakedBatch &batch,
                    const std::filesystem::path &scratch, const std::vector<ExportTarget> &targets) {
    std::error_code cleanup_error;
    if (flight->cancel.load()) {
        mark_cancel(flight);
        std::filesystem::remove_all(scratch, cleanup_error);
        return;
    }
    std::string problem;
    std::vector<ExportProduct> landed;
    {
        std::lock_guard<std::mutex> lock(flight->mutex);
        if (flight->report.finished)
            return;
        problem = install_baked_products(batch, targets, flight->report.frames + flight->report.stages, &landed);
    }
    if (problem.empty()) {
        std::lock_guard<std::mutex> lock(flight->mutex);
        flight->report.products = std::move(landed);
        flight->report.products_landed = static_cast<long long>(flight->report.products.size());
        flight->report.world_models = batch.world_models;
        flight->report.world_rigid_bodies = batch.world_rigid_bodies;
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
                const std::filesystem::path &scratch, const std::vector<ExportTarget> &targets) {
    set_operator_progress_sink([flight](const OperatorProgress &event) { fold_export_event(flight, event); });
    BakedBatch batch;
    try {
        batch = bake_models(request);
    } catch (const std::exception &error) {
        batch.ok = false;
        batch.problem = std::string("an exception was thrown INSIDE THE WORKER THREAD:") + error.what();
    } catch (...) {
        batch.ok = false;
        batch.problem = "an exception was thrown INSIDE THE WORKER THREAD: (not a std::exception)";
    }
    clear_operator_progress_sink();
    wrap_export_up(flight, batch, scratch, targets);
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
//   record names), the rows it writes, the seed the world is built at with the one window every product keeps, and the
//   profile the document's own cell names. A document with the physics cell off bakes the plain FK motion whatever
//   profile it names.
BakeRequest bake_request(const EditData &edit, const std::vector<std::size_t> &written, const std::string &scratch,
                         const std::vector<std::string> &product_names, const BakeWindow &window) {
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
    request.written_models = written;
    request.output_dir = scratch;
    request.product_names = product_names;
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
    //   The pre-roll the walk is seeded with: the four cells this value stands on, and the source the manifest records
    //   beside them. A product that did not say which of its two sources they came from could not be told apart from one
    //   baked under the other's numbers.
    request.preroll = resolved_preroll(edit);
    return request;
}

//   One product, as the answer carries it: the file that landed, the manifest beside it, and the model it belongs to.
void write_one_product_data(OperatorData data, const ExportProduct &one) {
    data.begin_object();
    data.key("path").text(one.path);
    data.key("manifest").text(one.manifest);
    data.key("bytes").integer(one.bytes);
    data.key("sha256").text(one.sha256);
    data.key("model_identity").text(one.model_identity);
    data.key("model_name").text(one.model_name);
    data.end_object();
}

//   Where one export stands, as the numbers the window's progress row is written from: whether a bake is running, the
//   frames it delivered, the stage it is inside, whether it finished, was cancelled or failed, the models it was asked
//   for and the products that landed, the temporary directory, and the problem when it did not.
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
    data.key("products_wanted").integer(report.products_wanted);
    data.key("products_landed").integer(report.products_landed);
    data.key("models").begin_array();
    for (const std::string &one : report.models)
        data.text(one);
    data.end_array();
    data.key("products").begin_array();
    for (const ExportProduct &one : report.products)
        write_one_product_data(data, one);
    data.end_array();
    data.key("scratch").text(report.scratch);
    data.key("problem").text(report.problem);
    data.key("world_models").integer(report.world_models);
    data.key("world_rigid_bodies").integer(report.world_rigid_bodies);
}

//   A flight as a declaration carries it: the same cells a real answer writes, with one model and one product so the
//   shape of the two lists is in the declaration too.
ExportProgress a_sample_flight() {
    ExportProgress sample;
    sample.models.push_back(std::string());
    sample.products.push_back(ExportProduct{});
    return sample;
}

void declare_export_progress(io::DataSink &sink) { write_export_progress_data(OperatorData(sink), a_sample_flight()); }

std::string file_name_of(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    return path.substr(slash == std::string::npos ? 0 : slash + 1);
}

std::string name_without_extension(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    const std::size_t dot = path.find_last_of('.');
    return dot != std::string::npos && (slash == std::string::npos || dot > slash) ? path.substr(0, dot) : path;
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
            TextBuilder().literal("export baked VMD: this scene holds no model - what is baked is the motion of the"
                                  " models this call names, collapsed into pure FK, so with no model there is nothing"
                                  " to bake. Import a .pmx first, or open a project that carries one."));
        return answer;
    }
    const TextsView named_models = param_texts(params, "models");
    const TextsView named_paths = param_texts(params, "paths");
    std::vector<std::size_t> models;
    std::string refusal;
    if (named_models.empty()) {
        std::size_t model = 0;
        if (!model_a_call_names(edit, view, false, std::string_view(), &model, &refusal)) {
            answer.refuse(TextBuilder()
                              .literal("export baked VMD: refusing: ")
                              .literal(refusal)
                              .literal("; nothing was written"));
            return answer;
        }
        models.push_back(model);
    } else {
        for (std::size_t at = 0; at < named_models.size(); at++) {
            std::size_t model = 0;
            if (!model_a_call_names(edit, view, true, named_models[at], &model, &refusal)) {
                answer.refuse(TextBuilder()
                                  .literal("export baked VMD: refusing: models entry ")
                                  .integer(static_cast<long long>(at) + 1)
                                  .literal(": ")
                                  .literal(refusal)
                                  .literal("; nothing was written"));
                return answer;
            }
            for (std::size_t other : models) {
                if (other != model)
                    continue;
                answer.refuse(TextBuilder()
                                  .literal("export baked VMD: refusing: the model '")
                                  .literal(named_models[at])
                                  .literal("' is named twice in models, and one bake writes one product per model it"
                                           " names; nothing was written"));
                return answer;
            }
            models.push_back(model);
        }
    }
    const std::size_t wanted_products = models.size();
    if (named_paths.empty()) {
        answer.refuse(
            TextBuilder().literal("export baked VMD: refusing: this call names no path, and every product is written"
                                  " to a file - name one path per model (nothing was written)"));
        return answer;
    }
    if (named_paths.size() != wanted_products) {
        answer.refuse(TextBuilder()
                          .literal("export baked VMD: refusing: this call resolves ")
                          .integer(static_cast<long long>(wanted_products))
                          .literal(" model(s) and names ")
                          .integer(static_cast<long long>(named_paths.size()))
                          .literal(" target path(s); one path per model, in the same order, is what a batch writes"
                                   " (nothing was written)"));
        return answer;
    }
    std::vector<std::string> resolved;
    std::vector<std::string> keys;
    std::error_code error;
    for (std::size_t at = 0; at < named_paths.size(); at++) {
        if (named_paths[at].empty()) {
            answer.refuse(TextBuilder()
                              .literal("export baked VMD: refusing: paths entry ")
                              .integer(static_cast<long long>(at) + 1)
                              .literal(" is empty, and every product needs a file to be written to; nothing was"
                                       " written"));
            return answer;
        }
        std::error_code absolute_error;
        const std::filesystem::path target = from_utf8(named_paths[at]);
        const std::filesystem::path absolute = std::filesystem::absolute(target, absolute_error);
        const std::string key = to_utf8(absolute_error ? target : absolute.lexically_normal());
        for (std::size_t other = 0; other < keys.size(); other++) {
            if (keys[other] != key)
                continue;
            answer.refuse(TextBuilder()
                              .literal("export baked VMD: refusing: paths entries ")
                              .integer(static_cast<long long>(other) + 1)
                              .literal(" and ")
                              .integer(static_cast<long long>(at) + 1)
                              .literal(" point at the same file (")
                              .literal(io::quote(key))
                              .literal("), so one product would trample the other; nothing was written"));
            return answer;
        }
        keys.push_back(key);
        resolved.push_back(std::string(named_paths[at]));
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
    bind_assets(edit);
    std::vector<ExportTarget> targets;
    std::vector<std::string> product_names;
    for (std::size_t at = 0; at < wanted_products; at++) {
        const ModelValue *held = edit.model_at(models[at]);
        if (held == nullptr) {
            answer.refuse(TextBuilder()
                              .literal("export baked VMD: refusing: no model of this scene carries position ")
                              .integer(static_cast<long long>(models[at]))
                              .literal("; nothing was written"));
            return answer;
        }
        const std::string model_source = held->record().source_path();
        if (model_source.empty()) {
            answer.refuse(TextBuilder()
                              .literal("export baked VMD ")
                              .literal(io::quote(resolved[at]))
                              .literal(": model ")
                              .integer(static_cast<long long>(models[at]))
                              .literal(" records no source file on disk, so the bones and shapes of that model cannot"
                                       " be read to bake them; nothing was written out."));
            return answer;
        }
        const ModelAsset *asset = asset_of(edit, models[at]);
        if (asset == nullptr) {
            answer.refuse(TextBuilder()
                              .literal("export baked VMD: refusing: the source file model ")
                              .integer(static_cast<long long>(models[at]))
                              .literal(" records cannot be read as a model (")
                              .literal(io::quote(model_source))
                              .literal("); nothing was written out."));
            return answer;
        }
        const std::filesystem::path target = from_utf8(resolved[at]);
        const std::filesystem::path parent = target.parent_path();
        if (!parent.empty() && !std::filesystem::is_directory(parent, error)) {
            answer.refuse(TextBuilder()
                              .literal("export baked VMD ")
                              .literal(io::quote(resolved[at]))
                              .literal(": the DIRECTORY to write into does not exist:")
                              .literal(io::quote(parent.string()))
                              .literal(" - create the directory first, then export; this layer does NOT create the"
                                       " directory for you, and leaves NO half product behind."));
            return answer;
        }
        if (std::filesystem::is_directory(target, error)) {
            answer.refuse(TextBuilder()
                              .literal("export baked VMD ")
                              .literal(io::quote(resolved[at]))
                              .literal(": the target is already a DIRECTORY, so nothing can be written into it - the"
                                       " product path must point at a file (this layer does not guess which one you"
                                       " meant)."));
            return answer;
        }
        ExportTarget one;
        one.path = target;
        std::error_code probe_error;
        one.existed = std::filesystem::is_regular_file(target, probe_error);
        one.manifest =
            from_utf8(TextBuilder().literal(name_without_extension(resolved[at])).literal(".manifest.json").take());
        one.identity = model_identity_cell(edit, models[at]);
        one.name = asset->name.empty() ? to_utf8(from_utf8(model_source).stem()) : asset->name;
        if (one.name.empty())
            one.name = one.identity;
        targets.push_back(std::move(one));
        product_names.push_back(file_name_of(resolved[at]));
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
    TextBuilder scratch_key;
    for (std::size_t at = 0; at < keys.size(); at++) {
        if (at != 0)
            scratch_key.literal("\n");
        scratch_key.literal(keys[at]);
    }
    const std::filesystem::path scratch = temp_root / TextBuilder()
                                                          .literal("mmdm-export-baked-vmd-")
                                                          .literal(sha256_of_text(scratch_key.take()).substr(0, 16))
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
    const BakeRequest request = bake_request(edit, models, scratch.string(), product_names, window);
    const std::shared_ptr<ExportFlight> flight = std::make_shared<ExportFlight>();
    {
        std::lock_guard<std::mutex> lock(flight->mutex);
        ExportProgress &report = flight->report;
        report.started = true;
        report.frame_total = static_cast<long long>(window.last) - static_cast<long long>(edit.start_frame()) + 1;
        report.scratch = scratch.string();
        report.products_wanted = static_cast<long long>(targets.size());
        for (const ExportTarget &one : targets)
            report.models.push_back(one.identity);
    }
    for (const ExportTarget &one : targets) {
        flight->targets.push_back(to_utf8(one.path));
        if (one.existed)
            ++flight->targets_existed;
    }
    try {
        flight->worker = std::thread([flight, request, scratch, targets]() {
            try {
                run_export(flight, request, scratch, targets);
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
                          .literal("export baked VMD: cannot start the WORKER THREAD:")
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
    write_export_progress_data(data, last_report(table));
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
                       " it is inside, whether it has finished, was cancelled or failed, the models it was asked for,"
                       " the products that landed (each with its path, its manifest, its bytes, its sha256 and the"
                       " model it carries), the temporary directory, and the problem when it did not. It writes"
                       " nothing, and the window's export popup is written from this one answer. With no export"
                       " started in this run it is refused by name";
    progress.declares_data = declare_export_progress;
    add_operator(progress);

    Operator cancel = an_export_operator("cancel_export", OperatorVisibility::Visible, cancel_export);
    cancel.summary = "ask the export that is running to stop: the worker notices at the next frame boundary, installs"
                     " nothing (the files that were already there keep their bytes) and deletes its temporary directory"
                     " as it winds down, while the reading export_progress names where the cancel landed; this run is"
                     " free for another export right away. With no export running there is nothing to cancel, and the"
                     " call is refused by name";
    cancel.declares_data = declare_export_progress;
    add_operator(cancel);

    Operator export_now = an_export_operator("export_baked_vmd", OperatorVisibility::Visible, export_baked_vmd);
    export_now.summary =
        "bake the models this call names, each with the motion it has in this scene, and write one VMD per model with"
        " the manifest that says what it was baked from beside it: the"
        " world the bake walks is the whole scene's and it is walked ONCE, so the other models' rigid bodies collide"
        " with every written one, and each product carries its own model's bones and shapes and no camera key at"
        " all (the scene's camera track has its own door, export_camera). A manifest lands beside its product under"
        " that product's own name with .manifest.json. A model with no motion of its own still"
        " bakes: the world can move it. The products carry the frames first_frame..last_frame, which default to this"
        " session's start frame and the largest frame any key reaches; the world is always seeded at the start frame"
        " and walked to last_frame, so cutting a product short changes which frames are written, never where their"
        " values come from. Left out (or None) means the current model and one path";
    export_now.params = {
        OperatorParam{"models", false,
                      "the models this call bakes, each by the identity the readings report (#3); left out means the"
                      " model the selection stands on, so one path is then the only length that fits",
                      "", ParamType::Texts, false},
        OperatorParam{"paths", true, "where to write each baked VMD, one per model in the same order", "",
                      ParamType::Texts, false},
        OperatorParam{"first_frame", false,
                      "the first frame every product carries, as a whole number no earlier than this session's start"
                      " frame; left out means the start frame itself. A frame before the start frame is refused by"
                      " name, because the world is seeded there and walked forward",
                      "", ParamType::Integer, false},
        OperatorParam{"last_frame", false,
                      "the last frame every product carries, as a whole number no earlier than first_frame; left out"
                      " means the largest frame any key reaches. A frame past that one is a normal frame with no key,"
                      " and a frame before first_frame is refused by name",
                      "", ParamType::Integer, false}};
    export_now.declares_data = declare_export_progress;
    add_operator(export_now);
}

}
}
