#pragma once

#include <optional>
#include <string>
#include <vector>

namespace mmdm {
namespace cli {

struct SessionAction {
    enum class Kind { Start, Stop };
    Kind kind = Kind::Start;
    int port = 0;
};

//   The two gestures around one background host: start puts one in the background and prints where it answers, stop
//   ends the one this data root published. Which host is meant is read from the port file the host itself writes, so
//   there is exactly one reading of it.
int run_session_gesture(const SessionAction &action);

bool this_process_is_the_served_host();

//   The foreground service: a parent that put a port in the environment runs this process as that host, and no word a
//   person can type does. -> the exit code it ended on, or nothing when the environment handed no port over.
std::optional<int> serve_the_port_the_environment_hands_over();

}
}
