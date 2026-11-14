#pragma once

namespace mmdm {
namespace operators {

//   The loading family's one registration hook: the calls that put a document into the session, either by making an
//   empty one or by reading the one a file holds.
void register_the_loaders_family();

}
}
