#include "gui/operator_table.h"

#include "gui/image_decoder.h"
#include "gui/interface_operators.h"
#include "cpu_render/image_decode.h"
#include "cpu_render/interface_layer_renderers.h"
#include "cpu_render/renderer_registry.h"
#include "operators/families.h"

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
    adopt_image_allocation_limit();
}

void install_operators() {
    install_renderers();
    operators::register_every_family();
    register_interface_operators();
}

}
}
