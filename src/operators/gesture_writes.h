#pragma once

namespace mmdm {
namespace operators {

//   The parameter help of "which model this call is about", spelled once for the family: it is a promise the interface
//   table reads, and two spellings of it would be two promises.
inline constexpr const char *kModelNamedHelp =
    "which model this call is about, by the identity the readings report (#3); left out (or None) means the model this"
    " session is on. A position is not an identity, and a name no model of this scene carries is refused by name";

}
}
