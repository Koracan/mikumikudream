#include "probe_the_ledger.h"

#include "probe.h"

//   The ledger probe: this layer's store account, read once and then asked to keep the cap it already has. The account
//   is compared cell by cell against the store itself, so the reading cannot drift from the thing it names.
void probe_the_ledger(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("ledger", host.the_session());

    mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    const long long held_before = store.held_bytes();
    const long long budget_before = store.budget_bytes;
    const OperatorResult ledger = probe.ask(host, "derived_store");
    std::printf("step=%d ledger-cells held_bytes=%s budget_bytes=%s frames_held=%s evidence_slots=%s\n",
                probe.next_step(), probe.number_cell(ledger.reading.text, "held_bytes").c_str(),
                probe.number_cell(ledger.reading.text, "budget_bytes").c_str(),
                probe.number_cell(ledger.reading.text, "frames_held").c_str(),
                probe.number_cell(ledger.reading.text, "evidence_slots").c_str());
    probe.check(probe.number_cell(ledger.reading.text, "held_bytes") == std::to_string(held_before),
                "the account names the bytes the store holds");
    probe.check(probe.number_cell(ledger.reading.text, "budget_bytes") == std::to_string(budget_before),
                "the account names the cap the store settles to");
    probe.check(probe.number_cell(ledger.reading.text, "frames_held") ==
                    std::to_string(static_cast<long long>(store.frames.size())),
                "the account names the notebook entries the store holds");
    probe.check(store.held_bytes() == held_before, "reading the account filled nothing and dropped nothing");

    Params the_same_cap;
    the_same_cap["bytes"] = std::to_string(budget_before);
    const OperatorResult cap = probe.ask_with(host, "derived_store_budget", the_same_cap);
    probe.check(probe.number_cell(cap.reading.text, "budget_bytes") == std::to_string(budget_before),
                "the cap this call named is the cap the account answers with");
    probe.check(store.held_bytes() == held_before && store.budget_bytes == budget_before,
                "a cap neither filled nor dropped a cell");

    probe.say_done("ledger");
}
