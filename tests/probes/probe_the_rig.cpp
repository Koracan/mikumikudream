#include "probe_the_rig.h"

#include "probe.h"

//   The rig probe: the readings of a session with no model, on a host of its own, and the one pose the store keeps.
//   It empties the rig cell before it starts, so the change count it checks is its own.
void probe_the_rig(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("rig", host.the_session());

    mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    store.rig = mmdm::operators::DerivedStore::RigSlot{};

    //   The rig readings: a session with no model has no pose, no family to draw and no skeleton to write, and each
    //   of them says which of those it is missing instead of answering zeros.
    const OperatorResult properties = probe.ask(host, "properties");
    std::printf("step=%d properties-cells pose_ok=%s problem=%s\n", probe.next_step(),
                yes_no(probe.truth_cell(properties.reading.text, "ok")),
                probe.text_cell(properties.reading.text, "problem").c_str());
    probe.check(!probe.truth_cell(properties.reading.text, "ok"),
                "the properties reading of an empty session answers no pose");
    probe.check(probe.text_cell(properties.reading.text, "problem") != "-", "the pose says why it is not there");

    Params the_pixels;
    the_pixels["width"] = "800";
    the_pixels["height"] = "600";
    probe.ask_with(host, "instrument_set_the_viewport_pixels", the_pixels);
    const OperatorResult handles = probe.ask_with(host, "handles", Params());
    std::printf("step=%d handles-cells families_drawn=%s camera_gizmo_ok=%s camera_gizmo_pixel=%s\n", probe.next_step(),
                probe.number_cell(handles.reading.text, "families_drawn").c_str(),
                yes_no(probe.truth_cell(handles.reading.text, "camera_gizmo_ok")),
                probe.array_cell(handles.reading.text, "camera_gizmo_pixel").c_str());
    probe.check(probe.number_cell(handles.reading.text, "families_drawn") == "0",
                "the handles of a session with no model draw no family");
    probe.check(probe.truth_cell(handles.reading.text, "camera_gizmo_ok"),
                "the camera gizmo answers a pixel when the view carries a pixel pair");
    Params no_pixels;
    no_pixels["width"] = "0";
    no_pixels["height"] = "0";
    probe.ask_with(host, "instrument_set_the_viewport_pixels", no_pixels);
    const OperatorResult handles_without_pixels = probe.ask(host, "handles");
    std::printf("step=%d handles-cells camera_gizmo_problem=%s\n", probe.next_step(),
                probe.text_cell(handles_without_pixels.reading.text, "camera_gizmo_problem").c_str());
    probe.check(!probe.truth_cell(handles_without_pixels.reading.text, "camera_gizmo_ok"),
                "the camera gizmo answers no pixel when the view carries none");
    probe.check(probe.text_cell(handles_without_pixels.reading.text, "camera_gizmo_problem").size() > 4,
                "the camera gizmo names the pixel pair the view did not carry instead of guessing one");

    const OperatorResult graph = probe.ask(host, "ik_graph");
    probe.check(graph.refused, "the graph reading of a session with no model is refused by name");

    Params the_product;
    the_product["output"] = "build/test-tmp/instrument/bones.jsonl";
    const OperatorResult bones = probe.ask_with(host, "dump_bones", the_product);
    probe.check(bones.refused, "the bone exit of a session with no model is refused by name");

    probe.ask(host, "model_usage");
    probe.ask(host, "model_usage");
    std::printf("step=%d rig-evaluations changes=%lld\n", probe.next_step(), store.rig.changes);
    probe.check(store.rig.changes == 1,
                "two model usage readings asked the rig for one pose: the store answered the second");

    //   The key, forged from outside: one cell of it moves and the rig has to evaluate again.
    store.rig.frame = 999;
    probe.ask(host, "model_usage");
    std::printf("step=%d rig-evaluations after-forge=%lld\n", probe.next_step(), store.rig.changes);
    probe.check(store.rig.changes == 2, "a forged key cell made the rig evaluate again");

    probe.say_done("rig");
}
