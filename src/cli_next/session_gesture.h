#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace cli {

//   The three gestures around one background host: host publishes one here, start puts one in the background and prints
//   where it answers, stop ends the one this data root published. Which host is meant is read from the port file the
//   host itself writes, so there is exactly one reading of it.
int run_the_session_gesture(const std::vector<std::string> &args);

}
}
