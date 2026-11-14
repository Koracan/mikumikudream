#pragma once

namespace mmdm {
namespace operators {

//   The view writes' one registration hook: the ten calls whose answer carries the view and nothing else. A view write
//   has no delta - nothing here enters the undo history and nothing here enters a project file - so every one of them
//   takes the pure form and declares the same face.
void register_the_view_writes();

}
}
