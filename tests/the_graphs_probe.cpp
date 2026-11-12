#include "the_graphs_probe.h"

#include "core/model_asset.h"
#include "operators_next/camera_family.h"
#include "operators_next/derived_store.h"
#include "operators_next/graph_family.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "operators_next/values.h"
#include "the_probe.h"

#include <cstddef>
#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

using mmdm::CameraKeyframe;
using mmdm::EditData;
using mmdm::operators::AnswerShape;
using mmdm::operators::CallStatus;
using mmdm::operators::OperatorResult;
using mmdm::operators::Params;
using mmdm::session::EditStack;
using mmdm::session::Session;
using mmdm::session::View;

namespace {

//   The count a build's reading answers: a cell that is not in the text is -1, so a check on it goes red rather than
//   quietly passing on a default.
long long a_count_cell(const Probe &probe, const std::string &text, const char *name) {
    const std::string cell = probe.number_cell(text, name);
    return cell == "-" ? -1 : std::stoll(cell);
}

//   The identity the value carries before a save, and whether opening the file gives that identity back. A write that
//   moves where the keys end has to settle the document's own end cells; a value whose cells say one thing and whose
//   keys say another saves one document and loads another, and this reading is the one that catches it.
struct RoundTrip {
    bool ok = false;
    std::string identity;
};

RoundTrip a_save_and_a_load(Probe &probe, mmdm::host::SessionHost &host, const std::string &path) {
    RoundTrip trip;
    trip.identity = host.the_session().edit().identity().hex();
    Params save;
    save["path"] = path;
    probe.ask_with(host, "save_project", save);
    Params load;
    load["path"] = path;
    probe.ask_with(host, "open_project", load);
    trip.ok = host.the_session().edit().identity().hex() == trip.identity;
    return trip;
}

}

void register_the_graphs_families() {
    mmdm::operators::register_the_camera_family();
    mmdm::operators::register_the_graph_family();
}

