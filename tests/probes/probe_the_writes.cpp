#include "probe_the_writes.h"

#include "probe.h"

//   The writes probe: what one landing does to the three cells, and what the close of an outermost scope does to the
//   store. It empties every cell a cap may drop before it measures the cap, so the only cells above the cap are the two
//   notebook entries it notes and the close is what drops them.
void probe_the_writes(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("writes", host.the_session());

    {
        const mmdm::operators::Operator *registered =
            mmdm::operators::Registry::instance().find("instrument_move_the_cursor");
        const bool there = registered != nullptr;
        probe.check(there, "the temporary operator is in the registry by name");
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=instrument_move_the_cursor document=%s view=%s history=%s\n", yes_no(face.document),
                    yes_no(face.view), yes_no(face.history));
        probe.check(face.view && !face.document && !face.history,
                    "the face was read off the answer's own type: it writes the view and nothing else");
    }

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        const OperatorResult appearance_before = probe.ask(host, "appearance");
        const std::string view_before = host.the_session().view().identity().hex();
        const std::string edit_before = host.the_session().edit().identity().hex();
        const std::string history_before = host.the_session().history().history_cell_identity().hex();
        const std::string view_key_before = probe.text_cell(appearance_before.reading.text, "view_key");
        std::printf("step=%d appearance-cells when=before view_key=%s frame=%s\n", probe.next_step(),
                    view_key_before.c_str(), probe.number_cell(appearance_before.reading.text, "frame").c_str());

        probe.ask(host, "evidence");

        std::printf("step=%d landing when=before %s\n", probe.next_step(),
                    probe.identity_cells(host.the_session()).c_str());
        probe.ask(host, "instrument_move_the_cursor");
        std::printf("step=%d landing when=after %s\n", probe.next_step(),
                    probe.identity_cells(host.the_session()).c_str());
        probe.check(host.the_session().view().identity().hex() != view_before,
                    "the landing replaced the view cell it wrote");
        probe.check(host.the_session().edit().identity().hex() == edit_before,
                    "the landing moved the edit data over unwritten");
        probe.check(host.the_session().history().history_cell_identity().hex() == history_before,
                    "the landing moved the history over unwritten");

        const OperatorResult appearance_after = probe.ask(host, "appearance");
        const std::string view_key_after = probe.text_cell(appearance_after.reading.text, "view_key");
        std::printf("step=%d appearance-cells when=after view_key=%s frame=%s\n", probe.next_step(),
                    view_key_after.c_str(), probe.number_cell(appearance_after.reading.text, "frame").c_str());
        probe.check(view_key_after == host.the_session().view().picture_key().hex(),
                    "the second appearance reading answers the view the landing wrote");
        probe.check(view_key_after != view_key_before, "the second appearance reading is not the first one");

        mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
        store.profile = mmdm::operators::DerivedStore::ProfileSlot{};
        store.timeline_end = mmdm::operators::DerivedStore::TimelineEndSlot{};
        store.parsed_graphs.clear();
        store.derived_graphs.clear();
        store.controller_graph = mmdm::operators::DerivedStore::ControllerGraphSlot{};
        store.row_model = mmdm::operators::DerivedStore::RowModelSlot{};
        store.frames.clear();
        store.product_evidence.clear();
        store.rig = mmdm::operators::DerivedStore::RigSlot{};
        const long long the_budget = store.held_bytes();
        store.budget_bytes = the_budget;
        store.frames[0] = mmdm::values::TimelineFrameState{};
        store.frames[1] = mmdm::values::TimelineFrameState{};
        probe.say_store("before");
        probe.check(store.held_bytes() > store.budget_bytes,
                    "the store holds more than its budget before the scope closes");
        probe.check(store.frames.size() == 2, "the store's notebook holds the two entries this run noted");
    }

    probe.say_store("after");
    {
        const mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
        probe.check(store.frames.empty(), "the outermost close dropped the notebook entries");
        probe.check(store.held_bytes() <= store.budget_bytes, "the outermost close settled the store to its budget");
    }

    //   The cap this probe measured is put back before it leaves: the cap is one cell of the store every probe after
    //   this one reads through, and a cap of whatever this run happened to hold would drop their cells at their own
    //   scope closes.
    mmdm::operators::the_derived_store().budget_bytes = mmdm::operators::kDefaultDerivedBudgetBytes;
    probe.check(mmdm::operators::the_derived_store().budget_bytes == mmdm::operators::kDefaultDerivedBudgetBytes,
                "the cap this probe measured is put back to the default one");

    probe.say_done("writes");
}
