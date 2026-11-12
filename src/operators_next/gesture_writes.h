#pragma once

namespace mmdm {
namespace operators {

//   The five write doors a gesture makes: the three numbers the properties panel types (one pose component, one number of
//   the scene camera's framing, one morph weight), and the two rules the gizmo machine already carries (one frame taken
//   over, every controller a graph drives folded into plain FK).

//   The parameter help of "which model this call is about", spelled once for the family: it is a promise the interface
//   table reads, and two spellings of it would be two promises.
inline constexpr const char *kModelNamedHelp =
    "which model this call is about, by the identity the readings report (#3); left out (or None) means the model this"
    " session is on. A position is not an identity, and a name no model of this scene carries is refused by name";

void register_the_gesture_writes();
void register_the_takeover_writes();

}
}
