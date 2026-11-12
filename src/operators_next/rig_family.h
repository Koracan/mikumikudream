#pragma once

namespace mmdm {
namespace operators {

//   The rig family's one registration hook: the readings that answer a cell of the skeleton (its pose, its handles, its
//   constraint graph, what rebuilding it cost and its bones), none of which writes one of the three values.
void register_the_rig_family();

}
}
