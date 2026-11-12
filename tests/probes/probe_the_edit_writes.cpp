#include "probe_the_edit_writes.h"

#include "core/edit_data.h"
#include "core/log_line.h"
#include "operators_next/answer.h"
#include "operators_next/operator.h"
#include "operators_next/registry.h"
#include "session_next/view.h"
#include "session_next/view_write.h"
#include "probe.h"

#include <string>

using mmdm::EditData;
using mmdm::operators::AnswerWith;
using mmdm::operators::OperatorResult;
using mmdm::operators::Params;
using mmdm::session::EditStack;
using mmdm::session::View;

namespace {

//   The first name a refusal's own list spells: the two by-name refusals below hand the probe the bone and the morph
//   this model carries, so the probe names a bone and a morph without carrying a copy of the fixture's own names.
std::string the_first_name_listed(const std::string &text, const char *counted) {
    const std::string key = std::string(" ") + counted + ": '";
    const std::size_t at = text.find(key);
    if (at == std::string::npos)
        return std::string();
    const std::size_t from = at + key.size();
    const std::size_t to = text.find('\'', from);
    return to == std::string::npos ? std::string() : text.substr(from, to - from);
}

//   The one view cell this probe writes for itself: which model the selection stands on. The model's identity is only
//   known after add_model has landed, so the probe stands the selection on it with its own write, the same way it writes
//   the cursor; the key it deletes below is selected with the product's own select_key.
AnswerWith<View> the_selection_stands_on_the_first_model(const Params &, const EditData &edit, const View &view,
                                                         const EditStack &) {
    AnswerWith<View> answer;
    answer.view() = view;
    if (edit.model_at(0) == nullptr)
        return answer;
    const int identity = edit.model_at(0)->model_identity();
    const mmdm::session::Selection selection =
        mmdm::session::the_selection_on_the_model(view.selection(), identity);
    answer.view() = mmdm::session::write_the_selection(view, selection);
    return answer;
}

}

