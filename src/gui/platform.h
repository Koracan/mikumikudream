#pragma once

#include <string>

namespace mmdm {
namespace gui {

//   The one sentence the window program says when it cannot start the Qt platform it was asked for; empty when the
//   plugins it names are all on disk. The window program checks this before it makes an application, because Qt's own
//   answer to a missing plugin is an abort with a dialog nobody can read on a headless run.
std::string platform_refusal();

//   Every entry that builds an application calls this first: a run that named no platform draws offscreen, so a build
//   machine with no desktop still answers every reading. A Vulkan device is the platform plugin's to hand out and the
//   offscreen one hands out none, so a run that asks for Vulkan names the machine's own platform first and keeps
//   offscreen behind it as the fallback.
void start_on_offscreen_platform_unless_one_was_named(bool vulkan_is_requested);

//   The window entry calls this first: with a display it keeps the platform the machine's session names, and with
//   none it draws offscreen. Qt's own answer to "no display" is an abort, and a window nobody can see is still a
//   session (the control port keeps answering), which is what a headless run of this package is for.
void use_display_unless_machine_has_none();

//   Whether the platform this process names hands out a Vulkan instance at all. A Vulkan run asks the scene graph for
//   one, and the headless plugin has none to offer, so the question is asked before that pin, not after the process is
//   gone.
bool the_named_platform_hands_out_a_vulkan_instance();

}
}
