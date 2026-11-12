#include "probe_the_view_writes.h"

#include "probe.h"

//   The view writes probe: the ten calls whose answer carries the view and nothing else, on a host of its own. The
//   session it makes carries one model and one camera key, because a bone selection and a key selection need a value
//   that holds them; that value is built here and nothing else about it moves. Every call of the ten moves the view's
//   identity and leaves the edit data and the history a byte as they stood, and the two refusals leave the view as it
//   stood.
void probe_the_view_writes(Probe &probe) {
    mmdm::CameraKeyframe the_camera_key;
    the_camera_key.frame = 5;
    the_camera_key.look_at = mmdm::Vec3{0.0f, 10.0f, 0.0f};
    the_camera_key.distance = -45.0f;
    the_camera_key.fov = 30;
    const std::vector<mmdm::CameraKeyframe> the_camera_keys{the_camera_key};
    const EditData the_value(
        mmdm::PersistentVector<mmdm::ModelValue>(), mmdm::PersistentVector<int>(),
        mmdm::CameraTrackValue("instrument",
                               mmdm::PersistentVector<mmdm::CameraKeyframe>::from_a_sequence(the_camera_keys)),
        mmdm::ProjectValue());
    //   The view this probe starts on is attached and its document is empty: attached, so that the one attach_view
    //   call it makes is the direction that also seats the editor camera, and empty, so that every cell the ten write
    //   is written by one of them and not by the value this run built.
    const View the_standing_view(-1, mmdm::session::Selection(), mmdm::GestureOverride(), mmdm::session::kPreviewExport,
                                 true, mmdm::EditorCamera());
    mmdm::host::SessionHost host{Session(the_value, the_standing_view, EditStack())};
    probe.say_a_new_host("view-writes", host.the_session());

    for (const char *name : {"attach_view", "discard_candidate_pose", "move_view", "play_pause", "select_bone",
                             "select_key", "select_model", "select_row", "set_preview", "switch_panel"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && face.view && !face.document && !face.history,
                    std::string("the face of '") + name +
                        "' writes the view and nothing else (it is read off the answer's own type)");
    }

    const auto the_view_wrote = [&probe, &host](const char *name, const Params &params) {
        const std::string view_before = host.the_session().view().identity().hex();
        const std::string edit_before = host.the_session().edit().identity().hex();
        const std::string history_before = host.the_session().history().history_cell_identity().hex();
        const OperatorResult answer = probe.ask_with(host, name, params);
        const bool the_view_moved = host.the_session().view().identity().hex() != view_before;
        const bool the_edit_stood = host.the_session().edit().identity().hex() == edit_before;
        const bool the_history_stood = host.the_session().history().history_cell_identity().hex() == history_before;
        std::printf("step=%d view-write name=%s ok=%s view_moved=%s edit_same=%s history_same=%s\n", probe.next_step(),
                    name, yes_no(answer.ok), yes_no(the_view_moved), yes_no(the_edit_stood), yes_no(the_history_stood));
        probe.check(answer.ok, std::string("the door ran '") + name + "' and it answered yes");
        probe.check(the_view_moved, std::string("'") + name + "' wrote the view: its identity moved");
        probe.check(the_edit_stood, std::string("'") + name + "' left the edit data alone, byte for byte");
        probe.check(the_history_stood, std::string("'") + name + "' left the history alone, byte for byte");
    };
    const auto the_view_was_held = [&probe, &host](const char *name, const Params &params) {
        const std::string view_before = host.the_session().view().identity().hex();
        const OperatorResult answer = probe.ask_with(host, name, params);
        const bool the_view_stood = host.the_session().view().identity().hex() == view_before;
        std::printf("step=%d view-write name=%s ok=%s refused=%s view_same=%s\n", probe.next_step(), name,
                    yes_no(answer.ok), yes_no(answer.refused), yes_no(the_view_stood));
        probe.check(answer.refused, std::string("'") + name + "' was refused by name");
        probe.check(the_view_stood, std::string("the refusal of '") + name + "' left the view where it stood");
    };

    Params the_model_file;
    the_model_file["path"] = "assets/fixtures/arms-without-ik.pmx";
    const OperatorResult added = probe.ask_with(host, "add_model", the_model_file);
    const std::string model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 0);
    std::printf("step=%d view-writes when=model ok=%s models=%zu identity=%s\n", probe.next_step(), yes_no(added.ok),
                host.the_session().edit().models(), model.c_str());
    probe.check(added.ok && host.the_session().edit().models() == 1,
                "the model whose bones and rows this probe names is in the scene");

    Params the_preview;
    the_preview["name"] = "real-time";
    the_view_wrote("set_preview", the_preview);

    Params the_orbit;
    the_orbit["gesture"] = "orbit";
    the_orbit["dx"] = "12";
    the_orbit["dy"] = "-6";
    the_view_wrote("move_view", the_orbit);
    probe.check(host.the_session().view().candidate().camera_at() != nullptr,
                "the attached gesture is held as a candidate framing on the scene camera");

    the_view_wrote("discard_candidate_pose", Params());
    probe.check(host.the_session().view().candidate().camera_at() == nullptr, "the candidate the orbit held is gone");

    //   The one attach_view call this probe makes goes the other way: attached to detached, which also seats the editor
    //   camera on the framing the scene camera had.
    the_view_wrote("attach_view", Params());
    probe.check(!host.the_session().view().attached() && host.the_session().view().editor_camera().active,
                "the detach let the view go and seated the editor camera on that framing");

    the_view_wrote("play_pause", Params());
    probe.check(host.the_session().view().playing(), "the playback cell the call wrote is the one this run reads");

    Params the_bone;
    the_bone["index"] = "0";
    the_bone["model"] = model;
    the_view_wrote("select_bone", the_bone);
    probe.check(host.the_session().view().selection().main_bone() == 0,
                "the bone the call named is the main selection");

    Params the_stranger = the_bone;
    the_stranger["index"] = "9999";
    the_view_was_held("select_bone", the_stranger);

    Params the_row;
    the_row["row"] = "bone:1";
    the_row["mode"] = "replace";
    the_view_wrote("select_row", the_row);
    probe.check(host.the_session().view().selection().main_bone() == 1,
                "the bone row the call named is the main selection");

    the_view_wrote("select_model", Params());
    probe.check(host.the_session().view().selection().empty(),
                "the model row cleared every mark of the selection and kept the model");

    Params the_key;
    the_key["row"] = "camera:0";
    the_key["frame"] = "5";
    the_view_wrote("select_key", the_key);
    std::printf(
        "step=%d view-writes when=key cursor=%d selected_key=%s/%d\n", probe.next_step(),
        static_cast<int>(host.the_session().view().cursor()),
        host.the_session().view().selection().key.present ? host.the_session().view().selection().key.row.c_str() : "-",
        static_cast<int>(host.the_session().view().selection().key.frame));
    probe.check(host.the_session().view().selection().key.present &&
                    host.the_session().view().selection().key.row == "camera:0" &&
                    host.the_session().view().selection().key.frame == 5,
                "the key the row holds at that frame is the selected key");
    probe.check(host.the_session().view().cursor() == 5, "the cursor stands on the frame that key stands on");

    Params the_panel;
    the_panel["panel"] = "viewport";
    the_panel["on"] = "off";
    const std::string panels_before = mmdm::session::the_view_flags_text(host.the_session().view().panels());
    the_view_wrote("switch_panel", the_panel);
    const std::string panels_after = mmdm::session::the_view_flags_text(host.the_session().view().panels());
    std::printf("step=%d view-writes when=panel-closed before=%s after=%s\n", probe.next_step(), panels_before.c_str(),
                panels_after.c_str());
    probe.check(!host.the_session().view().panels().viewport && panels_before != panels_after,
                "switch_panel off hid the viewport panel and the cells say so");

    the_panel["on"] = "on";
    const std::string panels_reopened_from = mmdm::session::the_view_flags_text(host.the_session().view().panels());
    the_view_wrote("switch_panel", the_panel);
    const std::string panels_reopened_to = mmdm::session::the_view_flags_text(host.the_session().view().panels());
    std::printf("step=%d view-writes when=panel-opened before=%s after=%s\n", probe.next_step(),
                panels_reopened_from.c_str(), panels_reopened_to.c_str());
    probe.check(host.the_session().view().panels().viewport, "switch_panel on showed the viewport panel again");

    Params no_such_panel;
    no_such_panel["panel"] = "no-such-panel";
    no_such_panel["on"] = "on";
    the_view_was_held("switch_panel", no_such_panel);

    probe.say_done("view-writes");
}
