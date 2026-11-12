#include "probe_the_digest.h"

#include "probe.h"

//   The digest probe: the content digest of the one scope this layer can answer, the two scopes it cannot, and the
//   timeline the document itself carries. The digits are compared against the identity the value was built with, so
//   the reading and the value are one fact and not two.
void probe_the_digest(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("digest", host.the_session());

    Params the_edit_scope;
    the_edit_scope["scope"] = "edit_data";
    const OperatorResult digest = probe.ask_with(host, "digest", the_edit_scope);
    const std::string edit_identity = host.the_session().edit().identity().hex();
    probe.check(probe.text_cell(digest.reading.text, "scope") == "edit_data",
                "the digest answer names the scope this call asked for");
    probe.check(probe.text_cell(digest.reading.text, "value") == edit_identity,
                "the edit-data digest is the identity the value was built with");

    const OperatorResult digest_again = probe.ask_with(host, "digest", the_edit_scope);
    probe.check(probe.text_cell(digest_again.reading.text, "value") == probe.text_cell(digest.reading.text, "value"),
                "the same value digests to the same 64 hex digits");

    Params the_batch_scope;
    the_batch_scope["scope"] = "viewport_batch";
    const OperatorResult no_batch = probe.ask_with(host, "digest", the_batch_scope);
    probe.check(no_batch.refused, "the digest of a batch this layer cannot assemble is refused by name");

    const OperatorResult timeline = probe.ask(host, "timeline");
    std::printf("step=%d timeline-cells start_frame=%s end_frame=%s fps=%s end_pinned=%s camera_keys=%s\n",
                probe.next_step(), probe.number_cell(timeline.reading.text, "start_frame").c_str(),
                probe.number_cell(timeline.reading.text, "end_frame").c_str(),
                probe.number_cell(timeline.reading.text, "fps").c_str(),
                yes_no(probe.truth_cell(timeline.reading.text, "end_pinned")),
                probe.number_cell(timeline.reading.text, "camera_keys").c_str());
    probe.check(probe.number_cell(timeline.reading.text, "start_frame") == "0" &&
                    probe.number_cell(timeline.reading.text, "end_frame") == "0",
                "the timeline of the empty session starts and ends at frame 0");
    probe.check(!probe.truth_cell(timeline.reading.text, "end_pinned"), "the empty session's end is not pinned");
    probe.check(probe.number_cell(timeline.reading.text, "camera_keys") == "0",
                "the empty session's camera track holds no key");

    const OperatorResult content = probe.ask_with(host, "content_digest", the_edit_scope);
    probe.check(probe.text_cell(content.reading.text, "value") == edit_identity,
                "the operator's own face names the same digest as the reading-shaped one");

    probe.say_done("digest");
}
