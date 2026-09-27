// physics_selftest 算子（票 01）：把 .dsh\spike\smoke.cpp 验证过的配方搬进 CLI，
// 让「vendored Bullet 2.76 + MMD 物理约定」这件事有一个可重复、可断言的入口。
//
// 配方要点（只读参考：D:\Koracan\source\cpp\mikumikudream\.dsh\spike\smoke.cpp）：
//   * MMD 重力 = (0, -9.8*10, 0)
//   * 每个刚体 additionalDamping = true、restitution = 0、friction = 0（hutao.pmx 的取值）
//   * 固定步长 dt = 1/60，逐子步调 stepSimulation(dt, 1, dt)，绝不用 Bullet 自己的累加器
//   * 阻尼越界值由 btRigidBody::setDamping 夹到 [0,1]（2.76 就有这个行为）
#include "operators/registry.h"

#include <cstdio>
#include <cstdlib>
#include <memory>
#include <string>
#include <vector>

#include <btBulletDynamicsCommon.h>

static_assert(BT_BULLET_VERSION == 276, "physics_selftest 只在 vendored Bullet 2.76 上有意义");

namespace mmdm {
namespace {

constexpr int kDefaultSubsteps = 180;  // 3 秒 @60Hz，足够落到地面并静止
constexpr float kGravityY = -9.8f * 10.0f;
constexpr float kHalfHeight = 0.5f;    // 单位刚体半高
constexpr float kStartY = 10.0f;

struct Checker {
    std::vector<std::string> lines;
    bool ok = true;

    void check(const std::string& what, bool passed) {
        lines.push_back(log_line(passed ? LogLevel::Ok : LogLevel::Fail, what));
        if (!passed) ok = false;
    }
};

// 把刚体加到世界里；参数照 MMD 的胶水层（additionalDamping / restitution 0 / friction 0）。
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
    if (end == nullptr || *end != '\0' || v <= 0 || v > 1000000) return false;
    out = static_cast<int>(v);
    return true;
}

}  // namespace

Operator make_physics_selftest_operator() {
    Operator op;
    op.name = "physics_selftest";
    op.summary = "single-body drop + damping clamp assertions under MMD gravity";
    op.params = {
        {"profile", false, true,
         "physics profile name; only the builtin MMD profile exists until ticket 05"},
        {"substeps", false, true,
         "fixed substeps of 1/60 s to simulate (default 180)"},
    };
    op.execute = [](const Params& params) -> OperatorResult {
        Checker c;

        int substeps = kDefaultSubsteps;
        if (const auto it = params.find("substeps"); it != params.end()) {
            if (!parse_int(it->second, substeps)) {
                return {false, {log_line(LogLevel::Fail, "--substeps must be a positive integer, got: " + it->second)}};
            }
        }
        std::string profile_name = "builtin-mmd";
        if (const auto it = params.find("profile"); it != params.end()) {
            // 具名 profile（profiles/stable.json）是票 05 的产物；本票只有内置常量。
            if (it->second != "builtin-mmd" && it->second != "builtin" && it->second != "stable") {
                c.lines.push_back(log_line(LogLevel::Warn,
                    "profile '" + it->second + "' is not available yet (ticket 05); using builtin-mmd"));
            } else if (it->second != "builtin-mmd") {
                profile_name = "builtin-mmd";
            }
        }

        char buf[256];
        std::snprintf(buf, sizeof(buf), "profile=%s gravity=(0, %.1f, 0) dt=1/60 substeps N=%d",
                      profile_name.c_str(), static_cast<double>(kGravityY), substeps);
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

            // 越界阻尼被夹取：2.76 的 setDamping 在 btRigidBody.cpp:149-153 里 clamp 到 [0,1]。
            c.check("bullet 2.76 linked (BT_BULLET_VERSION=276)", BT_BULLET_VERSION == 276);
            std::snprintf(buf, sizeof(buf), "angularDamping 2.0 clamped to 1.0 (stored %.6f)",
                          static_cast<double>(damped->getAngularDamping()));
            c.check(buf, damped->getAngularDamping() == 1.0f);
            std::snprintf(buf, sizeof(buf), "linearDamping 1.0 passes the clamp unchanged (stored %.6f)",
                          static_cast<double>(damped->getLinearDamping()));
            c.check(buf, damped->getLinearDamping() == 1.0f);

            const btScalar dt = 1.0f / 60.0f;
            double y_before_last = falling->getWorldTransform().getOrigin().y();
            double y_falling = y_before_last;
            for (int i = 0; i < substeps; ++i) {
                y_before_last = falling->getWorldTransform().getOrigin().y();
                world.stepSimulation(dt, 1, dt);  // 精确固定步长，不用 Bullet 的累加器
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

            // 进程随即退出，这里不做删除/清理（配方与冒烟一致）。
        }

        c.lines.push_back(log_line(c.ok ? LogLevel::Ok : LogLevel::Fail,
                                   c.ok ? "physics_selftest: all checks passed"
                                        : "physics_selftest: FAILED"));
        return {c.ok, c.lines};
    };
    return op;
}

}  // namespace mmdm

namespace {
const bool k_physics_selftest_registered = mmdm::add_operator(mmdm::make_physics_selftest_operator());
}  // namespace
