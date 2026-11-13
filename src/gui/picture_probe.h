#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The picture one beat of this window draws, written to a file: the same window, the same beat and the same widget a
//   person sees, with the calls this run was given run first. It is how a run reads the pixels the viewport drew
//   without looking at a screen, and what it answers with is the picture's own numbers.
int the_picture_written(int argc, char **argv, const std::string &path,
                        const std::vector<std::vector<std::string>> &calls);

}
}
