#pragma once

#include <compare>
#include <cstddef>
#include <iterator>

namespace mmdm {

//   What a world build warns about, one kind per distinct thing said. A kind is an identity and never a text: one
//   warning is a kind plus the model and the body or joint it is about, and a sentence is written only when the
//   warning is handed over.
enum class WarningKind {
    WorldFirstBuild,
    WorldRewound,
    WorldInputsChanged,
    ContinueWithoutWorld,
    NoBeginFrame,
    BadSubstepRange,
    BadStepSeconds,
    SnapshotRingShape,
    BodyShapeSkipped,
    BoxDegenerate,
    HostBoneMissing,
    MassNotPositive,
    CollisionGroupOutOfRange,
    CollisionMaskEmpty,
    FrictionNotFinite,
    RestitutionNotFinite,
    LinearDampingNotFinite,
    AngularDampingNotFinite,
    LinearDampingClamped,
    AngularDampingClamped,
    WriteBackNotFinite,
    JointPairInvalid,
    JointBodySkipped,
    JointTypeMismatch,
    JointTypeFallback,
    JointMappingApproximate,
    kCount,
};

//   One warning's identity: the kind and what it is about, the model and that model's rigid body or joint. A note
//   about the world itself is about no model, so it is one warning per kind.
struct WarningKey {
    WarningKind kind = WarningKind::kCount;
    int model = -1;
    int index = -1;

    static WarningKey world(WarningKind kind) { return WarningKey{kind, -1, -1}; }
    static WarningKey body(WarningKind kind, std::size_t model, int rigid_body) {
        return WarningKey{kind, static_cast<int>(model), rigid_body};
    }
    static WarningKey joint(WarningKind kind, std::size_t model, int joint_index) {
        return WarningKey{kind, static_cast<int>(model), joint_index};
    }

    auto operator<=>(const WarningKey &) const = default;
};

}
