#pragma once

#include "operators_next/the_reading_text.h"

#include <atomic>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

namespace mmdm {
namespace operators {

//   One export flight: the record its worker folds events into, the stop it is asked for, and the thread it runs on.
//   It outlives the call that started it, so the verdict it reached and the product it installed stay readable.
struct TheExportFlight {
    std::mutex mutex;
    TheExportProgress report;
    std::atomic<bool> cancel{false};
    std::atomic<bool> done{false};
    //   Whether the product's target was a file before this flight started: it decides what a cancel says was left
    //   alone, and only the moment before the bake begins can answer it.
    bool target_existed = false;
    std::thread worker;
};

//   The export table: the flights still winding down, the one this run ran last, and - through each flight's own flag -
//   the stop a cancel asks for. A flight owns a thread, so the table cancels and joins what it still holds before it
//   goes: a joinable thread reaching its destructor is a terminate.
struct TheExportTable {
    TheExportTable() = default;
    ~TheExportTable();
    TheExportTable(const TheExportTable &) = delete;
    TheExportTable &operator=(const TheExportTable &) = delete;

    std::mutex mutex;
    std::vector<std::shared_ptr<TheExportFlight>> flying;
    std::shared_ptr<TheExportFlight> last;
};

}
}
