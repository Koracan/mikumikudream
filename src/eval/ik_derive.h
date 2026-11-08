#pragma once

#include "core/model_asset.h"
#include "eval/internal_ik.h"

#include <cstddef>
#include <string>
#include <vector>

namespace mmdm {

struct IkDerivedChain {
    std::size_t ik_bone = 0;
    std::size_t target = 0;
    std::size_t links = 0;
    std::size_t limit_boxes = 0;
    int iterations = 0;
    std::string name;
};

struct IkDeriveReport {
    std::size_t ik_bones = 0;
    std::size_t constraints = 0;
    std::size_t links = 0;
    std::size_t limit_boxes = 0;
    std::vector<IkDerivedChain> chains;
};

bool ik_derive_constraints(const DeformSkeleton &skeleton, std::vector<IkConstraint> &out, IkDeriveReport &report,
                           std::string &error);

}
