#include "probe_the_picture.h"

#include "probe.h"

//   The one view cell the picture probe writes for itself: the pixel pair of the viewport it draws on. The old headless
//   run hands its canvas in on every call (1280x800); the new layer keeps that pair in the view, so the probe puts it
//   there with its own write - the same way it writes the cursor.
AnswerWith<View> the_viewport_pixels_are(const Params &params, const EditData &, const View &view, const EditStack &) {
    AnswerWith<View> answer;
    mmdm::session::GizmoGesture gesture = view.gesture();
    (void)mmdm::operators::param_integer(params, "instrument_set_the_viewport_pixels", "width", &gesture.site.width);
    (void)mmdm::operators::param_integer(params, "instrument_set_the_viewport_pixels", "height", &gesture.site.height);
    answer.view() = mmdm::session::write_the_gesture(view, gesture);
    return answer;
}

void register_the_picture_doors() {
    mmdm::operators::Operator set_the_canvas{"instrument_set_the_viewport_pixels",
                                             mmdm::operators::OperatorVisibility::Internal};
    set_the_canvas.set_the_implementation(the_viewport_pixels_are);
    set_the_canvas.summary = "the instrument's own write of the view: the pixel pair of the viewport a picture is"
                             " drawn on";
    set_the_canvas.params = {mmdm::operators::OperatorParam{"width", true, "the viewport's width in pixels", "",
                                                            mmdm::operators::ParamType::Integer, false},
                             mmdm::operators::OperatorParam{"height", true, "the viewport's height in pixels", "",
                                                            mmdm::operators::ParamType::Integer, false}};
    mmdm::operators::add_operator(set_the_canvas);
}

