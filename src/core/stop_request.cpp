#include "core/stop_request.h"

#include <atomic>

namespace mmdm {

namespace {

std::atomic<bool> g_running_call_was_asked_to_stop{false};

}

void ask_running_call_to_stop() { g_running_call_was_asked_to_stop.store(true); }

bool running_call_was_asked_to_stop() { return g_running_call_was_asked_to_stop.load(); }

void forget_stop_request() { g_running_call_was_asked_to_stop.store(false); }

}
