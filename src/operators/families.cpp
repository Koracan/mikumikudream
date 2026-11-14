#include "operators/families.h"

#include "operators/camera_family.h"
#include "operators/digest_family.h"
#include "operators/edit_writes.h"
#include "operators/export_family.h"
#include "operators/frame_family.h"
#include "operators/gesture_writes.h"
#include "operators/graph_family.h"
#include "operators/history_family.h"
#include "operators/ledger_family.h"
#include "operators/loaders_family.h"
#include "operators/picture.h"
#include "operators/rig_family.h"
#include "operators/row_model.h"
#include "operators/scene_family.h"
#include "operators/state_family.h"
#include "operators/view_writes.h"
#include "operators/writing_family.h"

namespace mmdm {
namespace operators {

void register_every_family() {
    register_the_state_family();
    register_the_rows_family();
    register_the_rig_family();
    register_the_digest_family();
    register_the_ledger_family();
    register_the_history_family();
    register_the_writing_family();
    register_the_loaders_family();
    register_the_scene_family();
    register_the_edit_writes_family();
    register_the_camera_family();
    register_the_graph_family();
    register_the_frame_family();
    register_the_view_writes();
    register_the_picture_family();
    register_the_gesture_writes();
    register_the_takeover_writes();
    register_the_export_family();
}

}
}
