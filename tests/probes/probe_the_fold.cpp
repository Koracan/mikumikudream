#include "probe_the_fold.h"

#include "probe.h"

namespace {

//   One fixture's session: one model, the motion that moves it, the canvas of the pair of pictures, and the framing
//   both readings are taken on. The fixtures are two units tall and MMD's default camera sits at a scene ten times that,
//   so the frame is first panned onto the model and then zoomed in on it - the view's own editor camera, which is the
//   one a picture and a pick are laid out by. The pan's two numbers are pixels of that canvas.
void open_the_session(Probe &probe, mmdm::host::SessionHost &host, const char *model_file, const char *motion_file) {
    probe.ask(host, "new_project");
    Params the_session;
    the_session["start"] = "0";
    the_session["end"] = "30";
    probe.ask_with(host, "open_session", the_session);
    Params the_model;
    the_model["path"] = std::string("assets/fixtures/") + model_file;
    probe.ask_with(host, "add_model", the_model);
    Params the_row;
    the_row["row"] = "model:0";
    probe.ask_with(host, "select_row", the_row);
    Params the_motion;
    the_motion["path"] = std::string("assets/fixtures/") + motion_file;
    probe.ask_with(host, "open_motion", the_motion);
    Params the_canvas;
    the_canvas["width"] = "256";
    the_canvas["height"] = "256";
    probe.ask_with(host, "instrument_set_the_viewport_pixels", the_canvas);
    Params the_pan;
    the_pan["gesture"] = "pan";
    the_pan["dx"] = "0";
    the_pan["dy"] = "-96";
    the_pan["height"] = "256";
    probe.ask_with(host, "move_view", the_pan);
    Params the_zoom;
    the_zoom["gesture"] = "zoom";
    the_zoom["steps"] = "7";
    probe.ask_with(host, "move_view", the_zoom);
}

//   The document's own physics cell. A document whose stepper is off holds no world, so nothing settles its frames and
//   every reader of the pose reads the animation pose: that is the pose before the fold, read from the product itself.
void switch_the_physics(Probe &probe, mmdm::host::SessionHost &host, bool on) {
    Params the_switch;
    the_switch["on"] = on ? "on" : "off";
    probe.ask_with(host, "switch_physics", the_switch);
}

void walk_to_the_frame(Probe &probe, mmdm::host::SessionHost &host, int frame) {
    Params the_frame;
    the_frame["frame"] = std::to_string(frame);
    probe.ask_with(host, "set_frame", the_frame);
}

//   The world's own sentence about that walk: how many substeps the frame took and whether the read was a hit. A frame
//   the world settled took substeps; a frame it advanced nothing on took none.
void say_the_world(Probe &probe, mmdm::host::SessionHost &host, const char *when) {
    const std::string text = probe.ask(host, "world_diagnostics").reading.text;
    std::printf("step=%d fold when=%s substeps=%lld hit=%s\n", probe.next_step(), when,
                the_count_cell(probe, text, "substeps"), yes_no(probe.truth_cell(text, "hit")));
}

//   The frame drawn into a file of its own: the answer names the bytes on disk and their sha256, and those two numbers
//   are the reading.
std::string draw_the_frame(Probe &probe, mmdm::host::SessionHost &host, const std::string &path, const char *when) {
    Params the_picture;
    the_picture["output"] = path;
    const OperatorResult drawn = probe.ask_with(host, "render_frame", the_picture);
    const mmdm::operators::OperatorOutput *written = drawn.outputs.empty() ? nullptr : &drawn.outputs.front();
    std::printf("step=%d fold when=%s picture=%s bytes=%lld sha256=%s\n", probe.next_step(), when, path.c_str(),
                written == nullptr ? 0LL : written->bytes, written == nullptr ? "-" : written->sha256.c_str());
    return written == nullptr ? std::string() : written->sha256;
}

//   One pixel's pick, printed as it stands: the pose the reader stands on is the whole of the answer.
OperatorResult pick_the_pixel(Probe &probe, mmdm::host::SessionHost &host, int x, int y, const char *when) {
    Params the_pick;
    the_pick["x"] = std::to_string(x);
    the_pick["y"] = std::to_string(y);
    the_pick["width"] = "256";
    the_pick["height"] = "256";
    the_pick["model"] = "#1";
    const OperatorResult picked = probe.ask_with(host, "pick", the_pick);
    std::printf(
        "step=%d fold when=%s pick x=%d y=%d hit=%s bone=%s bone_name=%s t=%s depth=%s\n", probe.next_step(), when, x,
        y, yes_no(probe.truth_cell(picked.reading.text, "hit")), probe.number_cell(picked.reading.text, "bone").c_str(),
        probe.text_cell(picked.reading.text, "bone_name").c_str(), probe.number_cell(picked.reading.text, "t").c_str(),
        probe.number_cell(picked.reading.text, "depth").c_str());
    return picked;
}

}

