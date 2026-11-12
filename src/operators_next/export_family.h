#pragma once

namespace mmdm {
namespace operators {

//   The export family's one registration hook: the three calls that share this layer's export table (the flight, the
//   progress of one, and the stop asked of one), and write none of the three values.
void register_the_export_family();

}
}
