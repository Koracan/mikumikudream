#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   One item of this window the roster answers for: the name it is registered under, and the sentence saying what a
//   person sees there. The names are the whole list of what a run may ask for by name, so a rename is a change here.
struct KeyWidget {
    const char *name;
    const char *what;
};

const std::vector<KeyWidget> &the_key_widgets();

}
}
