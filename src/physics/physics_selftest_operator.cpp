#include "core/flag_scope.h"
#include "operators/registry.h"
#include "physics/physics_profile.h"
#include "physics/physics_text.h"

#include <cstdio>
#include <cstdlib>
#include <memory>
#include <string>
#include <vector>

#include <btBulletDynamicsCommon.h>

static_assert(BT_BULLET_VERSION == 276, "physics_selftest is only meaningful on the vendored Bullet 2.76");

namespace mmdm {
namespace {

constexpr int kFrames = 90;
constexpr int kDefaultSubsteps = 2;
constexpr int kMinSubsteps = 1;
constexpr int kMaxSubsteps = 64;
constexpr float kFrameRate = 30.0f;
constexpr float kGravityY = -9.8f * 10.0f;
constexpr float kHalfHeight = 0.5f;
constexpr float kStartY = 10.0f;

struct Checker {
    std::vector<std::string> lines;
    bool ok = true;

    void check(const std::string& what, bool passed) {
        lines.push_back(log_line(passed ? LogLevel::Ok : LogLevel::Fail, what));
        if (!passed) ok = false;
    }
};

btRigidBody* addBox(btDynamicsWorld& world, btCollisionShape* shape, btScalar mass,
                    const btVector3& pos, btScalar linear_damping, btScalar angular_damping) {
    btVector3 inertia(0.0f, 0.0f, 0.0f);
    if (mass > 0.0f) shape->calculateLocalInertia(mass, inertia);
    btTransform transform;
    transform.setIdentity();
    transform.setOrigin(pos);
    btRigidBody::btRigidBodyConstructionInfo info(mass, new btDefaultMotionState(transform), shape, inertia);
    info.m_linearDamping = linear_damping;
    info.m_angularDamping = angular_damping;
    info.m_additionalDamping = true;
    info.m_restitution = 0.0f;
    info.m_friction = 0.0f;
    btRigidBody* body = new btRigidBody(info);
    world.addRigidBody(body);
    return body;
}

bool parse_int(const std::string& text, int& out) {
    if (text.empty()) return false;
    char* end = nullptr;
    const long v = std::strtol(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0' || v < kMinSubsteps || v > kMaxSubsteps) return false;
    out = static_cast<int>(v);
    return true;
}

}

Operator make_physics_selftest_operator() {
    Operator op{"physics_selftest", {kWayExecute, false,
                                     false, OperatorVisibility::Visible}};
    op.summary = "self-check: one body drops and comes to rest under MMD gravity";
    op.params = {
        {"profile", false,
         "accepted but ignored: this self check always runs its built-in recipe and never reads a profile file, whatever value is given. Use bake, export_abc, dump_bones or physics_probe when a named profile has to be resolved", "", ParamType::Text},
        {"substeps", false,
         "substeps per 30fps frame (1..64, default 2): dt = 1/(30*N)", "", ParamType::Integer},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        Checker c;

        int substeps = kDefaultSubsteps;
        if (const auto it = params.find("substeps"); it != params.end()) {
            if (!parse_int(it->second, substeps)) {
                char msg[192];
                std::snprintf(msg, sizeof(msg),
                              "--substeps must be an integer in [%d, %d] (substeps per 30fps frame), got: %s",
                              kMinSubsteps, kMaxSubsteps, it->second.c_str());
                return {false, {log_line(LogLevel::Fail, msg)}};
            }
        }
        c.lines.push_back(log_line(
            LogLevel::Info,
            "world: physics_selftest is its own independent world -- a compiled-in recipe (frame_rate=30, "
            "gravity=(0, -98, 0), default N=2, its own 50x1x50 ground box and two unit boxes at y=10) that reads "
            "NO profile file. It is not the world bake / dump_bones / export_abc / physics_probe drive; use those "
            "when a named profile has to be resolved."));

        std::string profile_name = "builtin-mmd";
        const auto profile_it = params.find("profile");
        if (profile_it != params.end()) {
            const std::string* requested = &profile_it->second;
            const PhysicsProfileLoad loaded = resolve_physics_profile(*requested);
            if (loaded.ok()) {
                const bool substeps_given = params.find("substeps") != params.end();
                std::vector<std::string> conflicts;
                if (loaded.profile.frame_rate != kFrameRate) {
                    conflicts.push_back("frame_rate=" +
                                        std::to_string(static_cast<double>(loaded.profile.frame_rate)) +
                                        " (the compiled-in recipe is 30)");
                }
                if (loaded.profile.gravity.x != 0.0f || loaded.profile.gravity.y != kGravityY ||
                    loaded.profile.gravity.z != 0.0f) {
                    conflicts.push_back(format_text(
                        "gravity=(%g, %g, %g) (the compiled-in recipe is (0, %g, 0))",
                        static_cast<double>(loaded.profile.gravity.x),
                        static_cast<double>(loaded.profile.gravity.y),
                        static_cast<double>(loaded.profile.gravity.z), static_cast<double>(kGravityY)));
                }
                if (!substeps_given && loaded.profile.substeps != kDefaultSubsteps) {
                    conflicts.push_back("default N=" + std::to_string(loaded.profile.substeps) +
                                        " (the compiled-in recipe is 2)");
                }
                if (!conflicts.empty()) {
                    std::string message =
                        "physics_selftest: --profile '" + *requested +
                        "' resolves to a profile this self check cannot honor: it is an independent world with a "
                        "compiled-in recipe and reads no profile file, so that profile would change the physics "
                        "while this run would keep reporting the built-in numbers. Conflicting field(s): ";
                    for (std::size_t i = 0; i < conflicts.size(); ++i) {
                        if (i != 0) message += "; ";
                        message += conflicts[i];
                    }
                    message += ". Use bake / dump_bones / export_abc / physics_probe when a named profile has to be "
                               "resolved -- or drop --profile to run this self check as it is";
                    c.lines.push_back(log_line(LogLevel::Fail, message));
                    return {false, c.lines};
                }
            }
        }
        if (const std::string warning = physics_selftest_profile_warning(params); !warning.empty()) {
            c.lines.push_back(log_line(LogLevel::Warn, warning));
        }

        const float dt = 1.0f / (kFrameRate * static_cast<float>(substeps));
        const int steps = kFrames * substeps;

        char buf[256];
        std::snprintf(buf, sizeof(buf),
                      "profile=%s gravity=(0, %.1f, 0) frames=%d @%.0ffps substeps N=%d dt=1/(30*%d) steps=%d",
                      profile_name.c_str(), static_cast<double>(kGravityY), kFrames,
                      static_cast<double>(kFrameRate), substeps, substeps, steps);
        c.lines.push_back(log_line(LogLevel::Info, buf));
        std::snprintf(buf, sizeof(buf), "dt=%.9f s (= 1/%d), simulated %.3f s total",
                      static_cast<double>(dt), 30 * substeps, static_cast<double>(steps) * static_cast<double>(dt));
        c.lines.push_back(log_line(LogLevel::Info, buf));

        {
            btDefaultCollisionConfiguration config;
            btCollisionDispatcher dispatcher(&config);
            btDbvtBroadphase broadphase;
            btSequentialImpulseConstraintSolver solver;
            btDiscreteDynamicsWorld world(&dispatcher, &broadphase, &solver, &config);
            world.setGravity(btVector3(0.0f, kGravityY, 0.0f));

            auto ground_shape = std::make_unique<btBoxShape>(btVector3(50.0f, 1.0f, 50.0f));
            auto unit_shape = std::make_unique<btBoxShape>(btVector3(kHalfHeight, kHalfHeight, kHalfHeight));
            addBox(world, ground_shape.get(), 0.0f, btVector3(0.0f, -1.0f, 0.0f), 0.5f, 0.5f);

            btRigidBody* falling = addBox(world, unit_shape.get(), 1.0f,
                                          btVector3(-2.0f, kStartY, 0.0f), 0.0f, 0.0f);
            btRigidBody* damped = addBox(world, unit_shape.get(), 1.0f,
                                         btVector3(2.0f, kStartY, 0.0f), 1.0f, 2.0f);

            c.check("bullet 2.76 linked (BT_BULLET_VERSION=276)", BT_BULLET_VERSION == 276);
            std::snprintf(buf, sizeof(buf), "angularDamping 2.0 clamped to 1.0 (stored %.6f)",
                          static_cast<double>(damped->getAngularDamping()));
            c.check(buf, damped->getAngularDamping() == 1.0f);
            std::snprintf(buf, sizeof(buf), "linearDamping 1.0 passes the clamp unchanged (stored %.6f)",
                          static_cast<double>(damped->getLinearDamping()));
            c.check(buf, damped->getLinearDamping() == 1.0f);

            double y_before_last = falling->getWorldTransform().getOrigin().y();
            double y_falling = y_before_last;
            for (int i = 0; i < steps; ++i) {
                y_before_last = falling->getWorldTransform().getOrigin().y();
                world.stepSimulation(dt, 1, dt);
                y_falling = falling->getWorldTransform().getOrigin().y();
            }
            const double y_damped = damped->getWorldTransform().getOrigin().y();
            const double vy_falling = falling->getLinearVelocity().y();
            const double vy_damped = damped->getLinearVelocity().y();

            std::snprintf(buf, sizeof(buf), "final y: falling=%.6f (vy=%.6f) damped=%.6f (vy=%.6f)",
                          y_falling, vy_falling, y_damped, vy_damped);
            c.lines.push_back(log_line(LogLevel::Info, buf));

            std::snprintf(buf, sizeof(buf), "damping 0 body fell under MMD gravity (y=%.6f < %.1f)",
                          y_falling, static_cast<double>(kStartY) - 1.0);
            c.check(buf, y_falling < kStartY - 1.0);

            std::snprintf(buf, sizeof(buf),
                          "damping 0 body rests at y ~ half height (%.6f in [%.2f, %.2f])",
                          y_falling, 0.3, 0.7);
            c.check(buf, y_falling > 0.3 && y_falling < 0.7);

            std::snprintf(buf, sizeof(buf), "damping 0 body came to rest (|vy|=%.6f < 1e-4, |dy|=%.6f < 1e-4)",
                          vy_falling, y_falling - y_before_last);
            c.check(buf, vy_falling < 1e-4 && vy_falling > -1e-4 &&
                         y_falling - y_before_last < 1e-4 && y_falling - y_before_last > -1e-4);

            std::snprintf(buf, sizeof(buf), "damping 1.0 body is frozen in place (y=%.6f)", y_damped);
            c.check(buf, y_damped == static_cast<double>(kStartY) && vy_damped == 0.0);

        }

        c.lines.push_back(log_line(c.ok ? LogLevel::Ok : LogLevel::Fail,
                                   c.ok ? "physics_selftest: all checks passed"
                                        : "physics_selftest: FAILED"));
        return {c.ok, c.lines};
    };
    return op;
}

}
