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

inline const char *warning_kind_name(WarningKind kind) {
    static constexpr const char *kNames[] = {
        "world-first-build",
        "world-rewound",
        "world-inputs-changed",
        "continue-without-world",
        "no-begin-frame",
        "bad-substep-range",
        "bad-step-seconds",
        "snapshot-ring-shape",
        "body-shape-skipped",
        "degenerate-box",
        "host-bone-missing",
        "mass-not-positive",
        "collision-group-out-of-range",
        "collision-mask-empty",
        "friction-not-finite",
        "restitution-not-finite",
        "linear-damping-not-finite",
        "angular-damping-not-finite",
        "linear-damping-clamped",
        "angular-damping-clamped",
        "write-back-not-finite",
        "joint-pair-invalid",
        "joint-body-skipped",
        "joint-type-mismatch",
        "joint-type-fallback",
        "joint-mapping-approximate",
    };
    static_assert(std::size(kNames) == static_cast<std::size_t>(WarningKind::kCount));
    return kNames[static_cast<std::size_t>(kind)];
}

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
