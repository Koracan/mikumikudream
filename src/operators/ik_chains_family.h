#pragma once

namespace mmdm {
namespace operators {

//   The chains one model carries, read off the asset and the motion: neither a cell of the value nor anything the
//   edit data has to carry, so the reading fills the store's own cell and writes nothing.
void register_ik_chains_family();

}
}
