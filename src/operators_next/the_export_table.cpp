#include "operators_next/the_export_table.h"

#include <utility>

namespace mmdm {
namespace operators {

TheExportTable::~TheExportTable() {
    std::vector<std::shared_ptr<TheExportFlight>> flights;
    {
        std::lock_guard<std::mutex> lock(mutex);
        flights.swap(flying);
    }
    for (const std::shared_ptr<TheExportFlight> &flight : flights)
        flight->cancel.store(true);
    for (const std::shared_ptr<TheExportFlight> &flight : flights) {
        if (flight->worker.joinable())
            flight->worker.join();
    }
}

}
}
