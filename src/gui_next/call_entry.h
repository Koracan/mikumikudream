#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   One call of this window, named on the command line: the front end builds its window, runs that one call through the
//   door, and prints what the answer says. It is how a person (or a run) asks this layer for one reading without opening
//   a display, and it is the same path a probe takes.
int the_one_call(int argc, char **argv, const std::string &name, const std::vector<std::string> &pairs);

}
}
