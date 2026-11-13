#include "probe_the_account.h"

#include "probe.h"

namespace {

//   The bone (or morph) name a refusal lists: the assets are the ones this tree tracks, so their names are read out of the
//   refusal instead of being written down here.
std::string the_first_name_listed(const std::string &text, const char *counted) {
    const std::string key = std::string(" ") + counted + ": '";
    const std::size_t at = text.find(key);
    if (at == std::string::npos)
        return std::string();
    const std::size_t from = at + key.size();
    const std::size_t to = text.find('\'', from);
    return to == std::string::npos ? std::string() : text.substr(from, to - from);
}

}

//   The account of one call, read the way the ticket that put it there reads it: a session, a model, one key, and then the
//   cells both layers have to agree on - the step count and the cursor, the value and the cell the cursor names, what the
//   closing checkpoint says it carried, and what the cell itself says it carried. Two more calls answer the other two
//   halves: a call that writes the view alone carries no delta at all, and a call that writes twice carries two.
void probe_the_account(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("account", host.the_session());
    mmdm::operators::OperatorDoor::Scope the_script;

    probe.ask(host, "open_session");
    Params the_model_file;
    the_model_file["path"] = "assets/fixtures/chain-hang.pmx";
    probe.ask_with(host, "add_model", the_model_file);
    Params the_model_label;
    the_model_label["label"] = "add_model";
    const std::string model_checkpoint = probe.ask_with(host, "push_checkpoint", the_model_label).reading.text;
    probe.check(probe.number_cell(model_checkpoint, "deltas") == "1",
                "the checkpoint of one added model carries the one delta that add wrote");

    const std::size_t depth_after_the_model = host.the_session().history().depth();
    probe.ask(host, "instrument_stand_on_the_first_model");
    Params nothing_moved;
    nothing_moved["label"] = "nothing-moved";
    const std::string view_checkpoint = probe.ask_with(host, "push_checkpoint", nothing_moved).reading.text;
    std::printf("step=%d account when=a-view-only-call depth_before=%zu depth_after=%zu deltas=%s checkpoint=%s\n",
                probe.next_step(), depth_after_the_model, host.the_session().history().depth(),
                probe.number_cell(view_checkpoint, "deltas").c_str(),
                yes_no(probe.truth_cell(view_checkpoint, "checkpoint")));
    probe.check(host.the_session().history().depth() == depth_after_the_model &&
                    probe.number_cell(view_checkpoint, "deltas") == "0" &&
                    !probe.truth_cell(view_checkpoint, "checkpoint"),
                "a call that writes the view alone notes no delta and pushes no step");

    Params no_such_bone;
    no_such_bone["bone"] = "no-such-bone";
    no_such_bone["frame"] = "10";
    no_such_bone["translation"] = "0,0,0";
    const OperatorResult refused = probe.ask_with(host, "motion_set_key", no_such_bone);
    const std::string bone = the_first_name_listed(refused.refusal, "bones");
    probe.check(!bone.empty(), "the refusal of a bone name lists the bones this model carries");

    Params the_key;
    the_key["bone"] = bone;
    the_key["frame"] = "10";
    the_key["translation"] = "1,2,3";
    the_key["rotation"] = "0,0,0,1";
    probe.ask_with(host, "motion_set_key", the_key);
    Params the_key_label;
    the_key_label["label"] = "motion_set_key";
    const std::string key_checkpoint = probe.ask_with(host, "push_checkpoint", the_key_label).reading.text;
    std::printf("step=%d account when=motion_set_key checkpoint=%s\n", probe.next_step(), key_checkpoint.c_str());
    probe.check(probe.number_cell(key_checkpoint, "deltas") == "1",
                "the checkpoint of one bone key carries the one delta that key wrote");

    std::printf("step=%d account when=the-cell entry=%s\n", probe.next_step(),
                host.the_session().history().top_serialized().c_str());

    const std::string state = probe.ask(host, "state").reading.text;
    std::printf("step=%d account when=state undo_depth=%s undo_cursor=%s edit_identity=%s history_cell=%s\n",
                probe.next_step(), probe.number_cell(state, "undo_depth").c_str(),
                probe.number_cell(state, "undo_cursor").c_str(), probe.text_cell(state, "edit_identity").c_str(),
                probe.text_cell(state, "history_cell_identity").c_str());
    probe.check(probe.text_cell(state, "edit_identity") == probe.text_cell(state, "history_cell_identity"),
                "the value this scope landed is the cell the checkpoint appended");

    const OperatorResult undone = probe.ask(host, "undo");
    std::printf("step=%d account when=undone label=%s deltas=%s\n", probe.next_step(),
                probe.text_cell(undone.reading.text, "label").c_str(),
                probe.number_cell(undone.reading.text, "deltas").c_str());
    probe.check(probe.text_cell(undone.reading.text, "label") == "motion_set_key" &&
                    probe.number_cell(undone.reading.text, "deltas") == "1",
                "the step an undo takes back names the call and the one delta it carried");

    //   Two writes in one call: the morph key a call takes away is the key's own delta and the action's (a track the last
    //   key leaves empty leaves the action with it), so the step this scope appends carries two.
    Params no_such_morph;
    no_such_morph["morph"] = "no-such-morph";
    no_such_morph["frame"] = "20";
    no_such_morph["weight"] = "0.5";
    const std::string morphs_listed = probe.ask_with(host, "motion_set_morph_key", no_such_morph).refusal;
    const std::string morph = the_first_name_listed(morphs_listed, "morph(s)");
    probe.check(!morph.empty(), "the refusal of a morph name lists the morphs this model carries");

    Params the_morph_key;
    the_morph_key["morph"] = morph;
    the_morph_key["frame"] = "20";
    the_morph_key["weight"] = "0.5";
    probe.ask_with(host, "motion_set_morph_key", the_morph_key);
    Params the_morph_label;
    the_morph_label["label"] = "motion_set_morph_key";
    const std::string morph_checkpoint = probe.ask_with(host, "push_checkpoint", the_morph_label).reading.text;
    probe.check(probe.number_cell(morph_checkpoint, "deltas") == "1",
                "the checkpoint of one morph key carries the one delta that key wrote");

    Params the_selection;
    the_selection["row"] = mmdm::session::RowIdentity{mmdm::session::RowKind::Morph, 0, std::string(), 0}.text();
    the_selection["frame"] = "20";
    probe.ask_with(host, "select_key", the_selection);
    const mmdm::MotionValue *before_the_delete = host.the_session().edit().motion_of(0);
    const std::size_t tracks_before = before_the_delete == nullptr ? 0 : before_the_delete->morph_tracks().size();
    probe.ask(host, "delete_key");
    const mmdm::MotionValue *after_the_delete = host.the_session().edit().motion_of(0);
    const std::size_t tracks_after = after_the_delete == nullptr ? 0 : after_the_delete->morph_tracks().size();
    Params the_delete_label;
    the_delete_label["label"] = "delete_key";
    const std::string delete_checkpoint = probe.ask_with(host, "push_checkpoint", the_delete_label).reading.text;
    std::printf("step=%d account when=two-writes checkpoint=%s entry=%s\n", probe.next_step(),
                delete_checkpoint.c_str(), host.the_session().history().top_serialized().c_str());
    probe.check(probe.number_cell(delete_checkpoint, "deltas") == "2",
                "one call that takes a key and its emptied track away carries two deltas");

    //   The second delta is not a bookkeeping entry: the track the last key left empty leaves the action, so the motion
    //   this scene holds carries one morph track before the call and none after it.
    std::printf("step=%d account when=after-the-delete morph_tracks=%zu->%zu\n", probe.next_step(), tracks_before,
                tracks_after);
    probe.check(tracks_before == 1 && tracks_after == 0,
                "the track the last key left empty left the action, which is the second write of that call");

    probe.say_done("account");
}
