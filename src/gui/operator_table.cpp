#include "gui/operator_table.h"

#include "gui/image_decoder.h"
#include "gui/interface_operators.h"
#include "cpu_render/image_decode.h"
#include "cpu_render/interface_layer_renderers.h"
#include "cpu_render/renderer_registry.h"
#include "operators/camera_family.h"
#include "operators/digest_family.h"
#include "operators/edit_writes.h"
#include "operators/export_family.h"
#include "operators/frame_family.h"
#include "operators/gesture_writes.h"
#include "operators/graph_family.h"
#include "operators/history_family.h"
#include "operators/ik_chains_family.h"
#include "operators/ik_writes.h"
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
namespace gui {

//   The renderer table and the operator table are installed in the same place: what this build has is one fact with two
//   halves. The cpu renderer comes with its library; this installs the grid the interface layer adds (gpu), so render_frame's
//   device cell and the drawing step give the same answer. The image decoder is the third half: a build that does not
//   write that format into the decoder refuses it by name instead of guessing pixels.
void install_renderers() {
    for (const cpu_render::Renderer &renderer : interface_layer_renderers())
        (void)cpu_render::RendererRegistry::instance().add(renderer);
    cpu_render::set_host_image_decoder(image_decoder());
}

void install_operators() {
    install_renderers();
    operators::register_state_family();
    operators::register_rows_family();
    operators::register_rig_family();
    operators::register_digest_family();
    operators::register_ledger_family();
    operators::register_history_family();
    operators::register_ik_chains_family();
    operators::register_writing_family();
    operators::register_loaders_family();
    operators::register_scene_family();
    operators::register_edit_writes_family();
    operators::register_camera_family();
    operators::register_graph_family();
    operators::register_frame_family();
    operators::register_view_writes();
    operators::register_picture_family();
    operators::register_gesture_writes();
    operators::register_ik_writes();
    operators::register_export_family();
    register_interface_operators();
}

}
}
