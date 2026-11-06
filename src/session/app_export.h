#pragma once

#include <atomic>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

namespace mmdm {
namespace session {

//  One export reading's cells: the worker only folds into this one record, and every reader takes a snapshot
//  (there is no queue and no per-event reader any more).
struct AppExportProgressReport {
    bool started = false;
    bool finished = false;
    bool ok = false;
    bool cancelled = false;
    long long frame_events = 0;
    long long frame_first = 0;
    long long frame_done = 0;
    long long frame_total = 0;
    bool frame_per_frame = true;
    bool frame_monotone = true;
    long long stage_events = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    long long cancel_frame = 0;
    std::string product_path;
    long long product_bytes = 0;
    std::string product_sha256;
    std::string scratch;
    std::string problem;

    //  The one place "the job is running" is computed: a started job that has not finished yet (the bake may
    //  still be winding down after a cancel, which is why this is not the same question as "was it cancelled").
    bool running() const { return started && !finished; }
};

//  One export's mailbox: it outlives the job the session let go of, so the last reading stays readable.
struct AppExportMailbox {
    std::mutex mutex;
    AppExportProgressReport report;
    std::atomic<bool> cancel{false};
    bool target_existed = false;
};

//  One export's worker: the thread belongs to the session's table, and every thread still running there is
//  joined when the host goes away.
struct AppExportJob {
    std::shared_ptr<AppExportMailbox> mailbox;
    std::thread worker;
    std::atomic<bool> thread_done{false};
};

//  The reading's own sentence (the log line a caller reads next to the answer); its JSON half lives with the
//  other readings' JSON, one file for that family.
std::string export_progress_text(const AppExportProgressReport &report);

}
}
