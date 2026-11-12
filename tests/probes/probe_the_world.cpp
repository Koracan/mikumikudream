#include "probe_the_world.h"

#include "probe.h"

namespace {

//   One cell of the store account's dropped object: the same names are read twice in that text, so the search starts
//   after the marker only the second copy carries.
long long the_dropped_cell(const Probe &probe, const std::string &text, const char *name) {
    const std::size_t at = text.find("\"dropped\":{");
    if (at == std::string::npos)
        return -1;
    const std::string cell = probe.number_cell(text.substr(at), name);
    return cell == "-" ? -1 : std::stoll(cell);
}

}

//   The world probe: a session with one model standing on a timeline that reaches the frames this probe moves to, the
//   world brought to a frame, its account read, a frame behind the world reached from a snapshot, a cap that may not
//   take the world away, the reset the old front end allowed only in the real-time preview, the world built again after
//   it, the same frame reached twice, and one relative step of the cursor. The seven cells are read out of
//   world_diagnostics' own text: the account is the answer, and this probe keeps no second copy of it. Nothing here is
//   emptied first: no other probe moves a frame, so the build count this probe reads a difference from is the one its
//   own moves make.
void probe_the_world(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("world", host.the_session());

    struct Face {
        const char *name;
        bool view;
    };
    for (const Face &one : {Face{"world_diagnostics", false}, Face{"reset_physics", false}, Face{"set_frame", true},
                            Face{"step_frame", true}}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(one.name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", one.name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && !face.document && face.view == one.view && !face.history,
                    std::string("the face of '") + one.name + "' writes " +
                        (one.view ? "the view and nothing else" : "none of the three values"));
    }

    //   The build count everything below is read as a difference against: one, because the first move in the scope
    //   built the world once, and the calls after the scope close are read against the same number.
    long long builds_after_the_first = 0;
    {
        mmdm::operators::OperatorDoor::Scope the_script;

        //   A new project stands with its end on its start frame, so frame 10 is outside its timeline and the call is
        //   refused by name. That refusal is why this probe opens a session whose end it names, and it is read here so
        //   the step is the product's own sentence and not a reason written down in the instrument.
        probe.ask(host, "new_project");
        Params a_frame_a_new_project_cannot_reach;
        a_frame_a_new_project_cannot_reach["frame"] = "10";
        const OperatorResult past_the_end_of_a_new_project =
            probe.ask_with(host, "set_frame", a_frame_a_new_project_cannot_reach);
        std::printf("step=%d world when=a-new-project-at-frame-10 refused=%s says-it-not-in-the-segment=%s\n",
                    probe.next_step(), yes_no(past_the_end_of_a_new_project.refused),
                    yes_no(past_the_end_of_a_new_project.refusal.find("is not in [start, end] = [0, 0]") !=
                           std::string::npos));
        probe.check(past_the_end_of_a_new_project.refused &&
                        past_the_end_of_a_new_project.refusal.find("is not in [start, end] = [0, 0]") !=
                            std::string::npos,
                    "a new project's timeline ends on its start frame: set_frame(10) is refused by name, so the session"
                    " this probe moves opens with an end it names");

        //   A session whose end reaches the frames this probe moves to, and one model: the world is what the model's
        //   rigid bodies make of this frame's pose.
        Params the_session;
        the_session["start"] = "0";
        the_session["end"] = "30";
        probe.ask_with(host, "open_session", the_session);
        Params the_character_file;
        the_character_file["path"] = "assets/fixtures/chain-hang.pmx";
        probe.ask_with(host, "add_model", the_character_file);
        probe.check(host.the_session().edit().models() == 1, "the session this probe moves holds the one model it added");

        const std::string before = probe.ask(host, "world_diagnostics").reading.text;
        const long long builds_before = the_count_cell(probe, before, "world_builds");
        std::printf("step=%d world when=before-any-move world_builds=%lld steps=%lld substeps=%lld hit=%s\n",
                    probe.next_step(), builds_before, the_count_cell(probe, before, "steps"),
                    the_count_cell(probe, before, "substeps"), yes_no(probe.truth_cell(before, "hit")));
        probe.check(builds_before == 0 && the_count_cell(probe, before, "steps") == 0,
                    "a session nobody moved holds no world: no build and no step");
        //   The two refusals reset_physics can answer, read where each of them is the one that fires: the preview gate
        //   in the export preview (below), and the empty store in the real-time preview, where the call is allowed to
        //   do the work. The preview is put back where it stood so the rest of this phase is read under the export rule.
        Params the_real_time;
        the_real_time["name"] = mmdm::session::kPreviewRealTime;
        probe.ask_with(host, "set_preview", the_real_time);
        const OperatorResult refused_reset = probe.ask(host, "reset_physics");
        std::printf("step=%d world when=reset-without-a-world refused=%s says-there-is-nothing-to-reseed=%s\n",
                    probe.next_step(), yes_no(refused_reset.refused),
                    yes_no(refused_reset.refusal.find("nothing to reseed") != std::string::npos));
        probe.check(refused_reset.refused && refused_reset.refusal.find("nothing to reseed") != std::string::npos,
                    "in the real-time preview a store that holds no world has nothing to reseed: refused by name");
        Params the_export;
        the_export["name"] = mmdm::session::kPreviewExport;
        probe.ask_with(host, "set_preview", the_export);

        Params the_first_frame;
        the_first_frame["frame"] = "10";
        probe.ask_with(host, "set_frame", the_first_frame);
        const std::string after_the_first = probe.ask(host, "world_diagnostics").reading.text;
        builds_after_the_first = the_count_cell(probe, after_the_first, "world_builds");
        const long long steps_after_the_first = the_count_cell(probe, after_the_first, "steps");
        std::printf("step=%d world when=after-the-first-move world_builds=%lld steps=%lld substeps=%lld hit=%s\n",
                    probe.next_step(), builds_after_the_first, steps_after_the_first,
                    the_count_cell(probe, after_the_first, "substeps"), yes_no(probe.truth_cell(after_the_first, "hit")));
        probe.check(host.the_session().view().cursor() == 10, "set_frame put the cursor on the frame it named");
        probe.check(builds_after_the_first == builds_before + 1,
                    "the first move built the world once: world_builds grew by one");
        probe.check(steps_after_the_first > 0 && the_count_cell(probe, after_the_first, "substeps") > 0,
                    "the world walked that segment and took substeps under it");

        //   The reset the old front end allowed only in the real-time preview: this session is in the export preview,
        //   where every read that needs the world replays it from the start frame, so there is no history to reseed.
        const OperatorResult refused_in_export = probe.ask(host, "reset_physics");
        std::printf("step=%d world when=reset-in-the-export-preview refused=%s names-the-preview=%s names-the-other=%s\n",
                    probe.next_step(), yes_no(refused_in_export.refused),
                    yes_no(refused_in_export.refusal.find("'export'") != std::string::npos),
                    yes_no(refused_in_export.refusal.find("'real-time'") != std::string::npos));
        probe.check(refused_in_export.refused &&
                        refused_in_export.refusal.find("'export'") != std::string::npos &&
                        refused_in_export.refusal.find("'real-time'") != std::string::npos,
                    "in the export preview reset_physics is refused by name, and the refusal names both previews");

        //   A frame behind the world: the snapshot ring puts the world back on the newest one before it and the frames
        //   in between are walked again, this one included.
        Params a_frame_behind;
        a_frame_behind["frame"] = "5";
        probe.ask_with(host, "set_frame", a_frame_behind);
        const std::string after_the_rewind = probe.ask(host, "world_diagnostics").reading.text;
        std::printf("step=%d world when=a-frame-behind snapshot_restores=%lld replayed_frames=%lld substeps=%lld"
                    " world_builds=%lld cursor=%d\n",
                    probe.next_step(), the_count_cell(probe, after_the_rewind, "snapshot_restores"),
                    the_count_cell(probe, after_the_rewind, "replayed_frames"),
                    the_count_cell(probe, after_the_rewind, "substeps"),
                    the_count_cell(probe, after_the_rewind, "world_builds"), host.the_session().view().cursor());
        probe.check(the_count_cell(probe, after_the_rewind, "snapshot_restores") == 1,
                    "a frame behind the world was reached from a snapshot: the ring put it back once");
        probe.check(the_count_cell(probe, after_the_rewind, "replayed_frames") == 5,
                    "the frames between that snapshot and the target were walked again, the target included");
        probe.check(the_count_cell(probe, after_the_rewind, "world_builds") == builds_after_the_first,
                    "the snapshot answered the rewind: the world was not built again");
        probe.check(host.the_session().view().cursor() == 5, "the rewind put the cursor on the frame it named");

        //   The counter-proof, forged from outside: a frame the timeline does not reach is refused by name and the
        //   cursor stays where it stood.
        Params a_frame_past_the_end;
        a_frame_past_the_end["frame"] = "9999";
        const OperatorResult refused = probe.ask_with(host, "set_frame", a_frame_past_the_end);
        probe.check(refused.refused && host.the_session().view().cursor() == 5,
                    "a frame past the timeline's end is refused by name and moves no cursor");
        std::printf("step=%d world when=refused-a-frame-past-the-end refused=%s says-it-is-not-in-the-segment=%s\n",
                    probe.next_step(), yes_no(refused.refused),
                    yes_no(refused.refusal.find("is not in [start, end]") != std::string::npos));
    }

    //   A cap does not take the world away. These calls stand outside the scope above, so each one settles the store at
    //   its own close: with the cap at one byte everything the table names is dropped, and the world's row stands where
    //   it stood, counted as dropped no time at all. It is read while the export rule holds, because that is the rule
    //   that keeps a snapshot ring for the world to hold bytes in.
    const OperatorResult the_account_before_the_cap = probe.ask(host, "derived_store");
    const long long the_world_bytes = the_count_cell(probe, the_account_before_the_cap.reading.text, "world");
    Params a_tiny_cap;
    a_tiny_cap["bytes"] = "1";
    probe.ask_with(host, "derived_store_budget", a_tiny_cap);
    const std::string the_settled_account = probe.ask(host, "derived_store").reading.text;
    std::printf("step=%d world when=a-cap-of-one-byte world=%lld world_before=%lld dropped_world=%lld"
                " dropped_row_model=%lld held_bytes=%s budget_bytes=%s\n",
                probe.next_step(), the_count_cell(probe, the_settled_account, "world"), the_world_bytes,
                the_dropped_cell(probe, the_settled_account, "world"),
                the_dropped_cell(probe, the_settled_account, "row_model"),
                probe.number_cell(the_settled_account, "held_bytes").c_str(),
                probe.number_cell(the_settled_account, "budget_bytes").c_str());
    probe.check(the_world_bytes > 0, "the store's account carries a world row, and this world holds bytes");
    probe.check(the_count_cell(probe, the_settled_account, "world") == the_world_bytes,
                "a cap of one byte drops nothing of the world: its row stands where it stood");
    probe.check(the_dropped_cell(probe, the_settled_account, "world") == 0,
                "the world is counted as dropped no time at all: it is not in the table a cap walks");
    probe.check(the_dropped_cell(probe, the_settled_account, "row_model") > 0,
                "the same settle did drop the cells that table names");
    Params the_default_cap;
    the_default_cap["bytes"] = std::to_string(mmdm::operators::kDefaultDerivedBudgetBytes);
    probe.ask_with(host, "derived_store_budget", the_default_cap);

    //   The same store under the real-time preview: that rule keeps its own history, so the reset is the one the old
    //   front end allowed, and the next move builds the world again.
    Params the_real_time_preview;
    the_real_time_preview["name"] = mmdm::session::kPreviewRealTime;
    probe.ask_with(host, "set_preview", the_real_time_preview);
    probe.check(host.the_session().view().preview() == mmdm::session::kPreviewRealTime,
                "set_preview put the view's preview cell on the real-time one");
    const OperatorResult the_reset = probe.ask(host, "reset_physics");
    std::printf("step=%d world when=reset-in-the-real-time-preview ok=%s refused=%s\n", probe.next_step(),
                yes_no(the_reset.ok), yes_no(the_reset.refused));
    probe.check(the_reset.ok && !the_reset.refused, "in the real-time preview reset_physics throws the world away");
    const std::string after_the_reset = probe.ask(host, "world_diagnostics").reading.text;
    std::printf("step=%d world when=after-the-reset world_builds=%lld steps=%lld substeps=%lld\n",
                probe.next_step(), the_count_cell(probe, after_the_reset, "world_builds"),
                the_count_cell(probe, after_the_reset, "steps"),
                the_count_cell(probe, after_the_reset, "substeps"));
    probe.check(the_count_cell(probe, after_the_reset, "world_builds") == builds_after_the_first,
                "the store holds no world after the reset, and the build count it dropped is the same number");
    probe.check(the_count_cell(probe, after_the_reset, "substeps") == 0,
                "the account of the world that was dropped went with it: no substep of that world stands");

    Params the_next_frame;
    the_next_frame["frame"] = "11";
    probe.ask_with(host, "set_frame", the_next_frame);
    const std::string after_the_rebuild = probe.ask(host, "world_diagnostics").reading.text;
    const long long builds_after_the_rebuild = the_count_cell(probe, after_the_rebuild, "world_builds");
    std::printf("step=%d world when=after-the-second-move world_builds=%lld steps=%lld substeps=%lld hit=%s\n",
                probe.next_step(), builds_after_the_rebuild, the_count_cell(probe, after_the_rebuild, "steps"),
                the_count_cell(probe, after_the_rebuild, "substeps"),
                yes_no(probe.truth_cell(after_the_rebuild, "hit")));
    probe.check(host.the_session().view().cursor() == 11, "set_frame put the cursor on the frame it named");
    probe.check(builds_after_the_rebuild == builds_after_the_first + 1,
                "the move after the reset built the world again: world_builds grew by one more");
    probe.check(the_count_cell(probe, after_the_rebuild, "substeps") > 0,
                "the rebuilt world walked the frame it was built on");

    probe.ask_with(host, "set_frame", the_next_frame);
    const std::string the_same_frame = probe.ask(host, "world_diagnostics").reading.text;
    std::printf("step=%d world when=the-same-frame-again world_builds=%lld steps=%lld substeps=%lld hit=%s\n",
                probe.next_step(), the_count_cell(probe, the_same_frame, "world_builds"),
                the_count_cell(probe, the_same_frame, "steps"),
                the_count_cell(probe, the_same_frame, "substeps"), yes_no(probe.truth_cell(the_same_frame, "hit")));
    probe.check(probe.truth_cell(the_same_frame, "hit"),
                "a frame the world already stands on is a hit: it takes no substep");
    probe.check(the_count_cell(probe, the_same_frame, "substeps") == 0, "a hit takes no substep at all");
    probe.check(the_count_cell(probe, the_same_frame, "world_builds") == builds_after_the_rebuild,
                "a hit builds nothing");

    Params one_frame_on;
    one_frame_on["frames"] = "1";
    probe.ask_with(host, "step_frame", one_frame_on);
    const std::string after_the_step = probe.ask(host, "world_diagnostics").reading.text;
    std::printf("step=%d world when=after-one-step cursor=%d world_builds=%lld steps=%lld substeps=%lld\n",
                probe.next_step(), host.the_session().view().cursor(),
                the_count_cell(probe, after_the_step, "world_builds"),
                the_count_cell(probe, after_the_step, "steps"),
                the_count_cell(probe, after_the_step, "substeps"));
    probe.check(host.the_session().view().cursor() == 12, "step_frame moved the cursor one frame on");
    probe.check(the_count_cell(probe, after_the_step, "world_builds") == builds_after_the_rebuild,
                "one frame on needs no second build");
    probe.check(the_count_cell(probe, after_the_step, "substeps") > 0,
                "one frame on is one frame of the world, so its account took substeps");

    probe.say_done("world");
}