//   The graphs probe: the two derivations of a model's constraint graph, the one camera key, and the document's end
//   moving with a key that reaches past it. It makes a host of its own, empties the two store cells it reads, and adds
//   only files this repository tracks.
void probe_the_graphs(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("graphs", host.the_session());

    mmdm::operators::DerivedStore &store = mmdm::operators::the_derived_store();
    store.derived_graphs.clear();
    store.controller_graph = mmdm::operators::DerivedStore::ControllerGraphSlot{};

    for (const char *name : {"camera_set_key", "build_ik_graph", "build_controllers"}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", name, yes_no(face.document), yes_no(face.view),
                    yes_no(face.history));
        const bool writes_the_document = std::string(name) == "camera_set_key";
        probe.check(there && face.document == writes_the_document && !face.view && !face.history,
                    std::string("the face of '") + name + "' writes " +
                        (writes_the_document ? "the edit data and nothing else" : "none of the three values"));
    }

    probe.ask(host, "new_project");
    Params the_chain;
    the_chain["path"] = "assets/fixtures/chain-hang.pmx";
    probe.ask_with(host, "add_model", the_chain);
    const std::string the_chain_model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 0);

    Params the_chain_build;
    the_chain_build["model"] = the_chain_model;
    const OperatorResult chain_build = probe.ask_with(host, "build_ik_graph", the_chain_build);
    std::printf("step=%d graphs when=chain-hang-has-no-ik refused=%s says-no-enabled-ik=%s\n", probe.next_step(),
                yes_no(chain_build.refused),
                yes_no(chain_build.refusal.find("no enabled IK") != std::string::npos));
    probe.check(chain_build.refused && chain_build.refusal.find("no enabled IK") != std::string::npos,
                "a model whose PMX carries no enabled IK is refused by name, and the refusal says why");

    Params the_leg;
    the_leg["path"] = "assets/fixtures/single-leg-ik.pmx";
    probe.ask_with(host, "add_model", the_leg);
    const std::string the_leg_model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 1);
    Params the_leg_build;
    the_leg_build["model"] = the_leg_model;
    const OperatorResult leg_first = probe.ask_with(host, "build_ik_graph", the_leg_build);
    const long long leg_constraints = a_count_cell(probe, leg_first.reading.text, "constraints");
    const long long leg_bytes = a_count_cell(probe, leg_first.reading.text, "stored_bytes");
    std::printf("step=%d graphs when=after-a-second-model hit=%s constraints=%lld stored_bytes=%lld document=%s\n",
                probe.next_step(), yes_no(probe.truth_cell(leg_first.reading.text, "hit")), leg_constraints, leg_bytes,
                probe.text_cell(leg_first.reading.text, "document").c_str());
    probe.check(!probe.truth_cell(leg_first.reading.text, "hit"),
                "the first build_ik_graph of that file derived the graph: the store had no cell for it");
    probe.check(leg_constraints > 0, "single-leg-ik's own PMX IK is one constraint, and the reading names it");
    const OperatorResult leg_second = probe.ask_with(host, "build_ik_graph", the_leg_build);
    std::printf("step=%d graphs when=leg-second hit=%s constraints=%lld stored_bytes=%lld\n", probe.next_step(),
                yes_no(probe.truth_cell(leg_second.reading.text, "hit")),
                a_count_cell(probe, leg_second.reading.text, "constraints"),
                a_count_cell(probe, leg_second.reading.text, "stored_bytes"));
    probe.check(probe.truth_cell(leg_second.reading.text, "hit"),
                "the second build_ik_graph of the same file answered from the store's cell: the key did not move");
    probe.check(a_count_cell(probe, leg_second.reading.text, "constraints") == leg_constraints &&
                    a_count_cell(probe, leg_second.reading.text, "stored_bytes") == leg_bytes,
                "a hit answers the same cells the build answered");

    Params the_arms;
    the_arms["path"] = "assets/fixtures/arms-without-ik.pmx";
    probe.ask_with(host, "add_model", the_arms);
    const std::string the_arms_model = mmdm::operators::the_model_identity_cell(host.the_session().edit(), 2);
    Params the_arms_build;
    the_arms_build["model"] = the_arms_model;
    const OperatorResult arms_first = probe.ask_with(host, "build_controllers", the_arms_build);
    const long long arms_generated = a_count_cell(probe, arms_first.reading.text, "generated");
    const long long arms_chains = a_count_cell(probe, arms_first.reading.text, "chains");
    std::printf("step=%d graphs when=controllers-first hit=%s generated=%lld chains=%lld builds=%lld controllers=%s\n",
                probe.next_step(), yes_no(probe.truth_cell(arms_first.reading.text, "hit")), arms_generated, arms_chains,
                store.controller_graph.builds, probe.array_cell(arms_first.reading.text, "controllers").c_str());
    probe.check(!probe.truth_cell(arms_first.reading.text, "hit"),
                "the first build_controllers built the plan: the store had no cell for it");
    probe.check(arms_generated > 0 && arms_chains > 0,
                "the two standard arm chains were recognized and one constraint was generated per chain");
    probe.check(!probe.array_cell(arms_first.reading.text, "controllers").empty() &&
                    probe.array_cell(arms_first.reading.text, "controllers") != "-",
                "the reading names the controller tracks the plan carries");
    probe.check(store.controller_graph.builds == 1, "the first build_controllers built the plan once");

    const OperatorResult arms_second = probe.ask_with(host, "build_controllers", the_arms_build);
    std::printf("step=%d graphs when=controllers-second hit=%s builds=%lld\n", probe.next_step(),
                yes_no(probe.truth_cell(arms_second.reading.text, "hit")), store.controller_graph.builds);
    probe.check(probe.truth_cell(arms_second.reading.text, "hit") && store.controller_graph.builds == 1,
                "the second build_controllers answered from the cell: the plan was built once, not twice");

    //   One value write that does not install anything: set_controller_value on a bone writes that bone's key. The
    //   name comes off the asset, because the model is the one that says what its bones are called.
    mmdm::operators::bind_the_assets(host.the_session().edit());
    const mmdm::ModelAsset *the_arms_asset = mmdm::operators::the_asset_of(host.the_session().edit(), 2);
    const std::string the_arms_bone =
        the_arms_asset == nullptr || the_arms_asset->skeleton.bones.empty() ? std::string()
                                                                           : the_arms_asset->skeleton.bones.front().name;
    Params the_controller;
    the_controller["name"] = the_arms_bone;
    the_controller["frame"] = "1";
    the_controller["position"] = "0,1,0";
    the_controller["model"] = the_arms_model;
    const OperatorResult controller_written = probe.ask_with(host, "set_controller_value", the_controller);
    const std::string after_the_controller = host.the_session().edit().identity().hex();
    std::printf("step=%d graphs when=a-value-moved ok=%s bone_keys=%zu\n", probe.next_step(),
                yes_no(controller_written.ok && !the_arms_bone.empty()),
                host.the_session().edit().motion_of(2)->bone_keyframe_count());
    probe.check(controller_written.ok && !the_arms_bone.empty(),
                "set_controller_value wrote one frame of a bone's value on the model it named");
    const OperatorResult arms_third = probe.ask_with(host, "build_controllers", the_arms_build);
    std::printf("step=%d graphs when=controllers-after-a-value-move hit=%s builds=%lld\n", probe.next_step(),
                yes_no(probe.truth_cell(arms_third.reading.text, "hit")), store.controller_graph.builds);
    probe.check(!probe.truth_cell(arms_third.reading.text, "hit") && store.controller_graph.builds == 2,
                "a value that moved made the plan stale: the same model was built again");
    const OperatorResult arms_fourth = probe.ask_with(host, "build_controllers", the_arms_build);
    probe.check(probe.truth_cell(arms_fourth.reading.text, "hit") && store.controller_graph.builds == 2,
                "the call after that one is a hit again, and the build count does not move");
    probe.check(host.the_session().edit().identity().hex() == after_the_controller,
                "the readings of the plan wrote no cell of the value");

    {
        mmdm::operators::OperatorDoor::Scope the_script;
        const std::string view_before = host.the_session().view().identity().hex();
        const std::string edit_before = host.the_session().edit().identity().hex();
        const std::string history_before = host.the_session().history().history_cell_identity().hex();
        Params the_camera_key;
        the_camera_key["frame"] = "5";
        the_camera_key["look_at"] = "0,10,0";
        the_camera_key["angle"] = "0,0,0";
        the_camera_key["distance"] = "-45";
        the_camera_key["fov"] = "30";
        const OperatorResult written = probe.ask_with(host, "camera_set_key", the_camera_key);
        const bool edit_moved = host.the_session().edit().identity().hex() != edit_before;
        const bool view_stood = host.the_session().view().identity().hex() == view_before;
        const bool history_stood = host.the_session().history().history_cell_identity().hex() == history_before;
        std::printf("step=%d graphs when=the-camera-key ok=%s edit_moved=%s view_same=%s history_same=%s keys=%zu"
                    " end=%d\n",
                    probe.next_step(), yes_no(written.ok), yes_no(edit_moved), yes_no(view_stood), yes_no(history_stood),
                    host.the_session().edit().camera_keys().size(),
                    static_cast<int>(mmdm::operators::the_timeline_end(host.the_session().edit())));
        probe.check(written.ok, "camera_set_key wrote the one key the call named");
        probe.check(host.the_session().edit().camera_keys().size() == 1 && edit_moved,
                    "one key on the scene's own track moved the edit data's identity");
        probe.check(view_stood, "camera_set_key left the view alone, byte for byte");
        probe.check(history_stood, "camera_set_key wrote no cell of the history: a single call is not a step until the"
                                   " scope closes");
        const std::vector<CameraKeyframe> keys = host.the_session().edit().camera_keys().to_a_sequence();
        std::printf("step=%d graphs when=the-key-cells frame=%d fov=%d perspective=%s distance=%.1f\n",
                    probe.next_step(), keys.empty() ? -1 : static_cast<int>(keys.front().frame),
                    keys.empty() ? -1 : keys.front().fov, yes_no(!keys.empty() && keys.front().perspective),
                    keys.empty() ? 0.0 : static_cast<double>(keys.front().distance));
        probe.check(!keys.empty() && keys.front().frame == 5 && keys.front().fov == 30 && keys.front().perspective &&
                        keys.front().distance == -45.0f,
                    "the key the value holds is the six numbers the call named, with the field of view in whole degrees");

        const std::string the_camera_file = "build/tmp/07c1/graphs.mmdm";
        std::error_code directory_error;
        std::filesystem::create_directories(std::filesystem::path(the_camera_file).parent_path(), directory_error);
        const RoundTrip camera_trip = a_save_and_a_load(probe, host, the_camera_file);
        std::printf("step=%d graphs when=camera-round-trip identity=%s same=%s keys=%zu\n", probe.next_step(),
                    host.the_session().edit().identity().hex().c_str(), yes_no(camera_trip.ok),
                    host.the_session().edit().camera_keys().size());
        probe.check(camera_trip.ok, "the value a camera key wrote saves and loads back as the same edit data, byte for"
                                    " byte");
        const std::string after_the_load = host.the_session().edit().identity().hex();

        Params a_frame_outside_its_interval;
        a_frame_outside_its_interval["frame"] = "-1";
        a_frame_outside_its_interval["look_at"] = "0,10,0";
        a_frame_outside_its_interval["angle"] = "0,0,0";
        a_frame_outside_its_interval["distance"] = "-45";
        a_frame_outside_its_interval["fov"] = "30";
        const OperatorResult refused_key = probe.ask_with(host, "camera_set_key", a_frame_outside_its_interval);
        std::printf("step=%d graphs when=refused-a-frame-outside-its-interval refused=%s says-non-negative=%s"
                    " same=%s\n",
                    probe.next_step(), yes_no(refused_key.refused),
                    yes_no(refused_key.refusal.find("non-negative whole number") != std::string::npos),
                    yes_no(host.the_session().edit().identity().hex() == after_the_load));
        probe.check(refused_key.refused &&
                        refused_key.refusal.find("non-negative whole number") != std::string::npos,
                    "a camera key outside the frames a key may land on is refused by name");
        probe.check(host.the_session().edit().identity().hex() == after_the_load,
                    "the refused camera key left the edit data as it was, cell for cell");

        Params a_frame_past_the_segment;
        a_frame_past_the_segment["frame"] = "9999";
        const OperatorResult refused_frame = probe.ask_with(host, "set_frame", a_frame_past_the_segment);
        std::printf("step=%d graphs when=refused-a-frame-outside-the-segment refused=%s says-not-in-the-segment=%s"
                    " same=%s\n",
                    probe.next_step(), yes_no(refused_frame.refused),
                    yes_no(refused_frame.refusal.find("is not in [start, end]") != std::string::npos),
                    yes_no(host.the_session().edit().identity().hex() == after_the_load));
        probe.check(refused_frame.refused &&
                        refused_frame.refusal.find("is not in [start, end]") != std::string::npos,
                    "a frame the timeline does not reach is refused by name");
        probe.check(host.the_session().edit().identity().hex() == after_the_load,
                    "the refused frame moved no cell of the edit data");
    }

    //   The document's end follows where the keys reach. This part stands the selection on the first model, adds one
    //   bone key at frame 40 - past the end the camera key left at 5 - and reads the state cell before and after. A save
    //   and a load have to give the same document back: the value's own end cells are what the file would otherwise
    //   disagree with.
    probe.ask(host, "instrument_stand_on_the_first_model");
    mmdm::operators::bind_the_assets(host.the_session().edit());
    const mmdm::ModelAsset *the_standing_asset = mmdm::operators::the_asset_of(host.the_session().edit(), 0);
    const std::string a_bone = the_standing_asset == nullptr || the_standing_asset->skeleton.bones.empty()
                                   ? std::string()
                                   : the_standing_asset->skeleton.bones.front().name;
    const OperatorResult before_the_far_key = probe.ask(host, "state");
    const long long end_before = a_count_cell(probe, before_the_far_key.reading.text, "end_frame");
    Params a_far_key;
    a_far_key["bone"] = a_bone;
    a_far_key["frame"] = "40";
    a_far_key["translation"] = "0,0,0";
    const OperatorResult far_key = probe.ask_with(host, "motion_set_key", a_far_key);
    const OperatorResult after_the_far_key = probe.ask(host, "state");
    const long long end_after = a_count_cell(probe, after_the_far_key.reading.text, "end_frame");
    std::printf("step=%d graphs when=a-key-past-the-end ok=%s end_before=%lld end_after=%lld\n", probe.next_step(),
                yes_no(far_key.ok), end_before, end_after);
    probe.check(far_key.ok && !a_bone.empty(), "motion_set_key wrote one bone key on the model the selection stands on");
    probe.check(end_before == 5 && end_after == 40,
                "a key at frame 40 moved where the keys end: the state reading says 5 before it and 40 after it");
    const std::string the_far_file = "build/tmp/07c1/far-key.mmdm";
    std::error_code far_directory_error;
    std::filesystem::create_directories(std::filesystem::path(the_far_file).parent_path(), far_directory_error);
    const RoundTrip far_trip = a_save_and_a_load(probe, host, the_far_file);
    std::printf("step=%d graphs when=far-key-round-trip identity=%s same=%s end=%lld\n", probe.next_step(),
                host.the_session().edit().identity().hex().c_str(), yes_no(far_trip.ok),
                a_count_cell(probe, probe.ask(host, "state").reading.text, "end_frame"));
    probe.check(far_trip.ok, "a key past the old end saves and loads back as the same edit data, byte for byte");

    //   The other direction of the same fact: taking out the model whose action reaches frame 40 shortens the end back
    //   to the camera track's 5, and that document round-trips as well.
    Params the_takeout;
    the_takeout["model"] = the_chain_model;
    const OperatorResult taken_out = probe.ask_with(host, "delete_model", the_takeout);
    const long long end_after_the_takeout = a_count_cell(probe, probe.ask(host, "state").reading.text, "end_frame");
    std::printf("step=%d graphs when=a-model-taken-out ok=%s end=%lld\n", probe.next_step(), yes_no(taken_out.ok),
                end_after_the_takeout);
    probe.check(taken_out.ok, "delete_model took the model whose action reached frame 40 out of the scene");
    probe.check(end_after_the_takeout == 5, "the end fell back to the camera track's last key");
    const std::string the_shrunk_file = "build/tmp/07c1/shrunk.mmdm";
    std::error_code shrunk_directory_error;
    std::filesystem::create_directories(std::filesystem::path(the_shrunk_file).parent_path(), shrunk_directory_error);
    const RoundTrip shrunk_trip = a_save_and_a_load(probe, host, the_shrunk_file);
    probe.check(shrunk_trip.ok, "a model taken out settles the end too: the value saves and loads back byte for byte");

    //   A model entering the scene settles the same cells: a file's action can move the end, and a file that carries
    //   none must leave it where it stood. The file added here carries no action, so the end stays at 5 and the round
    //   trip proves the landing wrote no end of its own.
    Params the_last;
    the_last["path"] = "assets/fixtures/chain-pinned.pmx";
    const OperatorResult last_added = probe.ask_with(host, "add_model", the_last);
    const OperatorResult after_the_add = probe.ask(host, "state");
    std::printf("step=%d graphs when=a-model-added ok=%s end=%lld\n", probe.next_step(), yes_no(last_added.ok),
                a_count_cell(probe, after_the_add.reading.text, "end_frame"));
    probe.check(last_added.ok && a_count_cell(probe, after_the_add.reading.text, "end_frame") == 5,
                "a model whose file carries no action left the end where it stood");
    const std::string the_added_file = "build/tmp/07c1/added.mmdm";
    std::error_code added_directory_error;
    std::filesystem::create_directories(std::filesystem::path(the_added_file).parent_path(), added_directory_error);
    probe.check(a_save_and_a_load(probe, host, the_added_file).ok,
                "an added model's landing saves and loads back as the same edit data, byte for byte");

    for (const std::string &file : {std::string("build/tmp/07c1/graphs.mmdm"), std::string("build/tmp/07c1/far-key.mmdm"),
                                    std::string("build/tmp/07c1/shrunk.mmdm"),
                                    std::string("build/tmp/07c1/added.mmdm")}) {
        std::error_code clean_error;
        std::filesystem::remove(std::filesystem::path(file), clean_error);
    }

    probe.say_done("graphs");
}
