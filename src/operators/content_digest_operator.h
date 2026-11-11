#pragma once

#include "operators/registry.h"

namespace mmdm {
namespace session {

//  内容摘要那一份实现本身：算子表那一行与摘要那条读数问的都是它，两条路是同一层里的直接调用。
OperatorResult run_the_content_digest(const Params &params, const ReadingContext &ctx);

}
}
