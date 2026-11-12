#include "probe_the_history.h"

#include "probe.h"

//   The history probe: the three writers, one scope at a time, on a host of its own. A call that is its own outermost
//   scope is one step, a script's writes close as one step, a scope that lands the value it started from is no step,
//   and undo and redo move the cursor and leave the view alone. The checks name depths relative to the depth this host
//   starts on, so a host that starts with a step already pushes its first step at depth_at_start + 1.
void probe_the_history(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("history", host.the_session());

    //   The three writers of the history, and the face each of them declares: the face is read off the answer type of
    //   its own implementation, so this line is the registration and the type saying the same thing.
    for (const char *name : {"push_checkpoint", "undo", "redo"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        probe.check(registered != nullptr, std::string("the registry holds '") + name + "'");
        if (registered == nullptr)
            continue;
        const mmdm::operators::Writes face = registered->declaration.writes;
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(face.history, "the writer's face names the history it writes");
        probe.check(face.document == (std::string(name) != "push_checkpoint"),
                    "the writer writes the edit data unless it is the checkpoint");
    }

    {
        const mmdm::operators::Operator *registered =
            mmdm::operators::Registry::instance().find("instrument_rewrite_the_camera_source");
        const bool there = registered != nullptr;
        probe.check(there, "the temporary edit-writing operator is in the registry by name");
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=instrument_rewrite_the_camera_source document=%s view=%s history=%s\n",
                    yes_no(face.document), yes_no(face.view), yes_no(face.history));
        probe.check(face.document && !face.view && !face.history,
                    "the face was read off the answer's own type: it writes the edit data and nothing else");
    }

    const std::size_t depth_at_start = host.the_session().history().depth();
    const std::size_t cursor_at_start = host.the_session().history().cursor();
    std::printf("step=%d history when=start edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(), depth_at_start, cursor_at_start);

    probe.ask(host, "instrument_rewrite_the_camera_source");
    std::printf("step=%d history when=after-one-call edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().depth() == depth_at_start + 1,
                "a call that is its own outermost scope pushed one cell");
    probe.check(host.the_session().history().history_cell_identity().hex() ==
                    host.the_session().edit().identity().hex(),
                "the cell the cursor now names is the value that call landed");

    Params the_same_value;
    the_same_value["leave_it_alone"] = "on";
    const std::string edit_before_the_same_value = host.the_session().edit().identity().hex();
    probe.ask_with(host, "instrument_rewrite_the_camera_source", the_same_value);
    std::printf("step=%d history when=after-a-value-that-did-not-move edit=%s depth=%zu cursor=%zu\n",
                probe.next_step(), probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().edit().identity().hex() == edit_before_the_same_value,
                "the instrument handed the value back as it was");
    probe.check(host.the_session().history().depth() == depth_at_start + 1,
                "a scope that landed the value it started from is no step");

    {
        mmdm::operators::OperatorDoor::Scope the_script;
        probe.ask(host, "instrument_rewrite_the_camera_source");
        probe.ask(host, "instrument_rewrite_the_camera_source");
        const OperatorResult no_step = probe.ask(host, "undo");
        probe.check(no_step.refused, "a script that wrote and has not closed has no step to undo");
        std::printf("step=%d history when=in-the-script edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                    probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                    host.the_session().history().depth(), host.the_session().history().cursor());
        probe.check(host.the_session().history().depth() == depth_at_start + 1,
                    "a script's writes are not steps while it is open");
    }
    std::printf("step=%d history when=after-the-script edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().depth() == depth_at_start + 2, "a script's two writes closed as one step");

    const std::string view_before_the_steps = host.the_session().view().identity().hex();
    const std::string edit_before_the_undo = host.the_session().edit().identity().hex();
    probe.ask(host, "undo");
    std::printf("step=%d history when=undone edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().depth() == depth_at_start + 2,
                "undo moved the cursor and not the number of steps");
    probe.check(host.the_session().history().cursor() == cursor_at_start + 1, "undo stepped the cursor back one cell");
    probe.check(host.the_session().edit().identity().hex() != edit_before_the_undo,
                "undo landed the cell the cursor now names");
    probe.check(host.the_session().history().history_cell_identity().hex() ==
                    host.the_session().edit().identity().hex(),
                "after an undo the value and the cell the cursor names are one value");
    probe.check(host.the_session().view().identity().hex() == view_before_the_steps, "undo wrote no view");

    probe.ask(host, "redo");
    std::printf("step=%d history when=redone edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().cursor() == cursor_at_start + 2,
                "redo stepped the cursor forward one cell");
    probe.check(host.the_session().edit().identity().hex() == edit_before_the_undo,
                "redo put back the value the undo took away");
    probe.check(host.the_session().view().identity().hex() == view_before_the_steps, "redo wrote no view");

    const OperatorResult nothing_to_redo = probe.ask(host, "redo");
    probe.check(nothing_to_redo.refused, "redo at the top of the history has nothing to redo");
    std::printf("step=%d history when=after-nothing-to-redo edit=%s depth=%zu cursor=%zu\n", probe.next_step(),
                probe.identity_prefix(host.the_session().edit().identity()).c_str(),
                host.the_session().history().depth(), host.the_session().history().cursor());
    probe.check(host.the_session().history().depth() == depth_at_start + 2,
                "a refused step did not push or move anything");
    probe.check(host.the_session().history().cursor() == cursor_at_start + 2,
                "a refused step left the cursor where it stood");

    probe.say_done("history");
}
