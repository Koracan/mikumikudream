#pragma once

namespace mmdm {
namespace operators {

//   Every family this layer ships, registered through its own hook: a front end that adds nothing of its own takes the
//   whole table by this one call, and adding a family is one line in the implementation and nothing else.
void register_every_family();

}
}
