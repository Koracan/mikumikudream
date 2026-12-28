module;
#include "operators/bind.inc"

#include "core/export_report.h"
#include "core/file_ops.h"
#include "core/path_text.h"
#include "core/progress.h"
#include "io/nanoem_support.h"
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
#include <cstddef>
#include <string_view>
#include <mutex>
#include <set>

module mmdm.operators;

import mmdm.bake;
import mmdm.data_sink;
import mmdm.digest;
import mmdm.edit;
import mmdm.math;
import mmdm.manifest;
import mmdm.model;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;
import mmdm.physics;
import mmdm.project;

namespace mmdm {
namespace operators {

std::vector<std::string> export_baked_format_choices() { return {"vmd", "alembic"}; }

void ExportProduct::write(OperatorData data) const {
    data.begin_object();
    data.key("path").text(path);
    data.key("manifest").text(manifest);
    data.key("bytes").integer(bytes);
    data.key("sha256").text(sha256);
    data.key("model_identity").text(model_identity);
    data.key("model_name").text(model_name);
    data.end_object();
}

void ExportProgress::write(OperatorData data) const {
    data.key("running").truth(started && !finished);
    data.key("finished").truth(finished);
    data.key("ok").truth(ok);
    data.key("cancelled").truth(cancelled);
    data.key("frame_last").integer(frame_last);
    data.key("frame_total").integer(frame_total);
    data.key("stage").text(stage);
    data.key("stage_step").integer(stage_step);
    data.key("stage_steps").integer(stage_steps);
    data.key("products_wanted").integer(products_wanted);
    data.key("products").begin_array();
    for (const ExportProduct &one : data.each(products))
        one.write(data);
    data.end_array();
    data.key("problem").text(problem);
}

namespace {

void declare_export_progress_data(io::DataSink &sink) { ExportProgress{}.write(OperatorData(sink)); }

TextsView texts_given(const Texts &texts) { return TextsView{texts.value.data(), texts.count}; }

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
    why.literal("export baked motion: CANCELLED ")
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
    report.problem = cancelled_verdict(*flight, report);
}

void mark_cancel(const std::shared_ptr<ExportFlight> &flight) {
    std::lock_guard<std::mutex> lock(flight->mutex);
    ExportProgress &report = flight->report;
    if (report.finished)
        return;
    report.cancelled = true;
    report.finished = true;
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
    struct ReadSidecar {
        std::string name;
        std::string path;
        std::vector<std::uint8_t> bytes;
    };
    std::vector<std::vector<std::uint8_t>> product_bytes(targets.size());
    std::vector<std::vector<std::uint8_t>> manifest_bytes(targets.size());
    std::vector<std::vector<ReadSidecar>> sidecars(targets.size());
    for (std::size_t at = 0; at < targets.size(); at++) {
        const BakedProduct &product = batch.products[at];
        if (product.path.empty()) {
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
                    .literal("the bake reports success, yet it did NOT NAME the manifest that travels with the ")
                    .literal("product of the model ")
                    .literal(targets[at].identity)
                    .literal(" - without it the product does not say what it was baked from, so it is not installed")
                    .take());
        }
        if (const std::string problem = read_a_product_file(product.path, "the product", &product_bytes[at]);
            !problem.empty()) {
            return nothing_installed(problem);
        }
        if (const std::string problem = read_a_product_file(product.manifest_path, "the manifest", &manifest_bytes[at]);
            !problem.empty()) {
            return nothing_installed(problem);
        }
        sidecars[at].reserve(product.sidecars.size());
        for (const BakedSidecar &sidecar : product.sidecars) {
            if (sidecar.name.empty() || sidecar.name == "." || sidecar.name == ".." ||
                sidecar.name.find('/') != std::string::npos || sidecar.name.find('\\') != std::string::npos) {
                return nothing_installed(TextBuilder()
                                             .literal("the bake names the sidecar '")
                                             .literal(sidecar.name)
                                             .literal("' of the model ")
                                             .literal(targets[at].identity)
                                             .literal(", which is not a bare file name beside the product")
                                             .take());
            }
            if (sidecar.path.empty()) {
                return nothing_installed(
                    TextBuilder()
                        .literal("the bake reports success, yet it did NOT NAME where it wrote the sidecar '")
                        .literal(sidecar.name)
                        .literal("' of the model ")
                        .literal(targets[at].identity)
                        .literal(" - without that name there is nothing to install")
                        .take());
            }
            ReadSidecar read;
            read.name = sidecar.name;
            read.path = sidecar.path;
            if (const std::string problem = read_a_product_file(sidecar.path, "the sidecar", &read.bytes);
                !problem.empty()) {
                return nothing_installed(problem);
            }
            sidecars[at].push_back(std::move(read));
        }
    }
    enum class InstallKind { Manifest, Sidecar, Product };
    struct PlannedFile {
        std::string target_path;
        const std::vector<std::uint8_t> *bytes = nullptr;
        InstallKind kind = InstallKind::Product;
        std::size_t product = 0;
        std::string sidecar_name;
    };
    std::vector<PlannedFile> planned;
    planned.reserve(targets.size() * 2);
    for (std::size_t at = 0; at < targets.size(); at++)
        planned.push_back({to_utf8(targets[at].manifest), &manifest_bytes[at], InstallKind::Manifest, at, {}});
    for (std::size_t at = 0; at < targets.size(); at++) {
        for (const ReadSidecar &sidecar : sidecars[at]) {
            const std::filesystem::path sidecar_target = targets[at].path.parent_path() / from_utf8(sidecar.name);
            planned.push_back({to_utf8(sidecar_target), &sidecar.bytes, InstallKind::Sidecar, at, sidecar.name});
        }
    }
    for (std::size_t at = 0; at < targets.size(); at++)
        planned.push_back({to_utf8(targets[at].path), &product_bytes[at], InstallKind::Product, at, {}});
    std::set<std::string> seen_targets;
    for (const PlannedFile &file : planned) {
        const std::filesystem::path path = from_utf8(file.target_path);
        std::error_code absolute_error;
        const std::filesystem::path absolute = std::filesystem::absolute(path, absolute_error);
        std::string key = to_utf8(absolute_error ? path : absolute.lexically_normal());
        for (char &c : key) {
            if (c >= 'A' && c <= 'Z')
                c = static_cast<char>(c + 32);
        }
        if (!seen_targets.insert(key).second) {
            return nothing_installed(TextBuilder()
                                         .literal("two files this export would install land on the same path ")
                                         .literal(io::quote(file.target_path))
                                         .literal(" (the products, manifests, material library and textures must "
                                                  "all take distinct names)")
                                         .take());
        }
    }
    //   Every file this call puts in place, manifests first, then the sidecars and the products, and what was at each of
    //   those names before the call touched anything: the probe decides what a rollback removes and what it puts back, so
    //   it is read before the first byte lands and never again.
    std::vector<InstalledFile> prepared;
    prepared.reserve(planned.size());
    for (std::size_t at = 0; at < planned.size(); at++) {
        InstalledFile one;
        one.path = planned[at].target_path;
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
        if (!install_bytes(prepared[at].path, *planned[at].bytes, &problem)) {
            const PlannedFile &file = planned[at];
            const std::string not_put_back = put_installed_files_back(installed);
            TextBuilder why;
            if (file.kind == InstallKind::Manifest)
                why.literal("the manifest of the model ").literal(targets[file.product].identity);
            else if (file.kind == InstallKind::Sidecar)
                why.literal("the sidecar '")
                    .literal(file.sidecar_name)
                    .literal("' of the model ")
                    .literal(targets[file.product].identity);
            else
                why.literal("the product of the model ").literal(targets[file.product].identity);
            why.literal(" could not take its name ")
                .literal(io::quote(prepared[at].path))
                .literal(": ")
                .literal(problem)
                .literal(file.kind == InstallKind::Manifest
                             ? " (no product was installed, and every file this call had already put in place was put"
                               " back as it was)"
                             : " (every file this call had already put in place was put back as it was)");
            if (!not_put_back.empty())
                why.literal("; except ").literal(not_put_back).literal(", which could not be put back");
            return nothing_installed(why.take());
        }
        installed.push_back(std::move(prepared[at]));
        const PlannedFile &file = planned[at];
        if (file.kind != InstallKind::Product)
            continue;
        ExportProduct one;
        one.path = installed.back().path;
        one.manifest = to_utf8(targets[file.product].manifest);
        one.bytes = static_cast<long long>(product_bytes[file.product].size());
        one.sha256 = sha256_of_bytes(product_bytes[file.product]);
        one.model_identity = targets[file.product].identity;
        one.model_name = targets[file.product].name;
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
bool bake_window(const op::export_baked_motion &params, const EditData &edit, BakeWindow *window,
                 std::string *refusal) {
    constexpr long long kFarthestFrame = 2147483647;
    const long long start = static_cast<long long>(edit.start_frame());
    long long first = start;
    long long last = static_cast<long long>(max_key_frame(edit));
    if (params.first_frame)
        first = *params.first_frame;
    if (params.last_frame)
        last = *params.last_frame;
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
//   profile the edit data's own cell names. Edit data with the physics cell off, or an export that leaves physics
//   bones out, bakes the plain FK motion whatever profile it names.
BakeRequest bake_request(const EditData &edit, const std::vector<std::size_t> &written, const std::string &scratch,
                         const std::vector<std::string> &product_names, const BakeWindow &window,
                         bool include_physics) {
    BakeRequest request;
    request.include_physics = include_physics;
    request.world.reserve(edit.models());
    for (std::size_t position = 0; position < edit.models(); position++) {
        const Model *model = edit.model_at(position);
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
    if (!options.physics || !include_physics) {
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

std::string file_name_of(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    return path.substr(slash == std::string::npos ? 0 : slash + 1);
}

std::string name_without_extension(const std::string &path) {
    const std::size_t slash = path.find_last_of("/\\");
    const std::size_t dot = path.find_last_of('.');
    return dot != std::string::npos && (slash == std::string::npos || dot > slash) ? path.substr(0, dot) : path;
}

std::string bake_rules(const op::export_baked_motion &params) {
    const OperatorId op = params.operator_id;
    if (params.format && *params.format != "vmd" && *params.format != "alembic")
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: format must be one of vmd, alembic; got '")
            .literal(*params.format)
            .literal("'; nothing was written")
            .take();
    if (params.paths->count > params.paths->value.size())
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: paths carries at most 32 entries; nothing was written")
            .take();
    if (params.models && params.models->count > params.models->value.size())
        return TextBuilder()
            .literal(name_of(op))
            .literal(": refusing: models carries at most 32 entries; nothing was written")
            .take();
    return {};
}

Verdict progress_of_export(const op::export_progress &params, OperatorData data, const EditData &,
                           const session::View &, const session::EditStack &, State &state) {
    Verdict answer;
    std::shared_ptr<ExportFlight> flight;
    {
        std::lock_guard lock(state.exports.mutex);
        reap_finished_flights(state.exports);
        flight = state.exports.last;
    }
    if (!flight) {
        answer.refuse(TextBuilder()
                          .literal(name_of(params.operator_id))
                          .literal(": refusing: no export has been started in this run, so there is no"
                                   " progress of one to read; nothing was read and nothing was written"));
        return answer;
    }
    std::unique_lock lock(flight->mutex);
    if (params.wait.value_or(false))
        flight->finished_cv.wait(lock, [&] { return flight->done.load(); });
    if (flight->done.load()) {
        lock.unlock();
        flight->report.write(data);
    } else {
        const auto snapshot = flight->report;
        lock.unlock();
        snapshot.write(data);
    }
    return answer;
}

Verdict cancel_the_export(const op::cancel_export &, OperatorData, const EditData &, const session::View &,
                          const session::EditStack &, State &state) {
    Verdict answer;
    const bool asked = ask_flights_to_stop(state.exports);
    if (!asked) {
        answer.refuse(
            TextBuilder().literal("cancel export: refusing: the export is not under way in this run (no bake is"
                                  " running), so there is nothing to cancel; nothing was done"));
        return answer;
    }
    return answer;
}

Verdict bake_to_motion(const op::export_baked_motion &params, OperatorData, const EditData &edit,
                       const session::View &view, const session::EditStack &, State &state) {
    Verdict answer;
    const std::string format = params.format ? std::string(*params.format) : std::string("vmd");
    const bool alembic = format == "alembic";
    ExportTable &table = state.exports;
    if (one_in_flight(table) != nullptr) {
        answer.refuse(TextBuilder()
                          .literal("export baked motion: an export is ALREADY RUNNING (the previous one has not"
                                   " finished) - only one at a time, two bakes would land in the same temporary"
                                   " directory and trample the first product. Read ")
                          .literal(name_of(OperatorId::export_progress))
                          .literal(" for where it stands, or ask ")
                          .literal(name_of(OperatorId::cancel_export))
                          .literal(" to stop it, and come back once it has finished."));
        return answer;
    }
    if (edit.models() == 0) {
        answer.refuse(
            TextBuilder().literal("export baked motion: this scene holds no model - what is baked is the motion of the"
                                  " models this call names, collapsed into pure FK, so with no model there is nothing"
                                  " to bake. Import a .pmx first, or open a project that carries one."));
        return answer;
    }
    const TextsView named_models = params.models ? texts_given(*params.models) : TextsView{};
    const TextsView named_paths = texts_given(*params.paths);
    std::vector<std::size_t> models;
    std::string refusal;
    if (named_models.empty()) {
        std::size_t model = 0;
        if (!model_a_call_names(edit, view, false, std::string_view(), &model, &refusal)) {
            answer.refuse(TextBuilder()
                              .literal("export baked motion: refusing: ")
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
                                  .literal("export baked motion: refusing: models entry ")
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
                                  .literal("export baked motion: refusing: the model '")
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
            TextBuilder().literal("export baked motion: refusing: this call names no path, and every product is written"
                                  " to a file - name one path per model (nothing was written)"));
        return answer;
    }
    if (named_paths.size() != wanted_products) {
        answer.refuse(TextBuilder()
                          .literal("export baked motion: refusing: this call resolves ")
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
                              .literal("export baked motion: refusing: paths entry ")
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
                              .literal("export baked motion: refusing: paths entries ")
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
                          .literal("export baked motion: refusing: ")
                          .literal(window_refusal)
                          .literal("; nothing was written and no temporary directory was made"));
        return answer;
    }
    bind_assets(edit);
    std::vector<ExportTarget> targets;
    std::vector<std::string> product_names;
    for (std::size_t at = 0; at < wanted_products; at++) {
        const Model *held = edit.model_at(models[at]);
        if (held == nullptr) {
            answer.refuse(TextBuilder()
                              .literal("export baked motion: refusing: no model of this scene carries position ")
                              .integer(static_cast<long long>(models[at]))
                              .literal("; nothing was written"));
            return answer;
        }
        const std::string model_source = held->record().source_path();
        if (model_source.empty()) {
            answer.refuse(TextBuilder()
                              .literal("export baked motion ")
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
                              .literal("export baked motion: refusing: the source file model ")
                              .integer(static_cast<long long>(models[at]))
                              .literal(" records cannot be read as a model (")
                              .literal(io::quote(model_source))
                              .literal("); nothing was written out."));
            return answer;
        }
        if (alembic) {
            if (asset->vertices.empty()) {
                answer.refuse(TextBuilder()
                                  .literal("export baked motion: refusing: model ")
                                  .integer(static_cast<long long>(models[at]))
                                  .literal(" has no vertices, so there is no mesh to write"));
                return answer;
            }
            if (asset->indices.empty() || asset->indices.size() % 3 != 0) {
                answer.refuse(TextBuilder()
                                  .literal("export baked motion: refusing: model ")
                                  .integer(static_cast<long long>(models[at]))
                                  .literal(" has ")
                                  .integer(static_cast<long long>(asset->indices.size()))
                                  .literal(" vertex indices, which is not a positive multiple of 3: cannot build "
                                           "triangle topology"));
                return answer;
            }
            for (std::uint32_t index : asset->indices) {
                if (index < asset->vertices.size())
                    continue;
                answer.refuse(TextBuilder()
                                  .literal("export baked motion: refusing: model ")
                                  .integer(static_cast<long long>(models[at]))
                                  .literal(" has a face index ")
                                  .integer(static_cast<long long>(index))
                                  .literal(" >= vertex count ")
                                  .integer(static_cast<long long>(asset->vertices.size()))
                                  .literal("; nothing was written"));
                return answer;
            }
        }
        const std::filesystem::path target = from_utf8(resolved[at]);
        const std::filesystem::path parent = target.parent_path();
        if (!parent.empty() && !std::filesystem::is_directory(parent, error)) {
            answer.refuse(TextBuilder()
                              .literal("export baked motion ")
                              .literal(io::quote(resolved[at]))
                              .literal(": the DIRECTORY to write into does not exist:")
                              .literal(io::quote(parent.string()))
                              .literal(" - create the directory first, then export; this layer does NOT create the"
                                       " directory for you, and leaves NO half product behind."));
            return answer;
        }
        if (std::filesystem::is_directory(target, error)) {
            answer.refuse(TextBuilder()
                              .literal("export baked motion ")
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
                          .literal("export baked motion: cannot get the system temporary directory (")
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
                                                          .literal("mmdm-export-baked-motion-")
                                                          .literal(sha256_of_text(scratch_key.take()).substr(0, 16))
                                                          .literal("-")
                                                          .literal(unique_suffix("run"))
                                                          .take();
    std::filesystem::remove_all(scratch, error);
    std::filesystem::create_directories(scratch, error);
    if (error) {
        answer.refuse(TextBuilder()
                          .literal("export baked motion: cannot create the temporary directory ")
                          .literal(io::quote(scratch.string()))
                          .literal(":")
                          .literal(system_error_text(error))
                          .literal(" (not one byte was written out)"));
        return answer;
    }
    BakeRequest request =
        bake_request(edit, models, scratch.string(), product_names, window, params.include_physics.value_or(true));
    request.format = alembic ? BakeRequest::Format::Alembic : BakeRequest::Format::Vmd;
    const std::shared_ptr<ExportFlight> flight = std::make_shared<ExportFlight>();
    {
        std::lock_guard<std::mutex> lock(flight->mutex);
        ExportProgress &report = flight->report;
        report.started = true;
        report.frame_total = static_cast<long long>(window.last) - static_cast<long long>(edit.start_frame()) + 1;
        report.scratch = scratch.string();
        report.products_wanted = static_cast<long long>(targets.size());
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
            //   The terminal reader runs before done is raised: a caller waiting on the export may drop it as soon as
            //   that wait returns.
            try {
                ExportProgress terminal;
                {
                    std::lock_guard<std::mutex> lock(flight->mutex);
                    terminal = flight->report;
                }
                note_export_terminal(terminal);
            } catch (...) {
            }
            flight->done.store(true);
            std::lock_guard<std::mutex> lock(flight->mutex);
            flight->finished_cv.notify_all();
        });
    } catch (const std::exception &thread_error) {
        std::filesystem::remove_all(scratch, error);
        answer.refuse(TextBuilder()
                          .literal("export baked motion: cannot start the WORKER THREAD:")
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
    return answer;
}

}

MMDM_BIND(export_progress, progress_of_export, nullptr, declare_export_progress_data,
          "read where the export this run is running (or the one it ran last) stands: its status, frame and "
          "stage progress, the products that landed and the problem when it did not; with no export "
          "started in this run it is refused by name")

MMDM_BIND(cancel_export, cancel_the_export, nullptr, declare_nothing,
          "ask the running export to stop; nothing is answered, and with no export running there is nothing "
          "to cancel so the call is refused by name")

MMDM_BIND(export_baked_motion, bake_to_motion, bake_rules, declare_nothing,
          "bake the named models with the motion each has in this scene, writing one product per model (a VMD or "
          "an Alembic per-material poly mesh cache beside a .mtl and its textures, as format asks) with a manifest "
          "beside it under .manifest.json; nothing is answered")

}
}
