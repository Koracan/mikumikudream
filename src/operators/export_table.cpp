module;

#include <utility>
#include <algorithm>
#include <optional>
#include <string>
#include <vector>
#include "io/data_sink_declaring.h"
#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>
#include "io/declared_shape.h"
#include <concepts>
#include <type_traits>
#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <span>

module mmdm.operators;

import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

std::mutex &terminal_sink_mutex() {
    static std::mutex mutex;
    return mutex;
}

ExportTerminalSink &terminal_sink() {
    static ExportTerminalSink sink;
    return sink;
}

}

void set_export_terminal_sink(ExportTerminalSink sink) {
    std::lock_guard<std::mutex> lock(terminal_sink_mutex());
    terminal_sink() = std::move(sink);
}

void note_export_terminal(const ExportProgress &report) {
    try {
        ExportTerminalSink sink;
        {
            std::lock_guard<std::mutex> lock(terminal_sink_mutex());
            sink = terminal_sink();
        }
        if (sink)
            sink(report);
    } catch (...) {
    }
}

void ExportTable::cancel_and_join() {
    std::vector<std::shared_ptr<ExportFlight>> flights;
    {
        std::lock_guard<std::mutex> lock(mutex);
        flights.swap(flying);
    }
    for (const std::shared_ptr<ExportFlight> &flight : flights)
        flight->cancel.store(true);
    for (const std::shared_ptr<ExportFlight> &flight : flights) {
        if (flight->worker.joinable())
            flight->worker.join();
    }
}

ExportTable::~ExportTable() { cancel_and_join(); }

}
}
