#include "core/stop_request.h"

#include <atomic>

namespace mmdm {

namespace {

std::atomic<bool> g_the_running_call_was_asked_to_stop{false};

}

void ask_the_running_call_to_stop() { g_the_running_call_was_asked_to_stop.store(true); }

bool the_running_call_was_asked_to_stop() { return g_the_running_call_was_asked_to_stop.load(); }

void forget_the_stop_request() { g_the_running_call_was_asked_to_stop.store(false); }

}
