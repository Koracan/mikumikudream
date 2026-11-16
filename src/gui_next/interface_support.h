#pragma once

namespace mmdm {
namespace gui {

//   One hook per window surface: the calls a surface adds are registered by the file that owns that surface, so this
//   front end adds a name by filling one hook, not by editing a list of names.
void register_the_window_calls();
void register_the_structure_calls();
void register_the_time_calls();
void register_the_viewport_calls();

}
}
