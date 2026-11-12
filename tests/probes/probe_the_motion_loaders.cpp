#include "probe_the_motion_loaders.h"

#include "probe.h"

namespace {

//   How many rows of a row-model reading hold at least one key on their own key_frames cell. The answer's own text is
//   the reading, so the count is taken out of it rather than out of a second copy of the rows the probe would keep.
long long the_rows_holding_a_key(const std::string &text) {
    const std::string cell = "\"key_frames\":[";
    long long holding = 0;
    for (std::size_t at = text.find(cell); at != std::string::npos; at = text.find(cell, at + cell.size())) {
        if (text.compare(at + cell.size(), 1, "]") != 0)
            holding++;
    }
    return holding;
}

}

//   The motion loaders' probe: one project with the chain fixture in it, a VMD's bone and morph keys into that model's
//   motion, the same value through a project file and back, a camera track onto the same scene, and the two refusals
//   each of the two calls makes by name. The view's current model is a cell this layer's add_model leaves alone, so the
//   probe stands the selection on the model it added with its own view write; the cells it reads (the row model, the
//   value's identity) are read against what stood before its own calls, so nothing another probe left behind changes a
//   reading of this one.
void probe_the_motion_loaders(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("motion-loaders", host.the_session());

    for (const char *name : {"open_motion", "open_camera"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        probe.check(there && face.document && !face.view && !face.history,
                    std::string("the face of '") + name + "' writes the edit data and nothing else");
    }

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        probe.ask(host, "new_project");
        Params the_model_file;
        the_model_file["path"] = "assets/fixtures/chain-hang.pmx";
        probe.ask_with(host, "add_model", the_model_file);
        probe.ask(host, "instrument_stand_on_the_first_model");

        const long long end_frame_before = the_count_cell(probe, probe.ask(host, "state").reading.text, "end_frame");
        const std::string before_the_motion = host.the_session().edit().identity().hex();
        const std::string view_before_the_motion = host.the_session().view().identity().hex();
        const std::string history_before_the_motion = host.the_session().history().history_cell_identity().hex();
        const std::string rows_before_the_motion = probe.ask(host, "row_model").reading.text;
        const long long rows_before = the_count_cell(probe, rows_before_the_motion, "rows_total");
        const long long keyed_rows_before = the_rows_holding_a_key(rows_before_the_motion);

        Params the_motion_file;
        the_motion_file["path"] = "assets/fixtures/chain-hang.vmd";
        const OperatorResult opened = probe.ask_with(host, "open_motion", the_motion_file);
        const EditData &with_the_motion = host.the_session().edit();
        const mmdm::ModelValue *the_model = with_the_motion.model_at(0);
        const std::size_t bone_keys = the_model == nullptr ? 0 : the_model->motion().bone_keyframe_count();
        const std::size_t morph_keys = the_model == nullptr ? 0 : the_model->motion().morph_keyframe_count();
        const std::string rows_after_the_motion = probe.ask(host, "row_model").reading.text;
        const long long rows_after = the_count_cell(probe, rows_after_the_motion, "rows_total");
        const long long keyed_rows_after = the_rows_holding_a_key(rows_after_the_motion);
        const OperatorResult state_after_the_motion = probe.ask(host, "state");
        const long long end_frame_after = the_count_cell(probe, state_after_the_motion.reading.text, "end_frame");
        const std::string motion_identity = with_the_motion.identity().hex();
        std::printf(
            "step=%d motion-loaders when=open_motion ok=%s edit_before=%s edit_after=%s view_still=%s"
            " history_still=%s rows_total_before=%lld rows_total_after=%lld keyed_rows_before=%lld"
            " keyed_rows_after=%lld bone_keys=%zu morph_keys=%zu has_motion=%s end_frame_before=%lld"
            " end_frame_after=%lld\n",
            probe.next_step(), yes_no(opened.ok), before_the_motion.c_str(), motion_identity.c_str(),
            yes_no(host.the_session().view().identity().hex() == view_before_the_motion),
            yes_no(host.the_session().history().history_cell_identity().hex() == history_before_the_motion), rows_before,
            rows_after, keyed_rows_before, keyed_rows_after, bone_keys, morph_keys,
            yes_no(probe.truth_cell(state_after_the_motion.reading.text, "has_motion")), end_frame_before,
            end_frame_after);
        probe.check(opened.ok, "open_motion landed the file's bone and morph keys on the model this scene is on");
        probe.check(motion_identity != before_the_motion, "loading a motion moved the edit data's identity");
        probe.check(host.the_session().view().identity().hex() == view_before_the_motion &&
                        host.the_session().history().history_cell_identity().hex() == history_before_the_motion,
                    "loading a motion moved the view and the history over unwritten");
        probe.check(keyed_rows_before == 0 && keyed_rows_after > 0,
                    "the rows carrying a key grew from none to the rows the file's tracks land on");
        probe.check(bone_keys > 0, "the model's motion carries the bone keys of the file");
        probe.check(opened.reading.text.find("bone keys " + std::to_string(bone_keys)) != std::string::npos &&
                        opened.reading.text.find("morph keys " + std::to_string(morph_keys)) != std::string::npos,
                    "the answer names the keys the value now carries");
        probe.check(probe.truth_cell(state_after_the_motion.reading.text, "has_motion"),
                    "the state reading says the current model carries a motion");
        probe.check(end_frame_after > end_frame_before,
                    "the timeline's end followed the keys: the end frame the state reads grew with the file's last key");

        //   The keys the file brought are keys of the value: a project file takes them out and a load brings the same
        //   edit data back, down to the same 64 hex digits.
        const std::string the_project_file = "build/tmp/07a2/motion.mmdm";
        std::error_code directory_error;
        std::filesystem::create_directories(std::filesystem::path(the_project_file).parent_path(), directory_error);
        Params the_save;
        the_save["path"] = the_project_file;
        probe.ask_with(host, "save_project", the_save);
        Params the_open;
        the_open["path"] = the_project_file;
        probe.ask_with(host, "open_project", the_open);
        const EditData &came_back = host.the_session().edit();
        const mmdm::ModelValue *the_landed_model = came_back.model_at(0);
        std::printf("step=%d motion-loaders when=round-trip identity=%s same=%s models=%zu bone_keys=%zu\n",
                    probe.next_step(), came_back.identity().hex().c_str(),
                    yes_no(came_back.identity().hex() == motion_identity), came_back.models(),
                    the_landed_model == nullptr ? 0 : the_landed_model->motion().bone_keyframe_count());
        probe.check(came_back.identity().hex() == motion_identity,
                    "the motion travels through a project file and comes back as the same edit data");
        probe.check(the_landed_model != nullptr && the_landed_model->motion().bone_keyframe_count() == bone_keys,
                    "the bone keys the file brought are the keys the loaded project carries");
        //   The three numbers that say where the document ends are one fact, and a load writes them the way a save does:
        //   the frame a pin stands on is the end the document stands on, and an unpinned document's two end records are
        //   the same number. A load that wrote the start frame into that cell would move this value's identity against
        //   the very same value saved out of the session - a spelling, not a document.
        const mmdm::TimelineValue &came_back_timeline = came_back.project().timeline();
        const bool ends_are_one_fact = !came_back_timeline.end_pinned() &&
                                       came_back_timeline.pinned_end() == came_back.project().end_record() &&
                                       came_back.project().end_record() == came_back.project().end_live();
        std::printf("step=%d motion-loaders when=loaded-ends pinned=%s pinned_end=%d end_record=%d end_live=%d"
                    " start=%d\n",
                    probe.next_step(), yes_no(came_back_timeline.end_pinned()),
                    static_cast<int>(came_back_timeline.pinned_end()), came_back.project().end_record(),
                    came_back.project().end_live(), static_cast<int>(came_back_timeline.start_frame()));
        probe.check(ends_are_one_fact,
                    "the load wrote the document's three end numbers from the keys, the way a save writes them");

        //   The camera half: the keys land on the scene, the model keeps its own motion, and the scene's track goes
        //   from empty to the frames the file covers.
        const std::string before_the_camera = host.the_session().edit().identity().hex();
        const std::size_t camera_keys_before = host.the_session().edit().camera_keys().size();
        Params the_camera_file;
        the_camera_file["path"] = "assets/fixtures/camera-only.vmd";
        const OperatorResult camera_opened = probe.ask_with(host, "open_camera", the_camera_file);
        const EditData &with_the_camera = host.the_session().edit();
        const mmdm::ModelValue *the_model_after_the_camera = with_the_camera.model_at(0);
        std::printf("step=%d motion-loaders when=open_camera ok=%s camera_keys_before=%zu camera_keys_after=%zu"
                    " edit_before=%s edit_after=%s model_bone_keys=%zu\n",
                    probe.next_step(), yes_no(camera_opened.ok), camera_keys_before, with_the_camera.camera_keys().size(),
                    before_the_camera.c_str(), with_the_camera.identity().hex().c_str(),
                    the_model_after_the_camera == nullptr
                        ? 0
                        : the_model_after_the_camera->motion().bone_keyframe_count());
        probe.check(camera_opened.ok && camera_keys_before == 0 && with_the_camera.camera_keys().size() > 0,
                    "open_camera put the file's camera keys on the scene's own track");
        probe.check(with_the_camera.identity().hex() != before_the_camera,
                    "opening a camera track moved the edit data's identity");
        probe.check(with_the_camera.models() == 1 && the_model_after_the_camera != nullptr &&
                        the_model_after_the_camera->motion().bone_keyframe_count() == bone_keys,
                    "the camera track touched no model: the model keeps the motion it had");

        //   The counter-proof, forged from outside: a path that names no file and a file that is not a VMD are refused
        //   by name by both calls, and the value that was open is the value that stays.
        const std::string the_missing = "build/tmp/07a2/no-such-motion.vmd";
        const std::string the_not_a_vmd = "build/tmp/07a2/not-a-vmd.vmd";
        {
            std::ofstream broken(the_not_a_vmd, std::ios::binary);
            broken << "this file is not a VMD at all, and it is longer than the 30 byte signature";
        }
        for (const char *name : {"open_motion", "open_camera"}) {
            for (const std::string &path : {the_missing, the_not_a_vmd}) {
                const std::string standing = host.the_session().edit().identity().hex();
                Params the_call;
                the_call["path"] = path;
                const OperatorResult refused = probe.ask_with(host, name, the_call);
                const bool names_the_head = refused.refusal.find("not a VMD file") != std::string::npos;
                std::printf("step=%d motion-loaders when=refused name=%s path=%s refused=%s same=%s says=%s\n",
                            probe.next_step(), name, path.c_str(), yes_no(refused.refused),
                            yes_no(host.the_session().edit().identity().hex() == standing),
                            yes_no(path == the_not_a_vmd ? names_the_head : !refused.refusal.empty()));
                probe.check(refused.refused, std::string("the file ") + path + " is refused by name by " + name);
                probe.check(host.the_session().edit().identity().hex() == standing,
                            "a refused " + std::string(name) + " left the edit data as it was, cell for cell");
                probe.check(path == the_not_a_vmd ? names_the_head : !refused.refusal.empty(),
                            "the refusal of " + path + " says what is wrong with the file");
            }
        }

        std::error_code clean_error;
        std::filesystem::remove(std::filesystem::path(the_project_file), clean_error);
        std::filesystem::remove(std::filesystem::path(the_not_a_vmd), clean_error);
        std::printf("step=%d motion-loaders when=cleaned project=%s not_a_vmd=%s gone=%s\n", probe.next_step(),
                    the_project_file.c_str(), the_not_a_vmd.c_str(),
                    yes_no(!std::filesystem::exists(the_project_file) && !std::filesystem::exists(the_not_a_vmd)));
        probe.check(!std::filesystem::exists(the_project_file) && !std::filesystem::exists(the_not_a_vmd),
                    "the temporary files this run wrote are gone");
    }

    probe.say_done("motion-loaders");
}