//   The picture probe: the three calls that answer for the picture - what one viewport pixel has under it, the frame
//   drawn into a file, and the four display switches that say what a frame looks like - on a host of its own. The
//   session it makes holds one model and a timeline that reaches frame 30, because a picture is drawn on a frame the
//   session can stand on. The reading and the file write no cell of the three values, and the same frame draws the same
//   bytes twice, which is what makes the picture the value's and not the clock's; the switches write the view and
//   nothing else.
void probe_the_picture(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("picture", host.the_session());

    struct Face {
        const char *name;
        bool view;
    };
    for (const Face &one : {Face{"pick", false}, Face{"render_frame", false}, Face{"render_display", true}}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(one.name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", one.name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && !face.document && face.view == one.view && !face.history,
                    std::string("the face of '") + one.name +
                        (one.view ? "' writes the view and nothing else" : "' writes none of the three values") +
                        " (it is read off the answer's own type)");
    }

    probe.ask(host, "new_project");
    Params the_session;
    the_session["start"] = "0";
    the_session["end"] = "30";
    probe.ask_with(host, "open_session", the_session);
    Params the_character_file;
    the_character_file["path"] = "assets/fixtures/chain-hang.pmx";
    probe.ask_with(host, "add_model", the_character_file);
    Params the_frame;
    the_frame["frame"] = "15";
    probe.ask_with(host, "set_frame", the_frame);
    //   A picture is drawn at the size of the viewport the view carries, so the probe puts the pair there first: the
    //   same cell a window writes when the pointer reports it.
    Params the_canvas;
    the_canvas["width"] = "64";
    the_canvas["height"] = "64";
    probe.ask_with(host, "instrument_set_the_viewport_pixels", the_canvas);
    probe.check(host.the_session().edit().models() == 1 && host.the_session().view().cursor() == 15 &&
                    host.the_session().view().gesture().site.width == 64 &&
                    host.the_session().view().gesture().site.height == 64,
                "the session this probe draws holds the one model it added, stands on frame 15, and carries the 64x64"
                " viewport it was told about");

    const std::string view_before = host.the_session().view().identity().hex();
    const std::string edit_before = host.the_session().edit().identity().hex();
    const std::string history_before = host.the_session().history().history_cell_identity().hex();
    const std::string model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 0);

    const std::string picture_path = "build/tmp/06b/picture.png";
    std::error_code directory_error;
    std::filesystem::create_directories(std::filesystem::path(picture_path).parent_path(), directory_error);

    //   The same call twice, on the same frame: the answer names the file and its bytes, and the second draw has to
    //   give back the very same bytes. Nothing between the two draws moves the value.
    const auto draw = [&probe, &host, &picture_path](const char *when) {
        Params the_picture;
        the_picture["output"] = picture_path;
        the_picture["device"] = "cpu";
        const OperatorResult drawn = probe.ask_with(host, "render_frame", the_picture);
        const mmdm::operators::OperatorOutput *written = drawn.outputs.empty() ? nullptr : &drawn.outputs.front();
        std::printf("step=%d picture when=%s path=%s bytes=%lld sha256=%s\n", probe.next_step(), when,
                    written == nullptr ? "-" : written->path.c_str(), written == nullptr ? 0LL : written->bytes,
                    written == nullptr ? "-" : written->sha256.c_str());
        probe.check(written != nullptr && written->path == picture_path && written->bytes > 0 &&
                        !written->sha256.empty(),
                    std::string("the picture drawn ") + when +
                        " is on disk and the answer carries its path, its bytes and its sha256");
        return written == nullptr ? std::string() : written->sha256;
    };
    const std::string drawn_once = draw("once");
    const std::string drawn_again = draw("again-on-the-same-frame");

    std::uintmax_t on_disk = 0;
    std::error_code size_error;
    on_disk = std::filesystem::file_size(std::filesystem::path(picture_path), size_error);
    std::printf("step=%d picture when=the-two-draws-compared same=%s bytes_on_disk=%llu\n", probe.next_step(),
                yes_no(!drawn_once.empty() && drawn_once == drawn_again), static_cast<unsigned long long>(on_disk));
    probe.check(!drawn_once.empty() && drawn_once == drawn_again,
                "the same frame draws the same bytes: the picture is a function of the value, not of the clock");

    //   Two pixels of that same 64x64 frame: the middle of it, and a corner of it. What is under each is the answer's
    //   own reading and is printed as it comes; the corner of a frame drawn at this size holds no marker.
    const auto pick_the_pixel = [&probe, &host, &model](const char *where, int x, int y) {
        Params the_pick;
        the_pick["x"] = std::to_string(x);
        the_pick["y"] = std::to_string(y);
        the_pick["width"] = "64";
        the_pick["height"] = "64";
        the_pick["model"] = model;
        const OperatorResult picked = probe.ask_with(host, "pick", the_pick);
        const std::string &text = picked.reading.text;
        std::printf("step=%d pick when=%s hit=%s handle=%s shape=%s bone=%s bone_name=%s controller=%s depth=%s"
                    " t=%s candidates=%s hits=%s\n",
                    probe.next_step(), where, yes_no(probe.truth_cell(text, "hit")),
                    probe.text_cell(text, "handle").c_str(), probe.text_cell(text, "shape").c_str(),
                    probe.number_cell(text, "bone").c_str(), probe.text_cell(text, "bone_name").c_str(),
                    probe.text_cell(text, "controller").c_str(), probe.number_cell(text, "depth").c_str(),
                    probe.number_cell(text, "t").c_str(), probe.number_cell(text, "candidates").c_str(),
                    probe.number_cell(text, "hits").c_str());
        return picked;
    };
    const OperatorResult the_middle = pick_the_pixel("the-middle", 32, 32);
    probe.check(!the_middle.refused,
                "the middle of the frame is answered as a reading: what is under it is the answer's own sentence");

    // The chain this fixture hangs is driven from its own fixed root, and a bone the physics drives is not a marker: the
    // two bones a pointer can take hold hang below the middle of the frame, so the pixel their markers do cover is asked
    // about as well - a pick that never hits would prove nothing about the hit side.
    const OperatorResult the_hanging = pick_the_pixel("the-hanging-bone", 32, 56);
    probe.check(probe.truth_cell(the_hanging.reading.text, "hit") && !the_hanging.refused,
                "the pixel the hanging bone's marker covers is a hit, and the answer names the bone it belongs to");

    const OperatorResult the_corner = pick_the_pixel("the-corner", 1, 1);
    probe.check(!probe.truth_cell(the_corner.reading.text, "hit") && !the_corner.refused,
                "the corner of that frame is under no marker, and the pick says so without failing");

    std::printf("step=%d picture when=after-the-readings-and-the-file %s\n", probe.next_step(),
                probe.identity_cells(host.the_session()).c_str());
    probe.check(host.the_session().edit().identity().hex() == edit_before,
                "the pick and the picture left the edit data alone, byte for byte");
    probe.check(host.the_session().view().identity().hex() == view_before,
                "the pick and the picture left the view alone, byte for byte (a pick moves no selection)");
    probe.check(host.the_session().history().history_cell_identity().hex() == history_before,
                "the pick and the picture left the history alone, byte for byte");

    //   The four display switches: one cell of the view, read before and after the one call that writes it. The line
    //   before is the cell itself (this layer has no reading that prints the four), the line after is the same cell plus
    //   what the answer says it wrote - and the two agree.
    const auto say_the_switches = [&probe, &host](const char *when, const std::string &answer_text) {
        const mmdm::cpu_render::DisplayOptions &display = host.the_session().view().display();
        const bool overlay = host.the_session().view().overlay();
        const auto on_off = [](bool cell) { return cell ? "on" : "off"; };
        std::printf("step=%d display when=%s gizmo=%s grid=%s axes=%s overlay=%s view_identity=%s\n", probe.next_step(),
                    when, on_off(display.gizmo), on_off(display.grid), on_off(display.axes), on_off(overlay),
                    host.the_session().view().identity().hex().c_str());
        return "display: gizmo=" + std::string(on_off(display.gizmo)) + " grid=" + on_off(display.grid) +
               " axes=" + on_off(display.axes) + " overlay=" + on_off(overlay) +
               (answer_text.empty() ? std::string() : "; the answer says " + answer_text);
    };
    const std::string switches_before = say_the_switches("before", std::string());
    const std::string view_before_the_display = host.the_session().view().identity().hex();
    const std::string edit_before_the_display = host.the_session().edit().identity().hex();
    const std::string history_before_the_display = host.the_session().history().history_cell_identity().hex();

    Params the_display;
    the_display["gizmo"] = "off";
    the_display["grid"] = "off";
    the_display["overlay"] = "on";
    const OperatorResult shown = probe.ask_with(host, "render_display", the_display);
    const std::string switches_after = say_the_switches("after", shown.reading.text);
    const bool the_view_moved = host.the_session().view().identity().hex() != view_before_the_display;
    const bool the_switches_are_the_ones_the_answer_names = shown.reading.text.find("gizmo=off") != std::string::npos &&
                                                            shown.reading.text.find("grid=off") != std::string::npos &&
                                                            shown.reading.text.find("axes=on") != std::string::npos &&
                                                            shown.reading.text.find("overlay=on") != std::string::npos;
    probe.check(the_view_moved, "render_display wrote the view: its identity moved");
    probe.check(switches_after.find("gizmo=off grid=off axes=on overlay=on") != std::string::npos,
                "the three switches this call named are the ones the view holds now, and the fourth (axes) is the one"
                " it did not name");
    probe.check(the_switches_are_the_ones_the_answer_names, "the answer's line names the four switches it wrote");
    probe.check(switches_before.find("gizmo=on grid=on axes=on overlay=off") != std::string::npos,
                "the view stood on the four display switches the new view is made with before this call");
    probe.check(host.the_session().edit().identity().hex() == edit_before_the_display,
                "render_display left the edit data alone, byte for byte");
    probe.check(host.the_session().history().history_cell_identity().hex() == history_before_the_display,
                "render_display left the history alone, byte for byte (a way of looking is not a step)");

    //   The counter-proof, forged from outside: a call that names none of the four is refused by name and the view stays
    //   where it stood - "a call that changes nothing is refused rather than counted as a press".
    const std::string view_before_the_refusal = host.the_session().view().identity().hex();
    const OperatorResult refused_display = probe.ask_with(host, "render_display", Params());
    std::printf("step=%d display when=refused-naming-none refused=%s view_same=%s\n", probe.next_step(),
                yes_no(refused_display.refused),
                yes_no(host.the_session().view().identity().hex() == view_before_the_refusal));
    probe.check(refused_display.refused && refused_display.refusal.find("at least one of --gizmo") != std::string::npos,
                "render_display refuses a call that names none of the four switches, by name");
    probe.check(host.the_session().view().identity().hex() == view_before_the_refusal,
                "that refusal left the view where it stood, byte for byte");

    std::error_code clean_error;
    std::filesystem::remove(std::filesystem::path(picture_path), clean_error);
    std::printf("step=%d picture when=cleaned path=%s gone=%s\n", probe.next_step(), picture_path.c_str(),
                yes_no(!std::filesystem::exists(picture_path)));
    probe.check(!std::filesystem::exists(picture_path), "the picture file this run drew is gone");

    probe.say_done("picture");
}
