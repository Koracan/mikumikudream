#include "operators_next/export_table.h"

#include <utility>

namespace mmdm {
namespace operators {

ExportTable::~ExportTable() {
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

}
}