//   The fold probe: the rows the world's write-back wrote, folded into the pose every reader of that pose stands on.
//   Each fixture's frame is read twice - once by a document whose stepper is off (no world, so the animation pose) and
//   once by one whose world walked to that frame (so the settled pose) - and the pair of readings is what the fold is
//   worth. chain-hang draws the pair of pictures. Its own markers cannot tell the two poses apart, though: the only two
//   bones a pointer can take hold of are the root and the anchor the chain hangs from, and every bone the world drives
//   is a bone no pointer can take hold of (a read of the pixels of that frame with the fold on and with it off is the
//   same reading there) - so the pick is read on the pendulum, whose pickable tip rides the rod the world drives.
void probe_the_fold(Probe &probe) {
    const std::string chain_picture = "build/tmp/09a3/chain-hang.png";
    const std::string pendulum_picture = "build/tmp/09a3/pendulum.png";
    std::error_code directory_error;
    std::filesystem::create_directories(std::filesystem::path(chain_picture).parent_path(), directory_error);

    std::string the_chain_animation;
    std::string the_chain_settled;
    {
        mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
        probe.say_a_new_host("fold", host.the_session());
        open_the_session(probe, host, "chain-hang.pmx", "chain-hang.vmd");
        switch_the_physics(probe, host, false);
        walk_to_the_frame(probe, host, 15);
        say_the_world(probe, host, "the-chain-before-the-fold");
        the_chain_animation = draw_the_frame(probe, host, chain_picture, "the-chain-before-the-fold");
        switch_the_physics(probe, host, true);
        walk_to_the_frame(probe, host, 15);
        say_the_world(probe, host, "the-chain-after-the-fold");
        the_chain_settled = draw_the_frame(probe, host, chain_picture, "the-chain-after-the-fold");
    }
    std::printf("step=%d fold when=the-two-chain-pictures same=%s\n", probe.next_step(),
                yes_no(the_chain_animation == the_chain_settled));
    probe.check(!the_chain_animation.empty() && !the_chain_settled.empty() && the_chain_animation != the_chain_settled,
                "a chain that hangs is not drawn the same before and after the fold: the frame the world settled "
                "draws other bytes than the frame it did not");

    std::string the_pendulum_animation;
    std::string the_pendulum_settled;
    {
        mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
        mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
        store.rig = mmdm::operators::DerivedStore::RigSlot{};
        store.world = mmdm::operators::DerivedStore::WorldSlot{};
        std::printf("session when=the-pendulum %s\n", probe.identity_cells(host.the_session()).c_str());
        open_the_session(probe, host, "single-joint-pendulum.pmx", "single-joint-pendulum.vmd");
        switch_the_physics(probe, host, false);
        walk_to_the_frame(probe, host, 15);
        say_the_world(probe, host, "the-pendulum-before-the-fold");
        const OperatorResult animated = pick_the_pixel(probe, host, 116, 180, "the-pendulum-before-the-fold");
        the_pendulum_animation = draw_the_frame(probe, host, pendulum_picture, "the-pendulum-before-the-fold");
        switch_the_physics(probe, host, true);
        walk_to_the_frame(probe, host, 15);
        say_the_world(probe, host, "the-pendulum-after-the-fold");
        const OperatorResult settled = pick_the_pixel(probe, host, 116, 180, "the-pendulum-after-the-fold");
        the_pendulum_settled = draw_the_frame(probe, host, pendulum_picture, "the-pendulum-after-the-fold");
        std::printf("step=%d fold when=the-two-pendulum-pictures same=%s\n", probe.next_step(),
                    yes_no(the_pendulum_animation == the_pendulum_settled));
        probe.check(!the_pendulum_animation.empty() && !the_pendulum_settled.empty() &&
                        the_pendulum_animation != the_pendulum_settled,
                    "a pendulum is not drawn the same before and after the fold: the frame the world settled draws "
                    "other bytes than the frame it did not");
        probe.check(animated.reading.text != settled.reading.text,
                    "one pixel of one frame reads two ways: the animation pose leaves it empty, and the pose the world "
                    "settled puts the tip's marker under it");
        probe.check(!probe.truth_cell(animated.reading.text, "hit") && probe.truth_cell(settled.reading.text, "hit") &&
                        probe.text_cell(settled.reading.text, "bone_name") != "-",
                    "the pixel is under no marker before the fold and under the tip's marker after it");

        //   A reading that computes that frame's pose again for another view key leaves the animation pose in the
        //   store. The world still stands on the frame, so the rows it wrote are folded onto the pose again and the
        //   pixel reads the tip once more.
        Params the_real_time;
        the_real_time["name"] = mmdm::session::kPreviewRealTime;
        probe.ask_with(host, "set_preview", the_real_time);
        probe.ask(host, "model_usage");
        Params the_export;
        the_export["name"] = mmdm::session::kPreviewExport;
        probe.ask_with(host, "set_preview", the_export);
        const OperatorResult folded_again = pick_the_pixel(probe, host, 116, 180, "after-a-pose-computed-again");
        probe.check(folded_again.reading.text == settled.reading.text &&
                        folded_again.reading.text != animated.reading.text,
                    "a pose computed again for another view key is folded onto the rows the world wrote once more: "
                    "the same pixel reads the same bone, and not the animation pose's empty answer");

        const std::string the_account = probe.ask(host, "derived_store").reading.text;
        std::printf("step=%d fold when=the-store-account world=%lld held_bytes=%s\n", probe.next_step(),
                    the_count_cell(probe, the_account, "world"), probe.number_cell(the_account, "held_bytes").c_str());
        probe.check(the_count_cell(probe, the_account, "world") > 0,
                    "the store's account carries the world's row, and the rows the write-back wrote are counted in it");
    }

    std::error_code clean_error;
    std::filesystem::remove(std::filesystem::path(chain_picture), clean_error);
    std::filesystem::remove(std::filesystem::path(pendulum_picture), clean_error);
    std::printf("step=%d fold when=cleaned gone=%s\n", probe.next_step(),
                yes_no(!std::filesystem::exists(chain_picture) && !std::filesystem::exists(pendulum_picture)));
    probe.check(!std::filesystem::exists(chain_picture) && !std::filesystem::exists(pendulum_picture),
                "the two pictures this run drew are gone");
    probe.say_done("fold");
}
