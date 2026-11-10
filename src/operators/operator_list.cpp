#include "operators/operator_list.h"

#include "operators/session_operator_list.h"

#include <utility>
#include <vector>

namespace mmdm {

Operator make_camera_set_key_operator();
Operator make_ik_takeover_operator();
Operator make_motion_delete_camera_key_operator();
Operator make_motion_delete_key_operator();
Operator make_motion_restore_morph_record_operator();
Operator make_motion_restore_record_operator();
Operator make_motion_set_key_operator();
Operator make_motion_set_morph_key_operator();

std::vector<Operator> operator_implementations() {
    std::vector<Operator> out = {
        make_camera_set_key_operator(),
        make_ik_takeover_operator(),
        make_motion_delete_camera_key_operator(),
        make_motion_delete_key_operator(),
        make_motion_restore_morph_record_operator(),
        make_motion_restore_record_operator(),
        make_motion_set_key_operator(),
        make_motion_set_morph_key_operator(),
    };
    for (Operator &op : session::session_operators())
        out.push_back(std::move(op));
    return out;
}

}
