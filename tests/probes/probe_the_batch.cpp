#include "probe_the_batch.h"

#include "operators_next/viewport_scene.h"
#include "probe.h"

namespace {

//   The pixel pair every road is read at: the pair the view carries, and the pair the assembly sizes its camera by.
constexpr int kThePixels = 64;

//   One batch read where it is made: the name it carries and the digest of the bytes it hands over. That digest is the
//   cell the session's upload account prints as upload_batch_sha256 (one function, one batch), so this reading and that
//   cell are the same fact.
struct Batch {
    std::string identity;
    std::string sha256;
};

Batch assemble_the_standing_frame(Probe &probe, mmdm::host::SessionHost &host, const char *road) {
    mmdm::session::SessionSceneRequest request;
    request.width = kThePixels;
    request.height = kThePixels;
    const mmdm::session::ViewportScene scene =
        mmdm::session::assemble_viewport_scene(request, host.the_session().edit(), host.the_session().view());
    Batch batch;
    batch.identity = scene.identity;
    batch.sha256 = mmdm::session::viewport_scene_digest(scene);
    std::printf("step=%d batch road=%s frame=%d identity=%s upload_batch_sha256=%s ok=%s\n", probe.next_step(), road,
                scene.frame, batch.identity.c_str(), batch.sha256.c_str(), yes_no(scene.ok));
    probe.check(scene.ok, std::string("the road '") + road + "' assembled a batch at the frame the session stands on");
    return batch;
}

//   One move of the frame cursor through the door a script drives the session by, so the world is brought to the frame
//   the way a script's own call brings it: a probe that moved the view by hand would prove nothing about the road.
bool move_to(mmdm::host::SessionHost &host, int frame) {
    Params the_frame;
    the_frame["frame"] = std::to_string(frame);
    OperatorResult answer;
    return host.call("set_frame", the_frame, answer) == CallStatus::Ran && answer.ok;
}

}

//   The batch probe: one value, one view, one frame and one pixel pair, reached by three roads a machine can take - the
//   session jumps straight to the frame, it walks the frames before it and comes back, and its world is thrown away and
//   built again on the way. The name the batch carries and the bytes it hands over are read after each road, and both
//   have to be the same three times: the name answers "is the window holding this very batch" and the bytes are the
//   batch's own, so neither may hold the number of poses the machine happened to hand out on the way there.
void probe_the_batch(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("batch", host.the_session());

    probe.ask(host, "new_project");
    Params the_session;
    the_session["start"] = "0";
    the_session["end"] = "30";
    probe.ask_with(host, "open_session", the_session);
    Params the_model;
    the_model["path"] = "assets/fixtures/chain-hang.pmx";
    probe.ask_with(host, "add_model", the_model);
    //   A batch is read at a pixel pair, so the probe writes the pair the view carries once, before any road runs: the
    //   three roads then differ in the machine's history and in nothing else.
    Params the_canvas;
    the_canvas["width"] = std::to_string(kThePixels);
    the_canvas["height"] = std::to_string(kThePixels);
    probe.ask_with(host, "instrument_set_the_viewport_pixels", the_canvas);
    const mmdm::session::View the_view = host.the_session().view();
    std::printf("step=%d batch when=the-value-and-the-view models=%zu cursor=%d pixels=%dx%d preview=%s\n",
                probe.next_step(), host.the_session().edit().models(), the_view.cursor(), the_view.gesture().site.width,
                the_view.gesture().site.height, the_view.preview().c_str());
    probe.check(host.the_session().edit().models() == 1 && the_view.gesture().site.width == kThePixels &&
                    the_view.gesture().site.height == kThePixels,
                "the session this probe reads holds the one model it added and carries the pixel pair every road is"
                " read at");

    //   Road A: the session jumps straight to frame 15. The world is built on that frame and takes the one step it
    //   takes there.
    probe.check(move_to(host, 15), "road A put the session on frame 15");
    const Batch direct = assemble_the_standing_frame(probe, host, "direct");

    //   Road B: the session walks back through the frames before it and comes back to 15. The machine hands out one
    //   pose per frame it visits, so this road leaves a very different count behind it than road A did.
    bool walked = true;
    for (int frame = 1; frame <= 14; frame++)
        walked = move_to(host, frame) && walked;
    walked = move_to(host, 15) && walked;
    std::printf("step=%d batch when=walked-back frames=1..14 cursor=%d ok=%s\n", probe.next_step(),
                host.the_session().view().cursor(), yes_no(walked));
    probe.check(walked && host.the_session().view().cursor() == 15,
                "road B walked the session through frames 1 to 14 and came back to frame 15");
    const Batch after_walking_back = assemble_the_standing_frame(probe, host, "after-walking-back");

    //   Road C: the world the store held is thrown away - the reset is a move the real-time preview owns - and the
    //   session returns to the export rule to read the frame again, where the world is built from the start frame on.
    const long long builds_before_the_reset =
        the_count_cell(probe, probe.ask(host, "world_diagnostics").reading.text, "world_builds");
    Params the_real_time;
    the_real_time["name"] = mmdm::session::kPreviewRealTime;
    probe.ask_with(host, "set_preview", the_real_time);
    const OperatorResult reset = probe.ask(host, "reset_physics");
    Params the_export;
    the_export["name"] = mmdm::session::kPreviewExport;
    probe.ask_with(host, "set_preview", the_export);
    probe.check(reset.ok && !reset.refused, "road C threw the world the store held away");
    probe.check(move_to(host, 15), "road C put the session on frame 15 again");
    const long long builds_after_the_rebuild =
        the_count_cell(probe, probe.ask(host, "world_diagnostics").reading.text, "world_builds");
    std::printf("step=%d batch when=the-world-was-built-again world_builds=%lld->%lld preview=%s\n", probe.next_step(),
                builds_before_the_reset, builds_after_the_rebuild, host.the_session().view().preview().c_str());
    probe.check(builds_after_the_rebuild == builds_before_the_reset + 1,
                "road C's world is a world built again: the machine that read frame 15 the third time is not the one"
                " that read it the first two times");
    const Batch after_the_rebuild = assemble_the_standing_frame(probe, host, "after-the-world-was-rebuilt");

    const bool the_same_identity =
        direct.identity == after_walking_back.identity && after_walking_back.identity == after_the_rebuild.identity;
    const bool the_same_bytes =
        direct.sha256 == after_walking_back.sha256 && after_walking_back.sha256 == after_the_rebuild.sha256;
    std::printf("step=%d batch when=the-three-roads-compared same_identity=%s same_upload_batch_sha256=%s\n",
                probe.next_step(), yes_no(the_same_identity), yes_no(the_same_bytes));
    probe.check(!direct.identity.empty() && direct.sha256.size() == 64,
                "the reading is a name and a 64-hex-digit digest, not two empty cells");
    probe.check(the_same_identity,
                "one value, one view, one frame and one pixel pair name the batch the same three times: the name says"
                " where the batch stands, never how many poses the machine handed out on the way there");
    probe.check(the_same_bytes,
                "the same three roads hand over the same bytes: which bytes these are is a question the batch's own"
                " cells answer, not the road that reached them");

    probe.say_done("batch");
}
