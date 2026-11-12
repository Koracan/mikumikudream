#pragma once

namespace mmdm {
namespace operators {

//   The digest family's one registration hook: the two names the content digest answers to, and the reading of the
//   timeline those bytes are laid out on. All three write none of the three values.
void register_the_digest_family();

}
}
