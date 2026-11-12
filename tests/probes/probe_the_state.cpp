#include "probe_the_state.h"

#include "probe.h"

//   The state probe: the cells the state reading answers with, on a host of its own. It writes the two cells this
//   layer owns before it asks, so the reading has a save point and a project path to name; a probe that opens a session
//   later overwrites those two for itself.
void probe_the_state(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("state", host.the_session());

    const Identity the_known_save_point = [] {
        Identity identity;
        identity.bytes.fill(0x12);
        return identity;
    }();
    const std::string the_known_project_path = "instrument/project.mmdm";
    mmdm::operators::the_state().save_point.identity = the_known_save_point;
    mmdm::operators::the_state().project_path = the_known_project_path;

    const OperatorResult state = probe.ask(host, "state");
    const std::string state_text = state.reading.text;
    const std::string save_point = probe.text_cell(state_text, "save_point");
    const std::string project_path = probe.text_cell(state_text, "project_path");
    const bool dirty = probe.truth_cell(state_text, "dirty");
    std::printf("step=%d state-cells save_point=%s project_path=%s dirty=%s\n", probe.next_step(), save_point.c_str(),
                project_path.c_str(), yes_no(dirty));
    probe.check(save_point == the_known_save_point.hex(), "the state answer carries the save point this run wrote");
    check_the_state_cells(probe, state);
    probe.check(project_path == the_known_project_path, "the state answer carries the project path this run wrote");
    probe.check(dirty, "the state answer says the value moved since that save point");

    probe.say_done("state");
}
