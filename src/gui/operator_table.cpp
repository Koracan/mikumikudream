#include "gui/operator_table.h"

#include "gui/image_decoder.h"
#include "gui/interface_operators.h"
#include "cpu_render/image_decode.h"
#include "cpu_render/interface_layer_renderers.h"
#include "cpu_render/renderer_registry.h"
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

//   渲染器那张表与算子表在同一处装：这一版程序有什么，两张表说的是同一件事的两半。cpu 那一格由渲染器库自带，
//   这里装的是界面层这一版多出来的那几格（gpu），于是 render_frame 的 device 一格与绘制那一步是同一个答案。
//   贴图解码器是同一件事的第三半：凡是没把那一种格式写进解码器的版本，遇到它就按名拒绝，而不是猜像素。
void install_the_renderers() {
    for (const cpu_render::Renderer &renderer : interface_layer_renderers())
        (void)cpu_render::RendererRegistry::instance().add(renderer);
    cpu_render::set_host_image_decoder(the_image_decoder());
}

void install_the_operators() {
    install_the_renderers();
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
