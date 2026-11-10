#pragma once

#include "core/edit_data.h"
#include "core/edit_delta.h"

#include <vector>

namespace mmdm {

//  这一次调用落下的一笔：新的编辑数据，与这一笔的账。一次调用可以落几笔（一条骨键之后丢掉同名的控制器轨
//  是两笔，两个 delta），顺序就是落下的顺序。
struct TheEditThisCall {
    EditData value;
    EditDelta delta;
};

using TheEdits = std::vector<TheEditThisCall>;

}