//   The edit-writes probe: one project with the chain fixture in it, then every one of the thirteen write doors once.
//   Each call is read on its own three cells - the edit data moved, the view and the history cell did not - and the
//   refusals are read the same way: a call refused by name leaves the value byte for byte where it stood.
void probe_the_edit_writes(Probe &probe) {
    mmdm::host::SessionHost host{Session(EditData(), View(), EditStack())};
    probe.say_a_new_host("edit-writes", host.the_session());

    //   Twelve doors write the edit data alone; delete_key writes the edit data and the view (it clears the selected
    //   key), and its face says so because the face is read off the answer type.
    struct Face {
        const char *name;
        bool view;
    };
    for (const Face &one : {Face{"delete_key", true}, Face{"keypose", false}, Face{"motion_delete_camera_key", false},
                            Face{"motion_delete_key", false}, Face{"motion_restore_morph_record", false},
                            Face{"motion_restore_record", false}, Face{"motion_set_camera_key", false},
                            Face{"motion_set_key", false}, Face{"motion_set_morph_key", false},
                            Face{"set_controller_value", false}, Face{"set_key_curve", false},
                            Face{"set_profile", false}, Face{"switch_physics", false}}) {
        const mmdm::operators::Operator *registered = mmdm::operators::Registry::instance().find(one.name);
        const bool there = registered != nullptr;
        const mmdm::operators::Writes face = there ? registered->declaration.writes : mmdm::operators::Writes{};
        std::printf("face name=%s document=%s view=%s history=%s\n", one.name, yes_no(face.document),
                    yes_no(face.view), yes_no(face.history));
        probe.check(there && face.document && face.view == one.view && !face.history,
                    std::string("the face of '") + one.name + "' writes " +
                        (one.view ? "the edit data and the view, and no history" : "the edit data and nothing else"));
    }

    {
        mmdm::operators::OperatorDoor::Scope the_script;

        //   One call, one reading: the edit data moved, and the two cells this family does not write are byte for byte
        //   the ones they were.
        const auto the_write_moves_the_value = [&](const char *name, const Params &params) {
            const std::string view_before = host.the_session().view().identity().hex();
            const std::string edit_before = host.the_session().edit().identity().hex();
            const std::string history_before = host.the_session().history().history_cell_identity().hex();
            const OperatorResult answer = probe.ask_with(host, name, params);
            const bool moved = host.the_session().edit().identity().hex() != edit_before;
            const bool view_still = host.the_session().view().identity().hex() == view_before;
            const bool history_still = host.the_session().history().history_cell_identity().hex() == history_before;
            std::printf("step=%d edit-writes when=%s ok=%s moved=%s view_still=%s history_still=%s edit_before=%s"
                        " edit_after=%s\n",
                        probe.next_step(), name, yes_no(answer.ok && !answer.refused), yes_no(moved),
                        yes_no(view_still), yes_no(history_still), edit_before.substr(0, 16).c_str(),
                        probe.identity_prefix(host.the_session().edit().identity()).c_str());
            probe.check(answer.ok && !answer.refused, std::string("'") + name + "' ran and did not refuse");
            probe.check(moved, std::string("'") + name + "' moved the edit data");
            probe.check(view_still, std::string("'") + name + "' left the view's identity alone");
            probe.check(history_still, std::string("'") + name + "' left the history cell alone");
            return answer;
        };
        //   The one door of the family whose face carries the view too: the edit data moves, the view moves with it
        //   (the selected key goes), and the history cell does not.
        const auto the_write_moves_two_cells = [&](const char *name, const Params &params) {
            const std::string view_before = host.the_session().view().identity().hex();
            const std::string edit_before = host.the_session().edit().identity().hex();
            const std::string history_before = host.the_session().history().history_cell_identity().hex();
            const bool selected_before = host.the_session().view().selection().key.present;
            const OperatorResult answer = probe.ask_with(host, name, params);
            const bool moved = host.the_session().edit().identity().hex() != edit_before;
            const bool view_moved = host.the_session().view().identity().hex() != view_before;
            const bool history_still = host.the_session().history().history_cell_identity().hex() == history_before;
            const bool selected_after = host.the_session().view().selection().key.present;
            std::printf("step=%d edit-writes when=%s ok=%s moved=%s view_moved=%s history_still=%s selected_key=%s->%s"
                        " edit_before=%s edit_after=%s\n",
                        probe.next_step(), name, yes_no(answer.ok && !answer.refused), yes_no(moved),
                        yes_no(view_moved), yes_no(history_still), selected_before ? "held" : "empty",
                        selected_after ? "held" : "empty", edit_before.substr(0, 16).c_str(),
                        probe.identity_prefix(host.the_session().edit().identity()).c_str());
            probe.check(answer.ok && !answer.refused, std::string("'") + name + "' ran and did not refuse");
            probe.check(moved, std::string("'") + name + "' moved the edit data");
            probe.check(view_moved, std::string("'") + name + "' moved the view, which is the second cell its face names");
            probe.check(history_still, std::string("'") + name + "' left the history cell alone");
            probe.check(selected_before && !selected_after,
                        "the key the view had selected is cleared once the key it named is gone");
            return answer;
        };
        const auto the_refusal_leaves_the_value = [&](const char *name, const Params &params) {
            const std::string edit_before = host.the_session().edit().identity().hex();
            const OperatorResult answer = probe.ask_with(host, name, params);
            const bool same = host.the_session().edit().identity().hex() == edit_before;
            std::printf("step=%d edit-writes when=refused-%s refused=%s same=%s\n", probe.next_step(), name,
                        yes_no(answer.refused), yes_no(same));
            probe.check(answer.refused && same, std::string("a refused '") + name + "' left the edit data as it was");
            return answer;
        };

        probe.ask(host, "new_project");
        Params the_model_file;
        the_model_file["path"] = "assets/fixtures/chain-hang.pmx";
        probe.ask_with(host, "add_model", the_model_file);
        probe.ask(host, "instrument_stand_on_the_first_model");

        //   Five refusals by name: a bone this model does not carry, a morph it does not carry, a profile nobody has, a
        //   camera frame with no key and a curve on a frame with no key. The first two hand the probe the names it
        //   uses below, out of the refusal's own list.
        Params no_such_bone;
        no_such_bone["bone"] = "no-such-bone";
        no_such_bone["frame"] = "10";
        no_such_bone["translation"] = "0,0,0";
        const OperatorResult refused_bone = the_refusal_leaves_the_value("motion_set_key", no_such_bone);
        const std::string bone = the_first_name_listed(refused_bone.refusal, "bones");
        Params no_such_morph;
        no_such_morph["morph"] = "no-such-morph";
        no_such_morph["frame"] = "20";
        no_such_morph["weight"] = "0.5";
        const OperatorResult refused_morph = the_refusal_leaves_the_value("motion_set_morph_key", no_such_morph);
        const std::string morph = the_first_name_listed(refused_morph.refusal, "morph(s)");
        Params no_such_profile;
        no_such_profile["profile"] = "no-such-profile";
        the_refusal_leaves_the_value("set_profile", no_such_profile);
        Params no_camera_key;
        no_camera_key["frame"] = "99";
        the_refusal_leaves_the_value("motion_delete_camera_key", no_camera_key);
        Params no_curve_key;
        no_curve_key["bone"] = bone;
        no_curve_key["frame"] = "99";
        no_curve_key["channel"] = "rotation";
        no_curve_key["curve"] = "10,20,30,40";
        the_refusal_leaves_the_value("set_key_curve", no_curve_key);
        probe.check(!bone.empty(), "the refusal of a bone name lists the bones this model carries");
        probe.check(!morph.empty(), "the refusal of a morph name lists the morphs this model carries");

        //   The two recorded keys refuse by name when there is no recorded value to read: no step above the one this
        //   session stands on yet, so nothing has been recorded. A refusal is a reading too: the value stands still.
        Params no_step_yet;
        no_step_yet["bone"] = bone;
        no_step_yet["frame"] = "10";
        the_refusal_leaves_the_value("motion_restore_record", no_step_yet);
        Params no_step_yet_morph;
        no_step_yet_morph["morph"] = morph;
        no_step_yet_morph["frame"] = "20";
        the_refusal_leaves_the_value("motion_restore_morph_record", no_step_yet_morph);

        Params the_key;
        the_key["bone"] = bone;
        the_key["frame"] = "10";
        the_key["translation"] = "1,2,3";
        the_key["rotation"] = "0,0,0,1";
        the_write_moves_the_value("motion_set_key", the_key);

        Params the_curve;
        the_curve["bone"] = bone;
        the_curve["frame"] = "10";
        the_curve["channel"] = "rotation";
        the_curve["curve"] = "10,20,30,40";
        the_write_moves_the_value("set_key_curve", the_curve);

        Params the_controller;
        the_controller["name"] = bone;
        the_controller["frame"] = "12";
        the_controller["position"] = "4,5,6";
        the_write_moves_the_value("set_controller_value", the_controller);

        //   The pose this frame stands on is pinned BETWEEN the two keys around it: frame 10 carries (1,2,3) and frame
        //   12 carries (4,5,6), so the numbers the answer names below can only come from this motion's own sampling at
        //   frame 11 and from nowhere else - a copy of a neighbour would be one of those two, and neither is (2.5,...).
        Params the_pose;
        the_pose["bone"] = bone;
        the_pose["frame"] = "11";
        the_write_moves_the_value("keypose", the_pose);

        Params the_camera_key;
        the_camera_key["frame"] = "30";
        the_camera_key["look_at"] = "0,10,0";
        the_camera_key["angle"] = "0,0,0";
        the_camera_key["distance"] = "-30";
        the_camera_key["fov"] = "30";
        the_camera_key["perspective"] = "on";
        the_write_moves_the_value("motion_set_camera_key", the_camera_key);

        Params the_camera_delete;
        the_camera_delete["frame"] = "30";
        the_write_moves_the_value("motion_delete_camera_key", the_camera_delete);

        //   The one cell switch_physics writes is the document's own physics cell: read before and after, and the
        //   profile's name is the real name on both sides (the switch never writes a name of its own).
        const std::string state_before = probe.ask(host, "state").reading.text;
        const bool physics_before = probe.truth_cell(state_before, "physics");
        Params the_physics;
        the_physics["on"] = "off";
        the_write_moves_the_value("switch_physics", the_physics);
        const std::string state_after = probe.ask(host, "state").reading.text;
        const bool physics_after = probe.truth_cell(state_after, "physics");
        std::printf("step=%d edit-writes when=physics before=%s after=%s profile_before=%s profile_after=%s\n",
                    probe.next_step(), yes_no(physics_before), yes_no(physics_after),
                    probe.text_cell(state_before, "profile").c_str(), probe.text_cell(state_after, "profile").c_str());
        probe.check(physics_before && !physics_after, "switch_physics off turned the document's physics cell off");
        probe.check(probe.text_cell(state_before, "profile") == probe.text_cell(state_after, "profile"),
                    "switch_physics left the profile's name exactly as it stood");

        Params the_profile;
        the_profile["profile"] = "stable";
        the_write_moves_the_value("set_profile", the_profile);

        Params the_morph_key;
        the_morph_key["morph"] = morph;
        the_morph_key["frame"] = "20";
        the_morph_key["weight"] = "0.5";
        the_write_moves_the_value("motion_set_morph_key", the_morph_key);

        //   One step of the history, so the two recorded keys have a value to be read out of: the record of a key is
        //   the key the value one step back carries.
        std::printf("step=%d edit-writes when=checkpoint depth=%zu cursor=%zu\n", probe.next_step(),
                    host.the_session().history().depth(), host.the_session().history().cursor());
        probe.ask(host, "push_checkpoint");

        Params the_bone_delete;
        the_bone_delete["bone"] = bone;
        the_bone_delete["frame"] = "10";
        the_write_moves_the_value("motion_delete_key", the_bone_delete);

        Params the_bone_record;
        the_bone_record["bone"] = bone;
        the_bone_record["frame"] = "10";
        the_write_moves_the_value("motion_restore_record", the_bone_record);

        //   A frame neither the value nor the recorded value holds: the refusal is the other half of "the record is
        //   what the value one step back carries".
        Params no_recorded_key;
        no_recorded_key["bone"] = bone;
        no_recorded_key["frame"] = "40";
        the_refusal_leaves_the_value("motion_restore_record", no_recorded_key);

        //   The morph key is deleted the way the window deletes it: the key the view has selected, selected here with
        //   the product's own select_key.
        Params the_selection;
        the_selection["row"] = mmdm::session::RowIdentity{mmdm::session::RowKind::Morph, 0, std::string(), 0}.text();
        the_selection["frame"] = "20";
        probe.ask_with(host, "select_key", the_selection);
        the_write_moves_two_cells("delete_key", Params());

        Params the_morph_record;
        the_morph_record["morph"] = morph;
        the_morph_record["frame"] = "20";
        the_write_moves_the_value("motion_restore_morph_record", the_morph_record);
    }

    probe.say_done("edit-writes");
}

//   The one view cell this probe writes for itself, registered as an instrument door beside the other families' own:
//   which model the selection stands on.
void register_the_edit_writes_doors() {
    mmdm::operators::Operator stand_on_the_model{"instrument_stand_on_the_first_model",
                                                 mmdm::operators::OperatorVisibility::Internal};
    stand_on_the_model.set_the_implementation(the_selection_stands_on_the_first_model);
    stand_on_the_model.summary = "the instrument's own write of the view: the selection stands on the first model";
    mmdm::operators::add_operator(stand_on_the_model);
}
