#include "session/app_export.h"
#include "session/app_session.h"

#include "bake/engine.h"
#include "core/env.h"
#include "core/file_ops.h"
#include "io/json_writer.h"
#include "io/nanoem_support.h"
#include "operators/progress.h"
#include "operators/registry.h"
#include "report/digest.h"
#include "session/app_session_internal.h"
#include "session/model_address.h"

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

using namespace mmdm::session::app_session_detail;

namespace mmdm {
namespace session {

namespace {

std::string the_export_hold_dir() {
    const char *const hold = mmdm::environment("MMDM_EXPORT_HOLD");
    return (hold == nullptr || *hold == '\0') ? std::string() : std::string(hold);
}

//  A held reading simulates an outside world keeping the flight where it is: the reader that first
//  sees a frame parks until the go file appears or the export is cancelled.
template <typename CancelRequested>
void hold_here_until_the_criterion_says_go(const std::string &dir, bool *held,
                                           const CancelRequested &cancel_requested) {
    if (dir.empty() || *held)
        return;
    *held = true;
    const std::filesystem::path root = std::filesystem::u8path(dir);
    std::error_code error;
    std::filesystem::create_directories(root, error);
    const std::string go_path = (root / "go").u8string();
    {
        std::ofstream marker(root / "held", std::ios::binary | std::ios::trunc);
    }
    std::fprintf(stderr,
                 "[WARN] $MMDM_EXPORT_HOLD=%s is set: the first progress reading of an export parks its reader"
                 " until %s appears (a simulation of an outside world holding the flight where it is,"
                 " not a normal path; it changes no answer, no product byte and no exit code).\n",
                 dir.c_str(), go_path.c_str());
    std::fflush(stderr);
    for (;;) {
        if (std::filesystem::exists(root / "go", error))
            return;
        if (cancel_requested())
            return;
        std::this_thread::yield();
    }
}

std::string the_cancel_landing(const AppExportProgressReport &report) {
    const long long total = report.frame_total;
    if (report.frame_done <= 0) {
        return "before frame 1 of " + std::to_string(total);
    }
    if (report.stage_events > 0 && !report.stage.empty() && report.frame_done >= total) {
        return "after frame " + std::to_string(report.frame_done) + " of " + std::to_string(total) +
               " (the frame bake was complete), inside the '" + report.stage + "' stage at step " +
               std::to_string(report.stage_step) + "/" + std::to_string(report.stage_steps);
    }
    return "at frame " + std::to_string(report.frame_done) + " of " + std::to_string(total);
}

std::string the_cancelled_verdict(const AppExportMailbox &mailbox, const AppExportProgressReport &report) {
    return "export baked VMD " + quote(report.product_path) + ": CANCELLED " + the_cancel_landing(report) +
           " (the cancel control in the window's progress cell was pressed) - NOTHING WAS INSTALLED: the target " +
           quote(report.product_path) +
           (mailbox.target_existed
                ? " was not written by a single byte (the file that was already there still holds the same bytes)"
                : " was not created at all (this run wrote no file there)") +
           ", no .part file was left behind, the temporary directory " + quote(report.scratch) +
           " and the motion it held are deleted as the bake winds down, and the session's undo stack was never"
           " touched (an export is not an undoable action). The operator call that was already in flight is"
           " discarded: a listener cannot break the bake (a progress sink never stops the library call), so its"
           " product is thrown"
           " away and never reaches the target. The session is free for another export once this bake reaches"
           " its own end.";
}

//  The worker's only entry into the mailbox: fold one event into the snapshot, and notice a cancel at the
//  next frame boundary (the frames after it are not progress of this flight). The cancel itself is not the
//  end of the job: the bake still has to reach its own end, and only then does the snapshot say finished.
void fold_the_export_event(const std::shared_ptr<AppExportMailbox> &mailbox, const OperatorProgress &event) {
    std::lock_guard<std::mutex> lock(mailbox->mutex);
    AppExportProgressReport &report = mailbox->report;
    if (report.finished || report.cancelled)
        return;
    if (event.kind == OperatorProgress::Kind::Frames) {
        if (report.frame_events == 0) {
            report.frame_first = event.done;
        } else {
            if (event.done < report.frame_done)
                report.frame_monotone = false;
            if (event.done != report.frame_done + 1)
                report.frame_per_frame = false;
        }
        ++report.frame_events;
        report.frame_done = event.done;
        report.frame_total = event.total;
    } else {
        ++report.stage_events;
        report.stage = event.stage;
        report.stage_step = event.step;
        report.stage_steps = event.steps;
    }
    if (!mailbox->cancel.load())
        return;
    report.cancelled = true;
    report.cancel_frame = report.frame_done;
    report.problem = the_cancelled_verdict(*mailbox, report);
}

void mark_the_cancel(const std::shared_ptr<AppExportMailbox> &mailbox) {
    std::lock_guard<std::mutex> lock(mailbox->mutex);
    AppExportProgressReport &report = mailbox->report;
    if (report.finished)
        return;
    report.cancelled = true;
    report.finished = true;
    report.cancel_frame = report.frame_done;
    report.problem = the_cancelled_verdict(*mailbox, report);
}

std::string the_temporary_product(const std::filesystem::path &scratch, const std::string &model_source) {
    return (scratch / (file_stem(model_source) + "_baked.vmd")).u8string();
}

//  Read the product the bake wrote back, check it is the batch it named, and install it with one rename.
std::string install_the_exported_product(const std::filesystem::path &scratch, const std::string &model_source,
                                         const std::filesystem::path &target, const AppExportProgressReport &report,
                                         const BakedProduct &product, long long *bytes_out, std::string *sha_out) {
    if (!product.ok) {
        return "export baked VMD " + quote(report.product_path) +
               ": the bake did not run to a product (the verdict of the library call is negative: " +
               unnamed_bake_failure(product.problem, product.log) +
               " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)";
    }
    const std::filesystem::path product_file = std::filesystem::u8path(the_temporary_product(scratch, model_source));
    std::vector<std::uint8_t> bytes;
    std::string read_error;
    if (!nanoem_support::read_binary_file(product_file.string(), bytes, read_error)) {
        return "export baked VMD " + quote(report.product_path) + ": the bake reports success, yet its product " +
               quote(product_file.u8string()) + " cannot be read back:" + read_error +
               " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)";
    }
    if (bytes.empty()) {
        return "export baked VMD " + quote(report.product_path) +
               ": the product the bake wrote is an EMPTY file (0 bytes) - an empty product is not green (the"
               " temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)";
    }
    if (product.vmd_path.empty()) {
        return "export baked VMD " + quote(report.product_path) +
               ": the bake reports success, yet it did NOT NAME which product it wrote - without that name there is"
               " nothing to reconcile the one on disk against; it is not installed, and success is not reported"
               " (the temporary directory has been deleted; NOT ONE BYTE WAS WRITTEN OUT)";
    }
    if (std::filesystem::u8path(product.vmd_path).lexically_normal() != product_file.lexically_normal()) {
        return "export baked VMD " + quote(report.product_path) + ": the product path reported by the bake " +
               quote(product.vmd_path) + " is not the one it should have written " + quote(product_file.u8string()) +
               " (the ledger does not match so nothing is installed; the temporary directory has been deleted; NOT"
               " ONE BYTE WAS WRITTEN OUT)";
    }
    const std::string disk_sha = sha256_of_bytes(bytes);
    if (product.vmd_bytes != static_cast<long long>(bytes.size()) || product.vmd_sha256 != disk_sha) {
        return "export baked VMD " + quote(report.product_path) + ": the product reported by the bake is " +
               std::to_string(product.vmd_bytes) + " bytes sha256=" + product.vmd_sha256 + ", the one on disk is " +
               std::to_string(bytes.size()) + " bytes sha256=" + disk_sha +
               " - the two are not the same batch of bytes (what was read is not the one the bake just wrote); it is"
               " not installed and success is not reported (the temporary directory has been deleted; NOT ONE BYTE"
               " WAS WRITTEN OUT)";
    }
    std::error_code error;
    const std::string part_path = report.product_path + "." + unique_suffix("part");
    std::string write_error;
    if (!write_binary_bytes(part_path, bytes.data(), bytes.size(), &write_error)) {
        std::filesystem::remove(std::filesystem::u8path(part_path), error);
        return "export baked VMD " + quote(report.product_path) + ": writing to disk failed:" + write_error +
               " (the temporary file " + quote(part_path) +
               " has been deleted - NO half product is left; the file that was there on disk is untouched by a"
               " single byte)";
    }
    std::filesystem::rename(std::filesystem::u8path(part_path), target, error);
    if (error) {
        const std::string why = system_error_text(error);
        std::filesystem::remove(std::filesystem::u8path(part_path), error);
        return "export baked VMD " + quote(report.product_path) +
               ": renaming the temporary file into the product"
               " failed:" +
               why +
               " (the temporary file has been deleted - NO half product is left; the file that"
               " was there on disk is untouched by a single byte)";
    }
    report_export_commit(report.product_path, static_cast<long long>(bytes.size()), disk_sha,
                         report.frame_events + report.stage_events);
    *bytes_out = static_cast<long long>(bytes.size());
    *sha_out = disk_sha;
    return {};
}

//  The worker's wrap-up: one verdict into the mailbox, the temporary directory gone, no session cell touched.
void wrap_the_export_up(const std::shared_ptr<AppExportMailbox> &mailbox, const mmdm::BakedProduct &product,
                        const std::filesystem::path &scratch, const std::filesystem::path &target,
                        const std::string &model_source) {
    std::error_code cleanup_error;
    if (mailbox->cancel.load()) {
        mark_the_cancel(mailbox);
        std::filesystem::remove_all(scratch, cleanup_error);
        return;
    }
    std::string problem;
    long long bytes = 0;
    std::string sha;
    {
        std::lock_guard<std::mutex> lock(mailbox->mutex);
        if (mailbox->report.finished)
            return;
        problem = install_the_exported_product(scratch, model_source, target, mailbox->report, product, &bytes, &sha);
    }
    if (problem.empty()) {
        std::lock_guard<std::mutex> lock(mailbox->mutex);
        mailbox->report.product_bytes = bytes;
        mailbox->report.product_sha256 = sha;
        mailbox->report.ok = true;
        mailbox->report.finished = true;
        std::filesystem::remove_all(scratch, cleanup_error);
        return;
    }
    std::lock_guard<std::mutex> lock(mailbox->mutex);
    mailbox->report.problem = problem;
    mailbox->report.finished = true;
    std::filesystem::remove_all(scratch, cleanup_error);
}

}

std::string export_progress_text(const AppExportProgressReport &report) {
    if (!report.started)
        return "no export has been started in this session";
    std::string text = std::string("the export ") + (report.finished ? "has finished" : "is still running") +
                       ": frames " + std::to_string(report.frame_events) + " (" + std::to_string(report.frame_first) +
                       ".." + std::to_string(report.frame_done) + " / " + std::to_string(report.frame_total) +
                       " frames; +1 per frame=" + yes_no(report.frame_per_frame) +
                       ", monotonically non-decreasing=" + yes_no(report.frame_monotone) + "); stage events " +
                       std::to_string(report.stage_events) +
                       " (last: " + (report.stage.empty() ? std::string("-") : report.stage) + " " +
                       std::to_string(report.stage_step) + "/" + std::to_string(report.stage_steps) + "); verdict " +
                       (report.ok ? "ok" : (report.cancelled ? "cancelled" : (report.finished ? "failed" : "open")));
    if (!report.product_sha256.empty()) {
        text += "; the product " + quote(report.product_path) + " " + std::to_string(report.product_bytes) +
                " bytes sha256=" + report.product_sha256;
    } else {
        text += "; the product path " + quote(report.product_path) + " holds no product of this run";
    }
    if (!report.problem.empty())
        text += "; " + report.problem;
    return text;
}

std::string export_progress_json(const std::string &surface, const AppExportProgressReport &report) {
    std::string json =
        std::string("{") + "\"surface\":" + mmdm::json::quote(surface) +
        ",\"started\":" + (report.started ? "true" : "false") +
        ",\"finished\":" + (report.finished ? "true" : "false") + ",\"ok\":" + (report.ok ? "true" : "false") +
        ",\"cancelled\":" + (report.cancelled ? "true" : "false") +
        ",\"frames\":" + mmdm::json::integer(report.frame_events) +
        ",\"frame_first\":" + mmdm::json::integer(report.frame_first) +
        ",\"frame_last\":" + mmdm::json::integer(report.frame_done) +
        ",\"frame_total\":" + mmdm::json::integer(report.frame_total) +
        ",\"per_frame\":" + (report.frame_per_frame ? "true" : "false") +
        ",\"monotone\":" + (report.frame_monotone ? "true" : "false") +
        ",\"stages\":" + mmdm::json::integer(report.stage_events) + ",\"stage\":" + mmdm::json::quote(report.stage) +
        ",\"stage_step\":" + mmdm::json::integer(report.stage_step) +
        ",\"stage_steps\":" + mmdm::json::integer(report.stage_steps) +
        ",\"cancel_frame\":" + mmdm::json::integer(report.cancel_frame) +
        ",\"product\":" + mmdm::json::quote(report.product_path) +
        ",\"bytes\":" + mmdm::json::integer(report.product_bytes) +
        ",\"sha256\":" + mmdm::json::quote(report.product_sha256) +
        ",\"problem\":" + mmdm::json::quote(report.problem) + "}";
    return json;
}

AppExportProgressReport AppSession::export_progress_snapshot() const {
    std::shared_ptr<AppExportMailbox> mailbox;
    {
        std::lock_guard<std::mutex> lock(export_mutex_);
        reap_the_export_jobs();
        mailbox = export_last_;
    }
    if (!mailbox)
        return AppExportProgressReport{};
    std::lock_guard<std::mutex> lock(mailbox->mutex);
    return mailbox->report;
}

AppExportProgressReport AppSession::export_progress() const {
    const AppExportProgressReport report = export_progress_snapshot();
    if (!report.started)
        return report;
    std::shared_ptr<AppExportMailbox> mailbox;
    {
        std::lock_guard<std::mutex> lock(export_mutex_);
        mailbox = export_last_;
    }
    if (!mailbox)
        return report;
    hold_here_until_the_criterion_says_go(the_export_hold_dir(), &export_hold_taken_,
                                          [&mailbox]() { return mailbox->cancel.load(); });
    return report;
}

bool AppSession::export_in_progress() const {
    std::lock_guard<std::mutex> lock(export_mutex_);
    reap_the_export_jobs();
    for (const std::shared_ptr<AppExportJob> &job : export_jobs_) {
        if (job->thread_done.load())
            continue;
        std::lock_guard<std::mutex> mailbox_lock(job->mailbox->mutex);
        if (!job->mailbox->report.finished)
            return true;
    }
    return false;
}

void AppSession::reap_the_export_jobs() const {
    for (auto it = export_jobs_.begin(); it != export_jobs_.end();) {
        if (!(*it)->thread_done.load()) {
            ++it;
            continue;
        }
        if ((*it)->worker.joinable())
            (*it)->worker.join();
        it = export_jobs_.erase(it);
    }
}

void AppSession::abandon_the_export_jobs() {
    std::lock_guard<std::mutex> lock(export_mutex_);
    for (const std::shared_ptr<AppExportJob> &job : export_jobs_)
        job->mailbox->cancel.store(true);
    for (const std::shared_ptr<AppExportJob> &job : export_jobs_) {
        if (job->worker.joinable())
            job->worker.join();
    }
    export_jobs_.clear();
}

void AppSession::request_export_cancel() {
    std::lock_guard<std::mutex> lock(export_mutex_);
    for (const std::shared_ptr<AppExportJob> &job : export_jobs_)
        job->mailbox->cancel.store(true);
}

AppOutcome AppSession::cancel_export(const std::string &action) {
    AppOutcome outcome = begin("cancel_export", action);
    bool asked = false;
    {
        std::lock_guard<std::mutex> lock(export_mutex_);
        for (const std::shared_ptr<AppExportJob> &job : export_jobs_) {
            if (job->thread_done.load())
                continue;
            std::lock_guard<std::mutex> mailbox_lock(job->mailbox->mutex);
            if (job->mailbox->report.finished)
                continue;
            job->mailbox->cancel.store(true);
            asked = true;
        }
    }
    if (!asked) {
        outcome.status = "refused";
        outcome.message =
            "cancel export: the export is not under way in this session (no bake is running), so there is nothing"
            " to cancel; nothing was done";
        last_error_ = outcome.message;
        return finish(std::move(outcome));
    }
    outcome.ok = true;
    outcome.status = "ok";
    outcome.message =
        "cancel export: the export that is running was asked to stop - the worker notices it at the next frame"
        " boundary, installs nothing (the file that was already there keeps its bytes, no .part file is left"
        " behind), deletes its temporary directory as it winds down, and the reading export_progress says where"
        " the cancel landed; the session stays busy until that bake reaches its own end (the bake cannot be"
        " interrupted, so the worker only sees the cancel at a frame boundary) and is free for another export"
        " after that";
    return finish(std::move(outcome));
}

AppOutcome AppSession::export_baked_vmd(const ModelAddress &model, const std::string &path, const std::string &action) {
    if (export_in_progress()) {
        AppOutcome outcome = begin("export_baked_vmd", action);
        outcome.status = "refused";
        outcome.message =
            "export baked VMD: an export is ALREADY RUNNING (the previous one has not finished) - only one at a"
            " time, two bakes would land in the same temporary directory and trample the first product. Read"
            " export_progress for where it stands, or ask cancel_export to stop it, and come back once it has"
            " finished.";
        last_error_ = outcome.message;
        outcome.export_problem = outcome.message;
        return finish(std::move(outcome));
    }
    AppOutcome addressed = begin("export_baked_vmd", action);
    std::size_t target = 0;
    if (timeline_session().scene().models.empty()) {
        addressed.status = "refused";
        addressed.message =
            "export baked VMD: this scene holds no model - what is baked is the motion of ONE model, named by the"
            " identity the readings report, so with no model there is nothing to collapse into pure FK. Import a .pmx"
            " first, or open a project that carries one.";
        last_error_ = addressed.message;
        addressed.export_problem = addressed.message;
        return finish(std::move(addressed));
    }
    if (!the_model_this_call_names(model, "export_baked_vmd", &addressed, &target))
        return finish(std::move(addressed));
    const ModelInstance &named_model = timeline_session().scene().models[target];
    if (named_model.motion.empty() && named_model.motion_source.empty()) {
        addressed.status = "refused";
        addressed.message = "export baked VMD: " + model_cell(timeline_session(), target) +
                            " carries no motion yet - what is baked is that model's OWN motion, and with no motion"
                            " there is nothing to collapse into pure FK. Open a .vmd on it first, or open a project"
                            " whose file carries that model's keys.";
        last_error_ = addressed.message;
        addressed.export_problem = addressed.message;
        return finish(std::move(addressed));
    }
    std::string resolved = path;
    FileDialogResult origin;
    if (resolved.empty()) {
        FileDialogRequest request = file_dialog_request(FileDialogKind::ExportBakedVmd);
        request.suggested = suggested_export_name(target);
        const FileDialogResult answer = ask_for_a_path(request);
        if (!answer.answered)
            return dialog_outcome("export_baked_vmd", action, answer);
        resolved = answer.path;
        origin = answer;
    }
    return do_export_baked_vmd(target, resolved, action, origin);
}

AppOutcome AppSession::do_export_baked_vmd(std::size_t model, const std::string &resolved, const std::string &action,
                                           const FileDialogResult &origin) {
    AppOutcome outcome = begin("export_baked_vmd", action);
    outcome.file_path = resolved;
    outcome.notes = dialog_notes(origin);
    outcome.file_source = origin.source;
    outcome.file_from_queue = origin.from_queue;
    const auto refuse = [&outcome, this](const std::string &why) {
        outcome.status = "refused";
        outcome.message = why;
        outcome.export_problem = why;
        last_error_ = why;
        return finish(outcome);
    };

    const std::filesystem::path fs_target = std::filesystem::u8path(resolved);
    const std::filesystem::path parent = fs_target.parent_path();
    std::error_code fs_error;
    if (!parent.empty() && !std::filesystem::is_directory(parent, fs_error)) {
        return refuse("export baked VMD " + quote(resolved) +
                      ": the DIRECTORY to write into does not exist:" + quote(parent.string()) +
                      " - create the directory first, then export; this layer does NOT create the directory for you,"
                      " and leaves NO half product behind.");
    }
    if (std::filesystem::is_directory(fs_target, fs_error)) {
        return refuse("export baked VMD " + quote(resolved) +
                      ": the target is already a DIRECTORY, cannot write into it - "
                      "the product path must point at a file (this layer does not guess which one you meant).");
    }
    std::error_code target_probe_error;
    const bool target_existed = std::filesystem::is_regular_file(fs_target, target_probe_error);

    outcome.export_model = model;
    outcome.export_model_identity = timeline_session().model_identity_cell(model);
    const std::string export_model_path = timeline_session().scene().models[model].source_path;
    if (export_model_path.empty()) {
        return refuse("export baked VMD " + quote(resolved) + ": " + model_cell(timeline_session(), model) +
                      " records no source file on disk, so the bones and shapes of that model cannot be read to"
                      " bake them; nothing was written out.");
    }
    outcome.export_attempted = true;
    std::vector<std::uint8_t> motion_bytes;
    std::string encode_error;
    if (!timeline_session().write_motion_bytes(model, &motion_bytes, &encode_error)) {
        return refuse("export baked VMD: encoding the motion of " + model_cell(timeline_session(), model) +
                      " into VMD failed:" + encode_error +
                      " (the only encoder = reproduce_motion in eval/vmd_draft.h) - not one byte was written out.");
    }
    outcome.export_motion_bytes = motion_bytes.size();
    outcome.export_motion_sha256 = sha256_of_bytes(motion_bytes);

    const std::filesystem::path temp_root = std::filesystem::temp_directory_path(fs_error);
    if (fs_error) {
        return refuse(
            "export baked VMD: cannot get the system temporary directory (" + fs_error.message() +
            ") - the bake needs an output directory and without it there is nothing to run (not one byte was written"
            " out).");
    }
    std::error_code absolute_error;
    const std::filesystem::path absolute_target = std::filesystem::absolute(fs_target, absolute_error);
    const std::string scratch_key = (absolute_error ? fs_target : absolute_target).u8string();
    const std::filesystem::path scratch =
        temp_root / ("mmdm-export-baked-vmd-" + sha256_of_text(scratch_key).substr(0, 16) + "-" + unique_suffix("run"));
    std::filesystem::remove_all(scratch, fs_error);
    std::filesystem::create_directories(scratch, fs_error);
    if (fs_error) {
        return refuse("export baked VMD: cannot create the temporary directory " + quote(scratch.string()) + ":" +
                      fs_error.message() + " (not one byte was written out)");
    }
    outcome.export_scratch = scratch.string();
    const std::filesystem::path model_motion = scratch / "model-motion.vmd";
    {
        std::string write_error;
        if (!write_binary_bytes(model_motion.string(), motion_bytes.data(), motion_bytes.size(), &write_error)) {
            std::filesystem::remove_all(scratch, fs_error);
            return refuse("export baked VMD: cannot write the temporary motion file " + quote(model_motion.string()) +
                          ":" + write_error +
                          " (the temporary directory has been deleted; not one byte was written out)");
        }
    }
    outcome.export_motion_path = model_motion.u8string();

    const TimelineRun &meta = timeline_session().meta();
    const int start_frame = meta.start_frame;
    const int end_frame = static_cast<int>(timeline_session().timeline_end());
    mmdm::BakeRequest request;
    request.model = export_model_path;
    request.motion = model_motion.string();
    request.output_dir = scratch.string();
    request.start = std::to_string(start_frame);
    request.end = std::to_string(end_frame);
    if (meta.profile == "none" || meta.profile.empty()) {
        request.physics = mmdm::Switch::Off;
    } else {
        request.physics = mmdm::Switch::On;
        request.profile = meta.profile_handover.empty() ? meta.profile : meta.profile_handover;
        request.profile_sha256 = meta.profile_sha256;
        request.gravity =
            number_text(meta.gravity.x) + "," + number_text(meta.gravity.y) + "," + number_text(meta.gravity.z);
        request.substeps = std::to_string(meta.substeps);
    }
    std::string params_text;
    const auto note_param = [&params_text](const char *key, const std::string &value) {
        if (value.empty())
            return;
        if (!params_text.empty())
            params_text += " ";
        params_text += std::string(key) + "=" + quote(value);
    };
    note_param("model", request.model);
    note_param("motion", request.motion);
    note_param("output-dir", request.output_dir);
    note_param("start", request.start);
    note_param("end", request.end);
    note_param("physics", request.physics == mmdm::Switch::Off ? std::string("off") : std::string("on"));
    note_param("profile", request.profile);
    note_param("profile-sha256", request.profile_sha256);
    note_param("gravity", request.gravity);
    note_param("substeps", request.substeps);
    outcome.export_operator = "bake";
    outcome.export_params = params_text;

    const long long frame_total = end_frame - static_cast<long long>(start_frame) + 1;
    const std::shared_ptr<AppExportMailbox> mailbox = std::make_shared<AppExportMailbox>();
    mailbox->target_existed = target_existed;
    {
        std::lock_guard<std::mutex> lock(mailbox->mutex);
        AppExportProgressReport &report = mailbox->report;
        report.started = true;
        report.frame_total = frame_total;
        report.product_path = resolved;
        report.scratch = scratch.string();
    }
    const std::shared_ptr<AppExportJob> job = std::make_shared<AppExportJob>();
    job->mailbox = mailbox;
    std::atomic<bool> *const done = &job->thread_done;
    const std::string model_source = export_model_path;
    try {
        job->worker = std::thread([mailbox, request, scratch, fs_target, model_source, done]() {
            mmdm::set_operator_progress_sink(
                [mailbox](const OperatorProgress &event) { fold_the_export_event(mailbox, event); });
            mmdm::BakedProduct product;
            try {
                product = mmdm::bake_the_model(request);
            } catch (const std::exception &error) {
                product.ok = false;
                product.problem = std::string("an exception was thrown INSIDE THE WORKER THREAD:") + error.what();
            } catch (...) {
                product.ok = false;
                product.problem = "an exception was thrown INSIDE THE WORKER THREAD: (not a std::exception)";
            }
            mmdm::clear_operator_progress_sink();
            wrap_the_export_up(mailbox, product, scratch, fs_target, model_source);
            done->store(true);
        });
    } catch (const std::exception &error) {
        std::filesystem::remove_all(scratch, fs_error);
        return refuse("export baked VMD " + quote(resolved) + ": cannot start the WORKER THREAD:" + error.what() +
                      " (the bake did not run - not one byte was written out by this run; the temporary directory has"
                      " been deleted)");
    }
    {
        std::lock_guard<std::mutex> lock(export_mutex_);
        reap_the_export_jobs();
        export_jobs_.push_back(job);
        export_last_ = mailbox;
        export_hold_taken_ = false;
    }
    outcome.export_progress = export_progress_snapshot();
    outcome.ok = true;
    outcome.status = "ok";
    outcome.product_summary = "export baked VMD: STARTED, " + std::to_string(frame_total) +
                              " frame(s) to bake, the product " + quote(resolved) + " is not written yet";
    outcome.message =
        "export baked VMD " + quote(resolved) + ": STARTED on a WORKER THREAD for " +
        model_cell(timeline_session(), model) +
        " - this call answered as soon as the bake began and does NOT wait for it: the flight covers " +
        std::to_string(frame_total) + " frame(s) and the product " + quote(resolved) +
        " is not there yet; the bake ran in the library this call went through (arguments: " + params_text +
        "); the motion handed to the bake is THAT MODEL'S OWN MOTION (materialised " +
        std::to_string(outcome.export_motion_bytes) + " bytes sha256=" + outcome.export_motion_sha256 +
        ", the single encoder reproduce_motion) - its bone and morph keys and no camera key at all, because the"
        " scene's camera track is the scene's and has its own door (export_camera): " +
        std::to_string(timeline_session().scene().camera_keyframes.size()) +
        " of them stayed out of this product; * the product is installed by ONE rename when the bake finishes, and"
        " until then the file that is already there keeps its bytes *; * the byte count and the digest of the"
        " product are in the progress reading, not in this answer *; * this export CAN BE CANCELLED (the progress"
        " cell in the window carries a cancel control: a cancel is noticed at the next frame boundary, nothing"
        " half-written is left on disk, and the file that was already there is untouched byte for byte) *; the"
        " reading export_progress answers the frames, the stage, whether it is finished, the product path and any"
        " problem, and a second export while this one runs is refused by name";
    return finish(std::move(outcome));
}

}
}
