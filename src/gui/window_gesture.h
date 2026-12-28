#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

struct WindowWish {
    bool given = false;
    bool none = false;
    int port = 0;
    std::vector<std::string> paths;
};

//   The product's own gesture: a double click opens this window, and while it is open the control port answers on the
//   loopback address under the portable data root. Paths named on the command line are opened once the window is up. It
//   runs the scene's loop; every other gesture (a call, a script, a picture) is a headless run of the same window and
//   does not reach here.
int window_runs(int argc, char **argv, const WindowWish &wish);

}
}
