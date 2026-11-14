#pragma once

namespace mmdm {
namespace operators {

//   The family of the frame cursor: the two calls that move where the session stands. The timeline machine's own
//   entrance, and the read that brings the world to the frame it lands on.
void register_the_frame_family();

}
}
