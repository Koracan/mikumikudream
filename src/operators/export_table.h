#pragma once

#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace mmdm {
namespace operators {

struct OperatorData;

//   One product a batch landed: the file, the manifest beside it, and the model it carries.
struct ExportProduct {
    std::string path;
    std::string manifest;
    long long bytes = 0;
    std::string sha256;
    std::string model_identity;
    std::string model_name;
    void write(OperatorData data) const;
};

struct ExportProgress {
    bool started = false;
    bool finished = false;
    bool ok = false;
    bool cancelled = false;
    long long frames = 0;
    long long frame_last = 0;
    long long frame_total = 0;
    long long stages = 0;
    std::string stage;
    long long stage_step = 0;
    long long stage_steps = 0;
    long long products_wanted = 0;
    std::vector<ExportProduct> products;
    std::string scratch;
    std::string problem;
    void write(OperatorData data) const;
};

using ExportTerminalSink = std::function<void(const ExportProgress &)>;

//   One process-wide reader of an export's own terminal record; it is told once per flight, off every lock, and a
//   reader that throws changes nothing about the export that already ended.
void set_export_terminal_sink(ExportTerminalSink sink);
void note_export_terminal(const ExportProgress &report);

//   One export flight: the record its worker folds events into, the stop it is asked for, and the thread it runs on.
//   It outlives the call that started it, so the verdict it reached and the product it installed stay readable.
struct ExportFlight {
    std::mutex mutex;
    std::condition_variable finished_cv;
    ExportProgress report;
    std::atomic<bool> cancel{false};
    //   The worker thread's own end: later than the record's finished, and what both a join and a waiting reader
    //   are answered by.
    std::atomic<bool> done{false};
    //   The files this flight would install into, in product order, and how many of them were files before the bake
    //   began: a cancel says what was left alone, and which of those files it left alone was already there is half of
    //   that sentence.
    std::vector<std::string> targets;
    long long targets_existed = 0;
    std::thread worker;
};

//   The export table: the flights still winding down, the one this run ran last, and - through each flight's own flag -
//   the stop a cancel asks for. A flight owns a thread, so the table cancels and joins what it still holds before it
//   goes: a joinable thread reaching its destructor is a terminate.
struct ExportTable {
    ExportTable() = default;
    ~ExportTable();
    ExportTable(const ExportTable &) = delete;
    ExportTable &operator=(const ExportTable &) = delete;

    void cancel_and_join();

    std::mutex mutex;
    std::vector<std::shared_ptr<ExportFlight>> flying;
    std::shared_ptr<ExportFlight> last;
};

}
}
