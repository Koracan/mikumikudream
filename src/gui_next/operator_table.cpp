#include "gui_next/operator_table.h"

#include "gui_next/interface_operators.h"
#include "operators_next/camera_family.h"
#include "operators_next/digest_family.h"
#include "operators_next/edit_writes.h"
#include "operators_next/export_family.h"
#include "operators_next/frame_family.h"
#include "operators_next/gesture_writes.h"
#include "operators_next/graph_family.h"
#include "operators_next/history_family.h"
#include "operators_next/ledger_family.h"
#include "operators_next/loaders_family.h"
#include "operators_next/picture.h"
#include "operators_next/rig_family.h"
#include "operators_next/row_model.h"
#include "operators_next/scene_family.h"
#include "operators_next/state_family.h"
#include "operators_next/view_writes.h"
#include "operators_next/writing_family.h"

namespace mmdm {
namespace gui {

void install_the_operators() {
    operators::register_the_state_family();
    operators::register_the_rows_family();
    operators::register_the_rig_family();
    operators::register_the_digest_family();
    operators::register_the_ledger_family();
    operators::register_the_history_family();
    operators::register_the_writing_family();
    operators::register_the_loaders_family();
    operators::register_the_scene_family();
    operators::register_the_edit_writes_family();
    operators::register_the_camera_family();
    operators::register_the_graph_family();
    operators::register_the_frame_family();
    operators::register_the_view_writes();
    operators::register_the_picture_family();
    operators::register_the_gesture_writes();
    operators::register_the_takeover_writes();
    operators::register_the_export_family();
    register_the_interface_operators();
}

}
}
