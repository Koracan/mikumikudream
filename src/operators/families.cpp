#include "operators/families.h"

#include "operators/bone_world_family.h"
#include "operators/camera_family.h"
#include "operators/crossings_family.h"
#include "operators/curve_plot_family.h"
#include "operators/digest_family.h"
#include "operators/edit_writes.h"
#include "operators/external_parents.h"
#include "operators/export_family.h"
#include "operators/frame_family.h"
#include "operators/gesture_writes.h"
#include "operators/history_family.h"
#include "operators/ik_chains_family.h"
#include "operators/ik_driving.h"
#include "operators/ik_snapshot.h"
#include "operators/ik_solve.h"
#include "operators/ik_writes.h"
#include "operators/json_echo.h"
#include "operators/key_reads.h"
#include "operators/ledger_family.h"
#include "operators/loaders_family.h"
#include "operators/picture.h"
#include "operators/pose_cells.h"
#include "operators/rig_family.h"
#include "operators/row_model.h"
#include "operators/scene_family.h"
#include "operators/state_family.h"
#include "operators/view_reads.h"
#include "operators/view_writes.h"
#include "operators/viewport_steps.h"
#include "operators/writing_family.h"

namespace mmdm {
namespace operators {

void register_every_family() {
    register_state_family();
    register_rows_family();
    register_rig_family();
    register_digest_family();
    register_ledger_family();
    register_history_family();
    register_ik_chains_family();
    register_ik_driving();
    register_writing_family();
    register_loaders_family();
    register_scene_family();
    register_edit_writes_family();
    register_key_reads_family();
    register_curve_plot_family();
    register_camera_family();
    register_frame_family();
    register_view_writes();
    register_view_reads_family();
    register_picture_family();
    register_gesture_writes();
    register_pose_cells_family();
    register_ik_writes();
    register_external_parents();
    register_ik_snapshot();
    register_ik_solve();
    register_export_family();
    register_crossings_family();
    register_bone_world_family();
    register_json_echo();
    register_viewport_steps_family();
}

}
}
