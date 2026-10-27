#include "eval/operator_list.h"

#include "eval/dump_bones_operator.h"

namespace mmdm {

Operator make_camera_dump_operator();
Operator make_collapse_operator();
Operator make_eval_probe_operator();
Operator make_fk_to_ik_operator();
Operator make_ik_graph_from_model_operator();
Operator make_ik_takeover_operator();
Operator make_ik_takeover_probe_operator();
Operator make_internal_ik_operator();
Operator make_motion_delete_key_operator();
Operator make_motion_restore_morph_record_operator();
Operator make_motion_restore_record_operator();
Operator make_motion_set_key_operator();
Operator make_motion_set_morph_key_operator();
Operator make_physics_fast_path_probe_operator();

std::vector<Operator> eval_operators() {
    return {
        make_camera_dump_operator(),
        make_collapse_operator(),
        make_eval_probe_operator(),
        make_fk_to_ik_operator(),
        make_ik_graph_from_model_operator(),
        make_ik_takeover_operator(),
        make_ik_takeover_probe_operator(),
        make_internal_ik_operator(),
        make_motion_delete_key_operator(),
        make_motion_restore_morph_record_operator(),
        make_motion_restore_record_operator(),
        make_motion_set_key_operator(),
        make_motion_set_morph_key_operator(),
        dump_bones_headless_half(),
        make_physics_fast_path_probe_operator(),
    };
}

}
