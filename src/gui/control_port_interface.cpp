#include "control/control_port_interface.h"

#include "control/host.h"

namespace mmdm {
namespace {

std::string read_the_widgets(HostView* view, const ControlPortHostReadings& readings)
{
    (void)readings;
    return view != nullptr ? view->live_widgets_json() : std::string();
}

std::string read_the_window(HostView* view, const ControlPortHostReadings& readings)
{
    return view != nullptr ? view->window_readings_json(readings.polls, readings.served, readings.dropped,
                                                       readings.modal)
                           : std::string();
}

const ControlPortOpBlock kWidgetsOnDemand = {&control_port_widgets_block(), &read_the_widgets};
const ControlPortOpBlock kWindowOnDemand = {&control_port_window_block(), &read_the_window};

const std::vector<ControlPortInterfaceOpDecl> kOps = {
    {"widgets",
     "answer with the window's live widget readings (the viewport's own scene and the timeline panel's "
     "own frame / live range / slider) without running anything",
     "", &kWidgetsOnDemand},
    {"window",
     "answer with the live window readings (its geometry, the host thread's own counters, whether a "
     "modal is up, and what the status bar holds right now) without running anything",
     "", &kWindowOnDemand},
};

const ControlPortLifeOwner kLife = {
    false,
    "control_port: refusing: this host's life belongs to the window in front of it, and closing that "
    "window is what takes it down; the port cannot end this host; nothing was done"};

const ControlPortInterfaceHalf kHalf = {&kOps, &kLife};

}

const ControlPortInterfaceHalf* control_port_interface_half()
{
    return &kHalf;
}

}
