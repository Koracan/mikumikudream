#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   One script file on this window: the window is made first, because a script of this layer reaches the interface
//   operators through the same door the window asks, and those calls read the window out of the environment. The line
//   is the command line's own ('python <script.py> [-- args...]'), refused by the same words.
int run_a_script(int argc, char **argv, const std::vector<std::string> &args);

}
}
