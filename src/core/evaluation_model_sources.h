#pragma once

#include "core/model_asset.h"

#include <vector>

namespace mmdm {

//   One model as an evaluation call reads it, aligned with the model index: the shared asset the skeleton, the
//   morphs and the vertices come from, the motion value that call samples, and the static transform it places the
//   model by. A caller builds this table per call out of what it owns and keeps none of it; nothing here is a
//   copy of a key table or of a pose.
struct EvaluationModelSource {
    const ModelAsset *asset = nullptr;
    const MotionValue *motion = nullptr;
    InstanceTransform transform;
    //   The number this model carries in its document: a candidate pose names the model by that number, not by the
    //   slot it happens to stand in.
    int model_identity = 0;
};

}
