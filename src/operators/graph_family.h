#pragma once

namespace mmdm {
namespace operators {

//   The two derivations of a model's constraint graph: the half its own PMX IK carries, and that half plus the
//   constraints a controller plan generates. Both fill this layer's store and answer a reading; neither writes a value.
void register_the_graph_family();

}
}
