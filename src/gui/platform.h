#pragma once

#include <string>

namespace mmdm {
namespace gui {

//   The one sentence the window program says when it cannot start the Qt platform it was asked for; empty when the
//   plugins it names are all on disk. The window program checks this before it makes an application, because Qt's own
//   answer to a missing plugin is an abort with a dialog nobody can read on a headless run.
std::string the_platform_refusal();

//   Every entry that builds an application calls this first: a run that named no platform draws offscreen, so a build
//   machine with no desktop still answers every reading.
void start_on_the_offscreen_platform_unless_one_was_named();

}
}
