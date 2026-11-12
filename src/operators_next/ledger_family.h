#pragma once

namespace mmdm {
namespace operators {

//   The ledger family's one registration hook: the account of this layer's own store and the call that moves the cap it
//   settles to. Neither writes any of the three values.
void register_the_ledger_family();

}
}
