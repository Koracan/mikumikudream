#include "probe_the_rows.h"

#include "probe.h"

//   The rows probe: the panel's rows, read twice from one host and once more after the store's key is forged from
//   outside. It empties the row-model cell before it starts, so the build count it checks is its own and not a counter
//   an earlier probe left behind.
void probe_the_rows(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("rows", host.the_session());

    mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    store.row_model = mmdm::operators::DerivedStore::RowModelSlot{};

    const OperatorResult rows_first = probe.ask(host, "row_model");
    std::printf("step=%d row-model-cells has_model=%s rows_total=%s camera_rows=%s roots=%s\n", probe.next_step(),
                yes_no(probe.truth_cell(rows_first.reading.text, "has_model")),
                probe.number_cell(rows_first.reading.text, "rows_total").c_str(),
                probe.number_cell(rows_first.reading.text, "camera_rows").c_str(),
                probe.array_cell(rows_first.reading.text, "roots").c_str());
    probe.check(!probe.truth_cell(rows_first.reading.text, "has_model"),
                "the row model of the empty session says it holds no model");
    probe.check(probe.number_cell(rows_first.reading.text, "rows_total") == "1" &&
                    probe.number_cell(rows_first.reading.text, "camera_rows") == "1",
                "the row model of the empty session is the scene's camera lane and nothing else");
    probe.ask(host, "row_model");
    const mmdm::operators::DerivedStore::RowModelSlot &held_rows = store.row_model;
    std::printf("step=%d row-model-builds builds=%lld rows=%zu\n", probe.next_step(), held_rows.builds,
                held_rows.rows.rows.size());
    probe.check(held_rows.builds == 1, "two row model readings spelled the rows once: the store answered the second");

    //   The key, forged from outside: one cell of it moves and the store has to spell the rows again.
    store.row_model.assets = "forged-by-this-run";
    probe.ask(host, "row_model");
    std::printf("step=%d row-model-builds after-forge=%lld\n", probe.next_step(), store.row_model.builds);
    probe.check(store.row_model.builds == 2, "a forged key cell made the store spell the rows again");

    probe.say_done("rows");
}
