#pragma once

#include "core/model_asset.h"
#include "eval/ik_chains.h"

#include <string>

namespace mmdm {

//   Who writes the local of one node of one model, which is the one question a binding point is answered by: a node that
//   writes its own local can be bound, and a bone a chain solve or a physics write-back writes cannot. A name neither a
//   bone nor a planned controller names nothing at all, so it can carry no record either.
enum class NodeLocalWriter { Missing = 0, TheNodeItself, ItsControllerTrack, AnIkChain, ThePhysicsWriteBack };

NodeLocalWriter node_local_writer(const ModelAsset &asset, const PlannedControllers &planned, const std::string &name);

}
