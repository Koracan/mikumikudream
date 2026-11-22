#pragma once

namespace mmdm {
namespace operators {

//   The four readings of a key: one bone key and a range of them, and one key of the scene's own camera track and a
//   range of those. Each answers the fields the key's own write will take, and none of them writes a value.
void register_key_reads_family();

}
}
