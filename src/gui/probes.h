#pragma once

namespace mmdm {
namespace gui {

//   The one window this program builds to answer "can this machine draw at all": a plain window with one label, made
//   and measured in one go. It reads nothing of the session, and its answer is the sizes it got.
int the_self_test(int argc, char **argv);

}
}
