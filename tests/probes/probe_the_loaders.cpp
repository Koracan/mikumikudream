#include "probe_the_loaders.h"

#include "probe.h"

//   The loaders probe: the cells a call names land in the document's own cells, and a project goes out to a file and
//   comes back. It runs its calls inside one script scope, so none of them closes on a checkpoint of its own, and the
//   view and the history are moved over unwritten exactly as the loaders declare.
void probe_the_loaders(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("loaders", host.the_session());

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        //   The cells a call names land in the document's own cells, and nothing else moves.
        Params the_opening;
        the_opening["start"] = "10";
        the_opening["end"] = "20";
        the_opening["profile"] = "none";
        the_opening["camera_aspect"] = "1.5";
        probe.ask_with(host, "open_session", the_opening);
        const EditData &named = host.the_session().edit();
        std::printf(
            "step=%d opened-session-cells start=%d end_pinned=%s pinned_end=%d physics=%s substeps=%d"
            " aspect=%.1f project_path=%s\n",
            probe.next_step(), static_cast<int>(named.start_frame()), yes_no(named.project().timeline().end_pinned()),
            static_cast<int>(named.project().timeline().pinned_end()), yes_no(named.project().session().physics),
            named.project().session().substeps, static_cast<double>(named.project().viewport().camera_aspect),
            mmdm::operators::the_state().project_path.empty() ? "(cleared)" : "(kept)");
        probe.check(named.start_frame() == 10 && named.project().timeline().end_pinned() &&
                        named.project().timeline().pinned_end() == 20,
                    "the session the call named carries the timeline span it named");
        probe.check(!named.project().session().physics && named.project().session().substeps == 2,
                    "the profile 'none' landed as the stepper off, and the substep count is the empty document's own");
        probe.check(named.project().viewport().camera_aspect == 1.5f, "the camera aspect the call named landed");
        probe.check(mmdm::operators::the_state().project_path.empty() &&
                        mmdm::operators::the_state().save_point.identity == named.identity(),
                    "the opened session cleared the project path and set the save point to its own value");

        //   A project goes out to a file and comes back: the identity the new project was handed is the identity the
        //   same bytes load as, the state says where the file is and that the value stands at its save point, and the
        //   evidence refuses for the reason an empty project has - no current model - and not because nothing loaded.
        const std::string round_trip = "build/tmp/07a/round-trip.mmdm";
        const std::string not_a_project = "build/tmp/07a/not-a-project.mmdm";
        const std::string view_before_the_load = host.the_session().view().identity().hex();
        const std::string history_before_the_load = host.the_session().history().history_cell_identity().hex();
        std::error_code directory_error;
        std::filesystem::create_directories(std::filesystem::path(round_trip).parent_path(), directory_error);

        probe.ask(host, "new_project");
        const std::string made_identity = host.the_session().edit().identity().hex();
        std::printf("step=%d project-round-trip when=new identity=%s models=%zu camera_keys=%zu\n", probe.next_step(),
                    made_identity.c_str(), host.the_session().edit().models(),
                    host.the_session().edit().camera_keys().size());
        probe.check(host.the_session().edit().models() == 0 && host.the_session().edit().camera_keys().size() == 0,
                    "the project this run made holds no model and no camera key");

        Params the_save;
        the_save["path"] = round_trip;
        const OperatorResult saved = probe.ask_with(host, "save_project", the_save);
        const mmdm::operators::OperatorOutput *written = saved.outputs.empty() ? nullptr : &saved.outputs.front();
        std::printf("step=%d project-round-trip when=saved path=%s bytes=%lld sha256=%s\n", probe.next_step(),
                    written == nullptr ? "-" : written->path.c_str(), written == nullptr ? 0LL : written->bytes,
                    written == nullptr ? "-" : written->sha256.c_str());
        probe.check(written != nullptr && written->path == round_trip && written->bytes > 0,
                    "the save wrote the project file this run named, and the answer carries its bytes");

        Params the_open;
        the_open["path"] = round_trip;
        probe.ask_with(host, "open_project", the_open);
        const std::string opened_identity = host.the_session().edit().identity().hex();
        std::printf("step=%d project-round-trip when=opened identity=%s same=%s\n", probe.next_step(),
                    opened_identity.c_str(), yes_no(opened_identity == made_identity));
        probe.check(opened_identity == made_identity,
                    "the project this run saved loads back as the same edit data, byte for byte");

        std::printf("step=%d session when=after-load %s\n", probe.next_step(),
                    probe.identity_cells(host.the_session()).c_str());
        probe.check(host.the_session().view().identity().hex() == view_before_the_load,
                    "the load moved the view over unwritten");
        probe.check(host.the_session().history().history_cell_identity().hex() == history_before_the_load,
                    "the load moved the history over unwritten");

        //   The second round trip: the value the load handed over writes the same bytes, and those bytes load as the
        //   same value. "Opening a document and saving it again does not change it" is one promise, not two.
        const OperatorResult saved_again = probe.ask_with(host, "save_project", the_save);
        const mmdm::operators::OperatorOutput *written_again =
            saved_again.outputs.empty() ? nullptr : &saved_again.outputs.front();
        const bool the_same_bytes =
            written != nullptr && written_again != nullptr && written_again->sha256 == written->sha256;
        std::printf("step=%d project-round-trip when=saved-again path=%s bytes=%lld sha256=%s same-bytes=%s\n",
                    probe.next_step(), written_again == nullptr ? "-" : written_again->path.c_str(),
                    written_again == nullptr ? 0LL : written_again->bytes,
                    written_again == nullptr ? "-" : written_again->sha256.c_str(), yes_no(the_same_bytes));
        probe.check(the_same_bytes, "saving the value the load handed over writes the same bytes, byte for byte");

        probe.ask_with(host, "open_project", the_open);
        const std::string opened_again = host.the_session().edit().identity().hex();
        std::printf("step=%d project-round-trip when=opened-again identity=%s same=%s\n", probe.next_step(),
                    opened_again.c_str(), yes_no(opened_again == opened_identity));
        probe.check(opened_again == opened_identity,
                    "the bytes the second save wrote load as the same edit data as the first open");

        const OperatorResult loaded_state = probe.ask(host, "state");
        std::printf("step=%d state-cells when=after-load save_point=%s project_path=%s dirty=%s\n", probe.next_step(),
                    probe.text_cell(loaded_state.reading.text, "save_point").c_str(),
                    probe.text_cell(loaded_state.reading.text, "project_path").c_str(),
                    yes_no(probe.truth_cell(loaded_state.reading.text, "dirty")));
        probe.check(probe.text_cell(loaded_state.reading.text, "project_path") == round_trip,
                    "the state says the file this run opened is the session's project path");
        probe.check(!probe.truth_cell(loaded_state.reading.text, "dirty"),
                    "the state says the value stands at the save point this load wrote");
        check_the_state_cells(probe, loaded_state);

        const OperatorResult loaded_evidence = probe.ask(host, "evidence");
        const bool says_no_model = loaded_evidence.refusal.find("no current model") != std::string::npos;
        std::printf("step=%d evidence-cells when=after-load refused=%s says-no-current-model=%s\n", probe.next_step(),
                    yes_no(loaded_evidence.refused), yes_no(says_no_model));
        probe.check(loaded_evidence.refused && says_no_model,
                    "the evidence of the loaded project refuses over the model it has none of");

        //   A pinned end is a cell of the value and not of the run: it goes out to a file and comes back pinned at the
        //   same frame, with the same identity.
        const std::string pinned_path = "build/tmp/07a/pinned.mmdm";
        Params the_span;
        the_span["start"] = "10";
        the_span["end"] = "20";
        probe.ask_with(host, "open_session", the_span);
        const std::string pinned_identity = host.the_session().edit().identity().hex();
        Params the_pinned;
        the_pinned["path"] = pinned_path;
        probe.ask_with(host, "save_project", the_pinned);
        probe.ask_with(host, "open_project", the_pinned);
        const EditData &came_back = host.the_session().edit();
        const bool the_same_span = came_back.project().timeline().end_pinned() &&
                                   came_back.project().timeline().pinned_end() == 20 &&
                                   came_back.identity().hex() == pinned_identity;
        std::printf("step=%d pinned-round-trip start=%d end_pinned=%s pinned_end=%d same=%s\n", probe.next_step(),
                    static_cast<int>(came_back.start_frame()), yes_no(came_back.project().timeline().end_pinned()),
                    static_cast<int>(came_back.project().timeline().pinned_end()),
                    yes_no(came_back.identity().hex() == pinned_identity));
        probe.check(the_same_span,
                    "the pinned end the call named is the pinned end the file gives back, in the same edit data");

        //   The counter-proof, forged from outside: bytes on disk that are not a project are refused, and the value
        //   that was open is the value that stays - a refusal cannot blank the document it refused to replace.
        {
            std::ofstream broken(not_a_project, std::ios::binary);
            broken << "this is not a project file";
        }
        const std::string standing_identity = host.the_session().edit().identity().hex();
        Params the_broken;
        the_broken["path"] = not_a_project;
        const OperatorResult refused_open = probe.ask_with(host, "open_project", the_broken);
        std::printf("step=%d project-round-trip when=refused refused=%s same=%s\n", probe.next_step(),
                    yes_no(refused_open.refused),
                    yes_no(host.the_session().edit().identity().hex() == standing_identity));
        probe.check(refused_open.refused, "a file that is not a project is refused by name");
        probe.check(host.the_session().edit().identity().hex() == standing_identity,
                    "a refused open left the edit data as it was, cell for cell");

        std::error_code clean_error;
        std::filesystem::remove(std::filesystem::path(round_trip), clean_error);
        std::filesystem::remove(std::filesystem::path(not_a_project), clean_error);
        std::filesystem::remove(std::filesystem::path(pinned_path), clean_error);
        std::printf("step=%d project-round-trip when=cleaned path=%s gone=%s\n", probe.next_step(), round_trip.c_str(),
                    yes_no(!std::filesystem::exists(round_trip) && !std::filesystem::exists(not_a_project) &&
                           !std::filesystem::exists(pinned_path)));
        probe.check(!std::filesystem::exists(round_trip) && !std::filesystem::exists(not_a_project) &&
                        !std::filesystem::exists(pinned_path),
                    "the temporary project files this run wrote are gone");
    }

    probe.say_done("loaders");
}
