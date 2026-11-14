#include "probe_the_scene.h"

#include "probe.h"

namespace {

//   The scene's order as the identities a reader sees.
std::string the_order_cell(const EditData &edit) {
    std::string order;
    for (const std::string &identity : mmdm::operators::the_model_order(edit))
        order += (order.empty() ? "" : ",") + identity;
    return order.empty() ? std::string("(none)") : order;
}

}

//   The scene probe: a project gains two models through the same road a project load reads its models through, the
//   bytes it saves load back as the same value, one move changes the order, three calls that name a model the wrong
//   way are refused by name, and the two models leave the scene again. Nothing in the store is emptied here: the two
//   cells this probe reads (the asset cache and the row model) are read as a difference against what stood when it
//   started, so whatever a probe before it left in them changes no reading of this one.
void probe_the_scene(Probe &probe) {
    mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("scene", host.the_session());

    for (const char *name : {"add_model", "delete_model", "move_model"}) {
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
        const std::string before_the_models = host.the_session().edit().identity().hex();
        const long long rows_before = the_count_cell(probe, probe.ask(host, "row_model").reading.text, "rows_total");
        const long long cache_calls_before = store.assets.parses() + store.assets.hits();

        //   The counter-proof, forged from outside: a path that names no file is refused by name, and the empty
        //   project that was open is the value it was. The directory that path names is made here and not later, so
        //   the sentence the operating system puts in that refusal names a missing file and not a missing directory,
        //   whether or not an earlier run of this instrument left the directory behind.
        std::error_code missing_directory_error;
        std::filesystem::create_directories(std::filesystem::path("build/tmp/07b1"), missing_directory_error);
        Params a_missing_file;
        a_missing_file["path"] = "build/tmp/07b1/no-such-model.pmx";
        const OperatorResult refused_add = probe.ask_with(host, "add_model", a_missing_file);
        std::printf("step=%d scene when=refused-a-missing-file refused=%s same=%s\n", probe.next_step(),
                    yes_no(refused_add.refused),
                    yes_no(host.the_session().edit().identity().hex() == before_the_models));
        probe.check(refused_add.refused, "a model file this tree does not hold is refused by name");
        probe.check(host.the_session().edit().identity().hex() == before_the_models,
                    "a refused add left the edit data as it was, cell for cell");

        //   Two models, and both of them files this repository tracks: a chain that carries rigid bodies and joints,
        //   and a sample without IK. Two instances of one file would also do; two files make the order's two identities
        //   two different records as well. Nothing this probe reads depends on which of them it is: the row counts are
        //   read as a difference against the counts that stood before the adds.
        Params the_first_file;
        the_first_file["path"] = "assets/fixtures/chain-hang.pmx";
        const OperatorResult added = probe.ask_with(host, "add_model", the_first_file);
        const OperatorResult rows_after_the_first_add = probe.ask(host, "row_model");
        const long long rows_after_one_model =
            the_count_cell(probe, rows_after_the_first_add.reading.text, "rows_total");
        const long long bone_rows = the_count_cell(probe, rows_after_the_first_add.reading.text, "bone_rows");

        Params the_second_file;
        the_second_file["path"] = "assets/fixtures/arms-without-ik.pmx";
        const OperatorResult added_the_second = probe.ask_with(host, "add_model", the_second_file);
        const long long rows_after_two_models =
            the_count_cell(probe, probe.ask(host, "row_model").reading.text, "rows_total");
        std::printf("step=%d scene when=added ok=%s models=%zu identity_before=%s identity_after=%s"
                    " rows_total_before=%lld rows_total_after=%lld bone_rows=%lld rows_total_with_both=%lld"
                    " order=%s\n",
                    probe.next_step(), yes_no(added.ok && added_the_second.ok), host.the_session().edit().models(),
                    before_the_models.c_str(), host.the_session().edit().identity().hex().c_str(), rows_before,
                    rows_after_one_model, bone_rows, rows_after_two_models,
                    the_order_cell(host.the_session().edit()).c_str());
        probe.check(added.ok && added_the_second.ok, "add_model appended both model files this run named");
        probe.check(host.the_session().edit().models() == 2, "the scene holds the two models that were added");
        probe.check(host.the_session().edit().identity().hex() != before_the_models,
                    "adding a model moved the edit data's identity");
        probe.check(rows_after_one_model > rows_before,
                    "the row model grew by the rows the first model's own skeleton spells");
        probe.check(bone_rows > 0, "the first model brought its bones into the row model");
        probe.check(rows_after_two_models > rows_after_one_model, "the second model added its own rows");

        const long long parses_after_the_adds = store.assets.parses();
        const long long hits_after_the_adds = store.assets.hits();
        std::printf("step=%d scene when=assets parses=%lld hits=%lld assets=%zu cache-calls=%lld\n", probe.next_step(),
                    parses_after_the_adds, hits_after_the_adds, store.assets.asset_count(),
                    parses_after_the_adds + hits_after_the_adds - cache_calls_before);
        probe.check(parses_after_the_adds + hits_after_the_adds - cache_calls_before == 2,
                    "each of the two adds asked the store's one asset cache exactly once");

        const std::string the_scene_file = "build/tmp/07b1/scene.mmdm";
        std::error_code scene_error;
        std::filesystem::create_directories(std::filesystem::path(the_scene_file).parent_path(), scene_error);
        Params the_scene_save;
        the_scene_save["path"] = the_scene_file;
        probe.ask_with(host, "save_project", the_scene_save);
        const std::string saved_with_the_models = host.the_session().edit().identity().hex();
        Params the_scene_open;
        the_scene_open["path"] = the_scene_file;
        probe.ask_with(host, "open_project", the_scene_open);
        const std::string opened_with_the_models = host.the_session().edit().identity().hex();
        std::printf("step=%d scene when=round-trip identity=%s same=%s models=%zu\n", probe.next_step(),
                    opened_with_the_models.c_str(), yes_no(opened_with_the_models == saved_with_the_models),
                    host.the_session().edit().models());
        probe.check(opened_with_the_models == saved_with_the_models,
                    "the two models this run added travel through a project file and come back as the same edit data");
        std::printf("step=%d scene when=assets-after-the-open parses=%lld hits=%lld assets=%zu\n", probe.next_step(),
                    store.assets.parses(), store.assets.hits(), store.assets.asset_count());
        probe.check(store.assets.parses() == parses_after_the_adds && store.assets.hits() == hits_after_the_adds + 2,
                    "the load read both files out of the cache add_model filled: one hit per model, no parse");

        const std::vector<std::string> the_order_of_the_scene =
            mmdm::operators::the_model_order(host.the_session().edit());
        const std::string the_moved_model =
            the_order_of_the_scene.size() > 1 ? the_order_of_the_scene[1] : std::string();
        const std::string the_staying_model =
            the_order_of_the_scene.size() > 1 ? the_order_of_the_scene[0] : std::string();
        const std::string order_before_the_move = the_order_cell(host.the_session().edit());
        Params the_move;
        the_move["identity"] = the_moved_model;
        the_move["to"] = "0";
        const OperatorResult moved = probe.ask_with(host, "move_model", the_move);
        const std::string order_after_the_move = the_order_cell(host.the_session().edit());
        std::printf("step=%d scene when=moved identity=%s order_before=%s order_after=%s ok=%s\n", probe.next_step(),
                    the_moved_model.c_str(), order_before_the_move.c_str(), order_after_the_move.c_str(),
                    yes_no(moved.ok));
        probe.check(moved.ok && order_after_the_move != order_before_the_move,
                    "the move put the second model first and left the order otherwise alone");
        probe.check(the_order_of_the_scene.size() == 2 &&
                        mmdm::operators::the_model_order(host.the_session().edit()).front() == the_moved_model,
                    "the model the call named stands at position 0 and is still the model it was");
        const std::string standing_order = the_order_cell(host.the_session().edit());

        //   The same position again: the model already stands there, and a move that moves nothing is refused by name
        //   rather than answered as a step that did nothing.
        const OperatorResult refused_where_it_stands = probe.ask_with(host, "move_model", the_move);
        const bool says_it_already_stands =
            refused_where_it_stands.refusal.find("already stands at position 0") != std::string::npos;
        std::printf("step=%d scene when=refused-where-it-stands refused=%s says-it-already-stands-there=%s\n",
                    probe.next_step(), yes_no(refused_where_it_stands.refused), yes_no(says_it_already_stands));
        probe.check(refused_where_it_stands.refused && says_it_already_stands,
                    "a move to the position the model already stands on is refused by name");

        Params by_position;
        by_position["identity"] = "0";
        by_position["to"] = "1";
        const OperatorResult refused_position = probe.ask_with(host, "move_model", by_position);
        const bool position_is_not_an_identity =
            refused_position.refusal.find("position is not an identity") != std::string::npos;
        std::printf("step=%d scene when=refused-a-position refused=%s says-a-position-is-not-an-identity=%s\n",
                    probe.next_step(), yes_no(refused_position.refused), yes_no(position_is_not_an_identity));
        probe.check(refused_position.refused && position_is_not_an_identity,
                    "a move that names a position instead of an identity is refused by name");

        Params a_stranger;
        a_stranger["identity"] = "#99";
        a_stranger["to"] = "0";
        const OperatorResult refused_stranger = probe.ask_with(host, "move_model", a_stranger);
        const bool no_such_identity =
            refused_stranger.refusal.find("no model of this scene carries the identity") != std::string::npos;
        std::printf("step=%d scene when=refused-a-stranger refused=%s says-no-model-carries-it=%s\n", probe.next_step(),
                    yes_no(refused_stranger.refused), yes_no(no_such_identity));
        probe.check(refused_stranger.refused && no_such_identity,
                    "a move that names an identity this scene does not carry is refused by name");
        probe.check(the_order_cell(host.the_session().edit()) == standing_order,
                    "the three refused moves left the scene's order exactly as it stood");

        Params the_first_deletion;
        the_first_deletion["model"] = the_moved_model;
        const OperatorResult removed = probe.ask_with(host, "delete_model", the_first_deletion);
        std::printf("step=%d scene when=one-left ok=%s models=%zu order=%s\n", probe.next_step(), yes_no(removed.ok),
                    host.the_session().edit().models(), the_order_cell(host.the_session().edit()).c_str());
        probe.check(removed.ok && host.the_session().edit().models() == 1,
                    "one delete takes one of the two models out and leaves the other");

        Params the_last_deletion;
        the_last_deletion["model"] = the_staying_model;
        const OperatorResult removed_the_last = probe.ask_with(host, "delete_model", the_last_deletion);
        const OperatorResult state_after_the_deletion = probe.ask(host, "state");
        const OperatorResult rows_after_the_deletion = probe.ask(host, "row_model");
        std::printf("step=%d scene when=deleted ok=%s models=%zu instances=%s rows_total=%lld\n", probe.next_step(),
                    yes_no(removed_the_last.ok), host.the_session().edit().models(),
                    probe.number_cell(state_after_the_deletion.reading.text, "instances").c_str(),
                    the_count_cell(probe, rows_after_the_deletion.reading.text, "rows_total"));
        probe.check(removed_the_last.ok && host.the_session().edit().models() == 0,
                    "the second delete takes the last model out of the scene");
        probe.check(probe.number_cell(state_after_the_deletion.reading.text, "instances") == "0",
                    "the state reading says the scene holds 0 model instances again");
        probe.check(the_count_cell(probe, rows_after_the_deletion.reading.text, "rows_total") == rows_before,
                    "the row model is back to the rows an empty scene has");
        std::filesystem::remove(std::filesystem::path(the_scene_file), scene_error);
    }

    probe.say_done("scene");
}
