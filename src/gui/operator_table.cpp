import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.operator_values;
import mmdm.session;

#include "gui/operator_table.h"

#include "gui/image_decoder.h"
#include "cpu_render/interface_layer_renderers.h"
import mmdm.operators;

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
    (void)operators::OperatorTable::instance();
}

}
}
