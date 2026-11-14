#pragma once

namespace mmdm {
namespace operators {

//   The family that writes the edit data and nothing else: keys, the two recorded keys the history holds, the
//   controller value, the profile and the physics cell. Each of the thirteen answers with the edit data and only that
//   cell, so each is a pure call of the three values.
void register_the_edit_writes_family();

}
}
