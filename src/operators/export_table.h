#pragma once

#include "operators/file_calls.h"

#include <atomic>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

namespace mmdm {
namespace operators {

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

    std::mutex mutex;
    std::vector<std::shared_ptr<ExportFlight>> flying;
    std::shared_ptr<ExportFlight> last;
};

}
}
