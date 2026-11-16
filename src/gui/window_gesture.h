#pragma once

namespace mmdm {
namespace gui {

//   The product's own gesture: a double click opens this window, and while it is open the control port answers on the
//   loopback address under the portable data root. It runs the scene's loop; every other gesture (a call, a script, a
//   picture) is a headless run of the same window and does not reach here.
int the_window_runs(int argc, char **argv);

}
}
