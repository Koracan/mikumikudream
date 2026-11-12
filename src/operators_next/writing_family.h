#pragma once

namespace mmdm {
namespace operators {

//   The writing family's one registration hook: the calls that put something on disk or ask this run for a renderer,
//   and write none of the three values.
void register_the_writing_family();

}
}
