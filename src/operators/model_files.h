#pragma once

#include "session/edit_data.h"
#include "core/edit_values.h"
#include "core/model_asset.h"

#include <memory>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The cells a caller knows about the model it is putting into a value: the file it comes from, and the record and
//   the halves that stand beside that file.
struct ModelFileCells {
    std::string path;
    std::string reference;
    std::string motion_source;
    std::vector<ProjectUnknownMember> unknown;
    InstanceTransform transform;
    MotionValue motion;
    GraphValue graph;
};

//   A model read from its own file: the asset behind it and the value that names that asset. The number a model
//   carries is the pool's business, so it is not here.
struct ModelFileRead {
    std::shared_ptr<const ModelAsset> asset;
    ModelValue model;
    std::string problem;
};

//   The one road from a model file to a model value: the file is read through the store's one asset cache, so a file
//   this run already parsed is parsed once however many models stand for it, and every caller that puts a model into a
//   value comes through here.
ModelFileRead the_model_a_file_holds(const ModelFileCells &cells);

}
}
