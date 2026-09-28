// physics_selftest 算子（票 01）：把 .dsh\spike\smoke.cpp 验证过的配方搬进 CLI，
// 让「vendored Bullet 2.76 + MMD 物理约定」这件事有一个可重复、可断言的入口。
//
// 配方要点（只读参考：D:\Koracan\source\cpp\mikumikudream\.dsh\spike\smoke.cpp）：
//   * MMD 重力 = (0, -9.8*10, 0)
//   * 每个刚体 additionalDamping = true、restitution = 0、friction = 0（hutao.pmx 的取值）
//   * 固定步长，逐子步调 stepSimulation(dt, 1, dt)，绝不用 Bullet 自己的累加器
//   * 阻尼越界值由 btRigidBody::setDamping 夹到 [0,1]（2.76 就有这个行为）
//
// 时间语义（plan §3/§5）：VMD 是 30fps，--substeps N 是**每帧子步数**，
// 所以物理步长 dt = 1/(30*N)，一帧的物理时间是 N*dt = 1/30 秒。
// 模拟时长固定 = kFrames 帧 @30fps，总步数 = kFrames * N。
// 默认 N=2 等价于 dt=1/60（MMD 自己的物理频率），也就是冒烟配方里的那个步长。
#include "core/flag_scope.h"   // 票 06：表在 mmdm_core（本模块公开链接它）；--profile 的 WARN 文本在里面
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

constexpr int kFrames = 90;             // 固定模拟时长：90 帧 @30fps = 3 秒
constexpr int kDefaultSubsteps = 2;     // 每帧子步数 N（默认 dt = 1/60，与冒烟配方一致）
constexpr int kMinSubsteps = 1;
constexpr int kMaxSubsteps = 64;        // 上限纯粹是防呆，别让 N=100000 把 CI 拖死
constexpr float kFrameRate = 30.0f;     // VMD 帧率
constexpr float kGravityY = -9.8f * 10.0f;
constexpr float kHalfHeight = 0.5f;     // 单位刚体半高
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
    if (end == nullptr || *end != '\0' || v < kMinSubsteps || v > kMaxSubsteps) return false;
    out = static_cast<int>(v);
    return true;
}

}  // namespace

Operator make_physics_selftest_operator() {
    Operator op;
    op.name = "physics_selftest";
    op.summary = "single-body drop + damping clamp assertions under MMD gravity";
    // 票 06：本算子**故意不声明** op.flag_scope_error。--profile 是"点名 WARN"那条唯一例外
    // （证据：tests/test_01_cli.py:116/126/175 断言 rc=0），声明成拒绝会把它变成 rc=2。
    // 适用域的事实仍然只有一份：文本来自 src/core/flag_scope.cpp 的 physics_selftest_profile_warning，
    // 由 execute 自己发 WARN —— 这里不是"第二张会漂的清单"，而是"本条按 WARN 处理"的决定本身。
    op.params = {
        {"profile", false, true,
         "accepted but has NO effect: this operator always runs the compiled-in builtin-mmd recipe and never loads "
         "a profile file, so any value (including 'stable') gives a WARN naming --profile and changes nothing; use "
         "bake/export_abc/dump_bones/physics_probe when a named profile must really be resolved"},
        {"substeps", false, true,
         "substeps per 30fps frame N (1..64, default 2): dt = 1/(30*N), total steps = 90*N"},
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
        std::string profile_name = "builtin-mmd";
        // 票 29：--profile 从前是**静默**的（--profile stable 与不给：输出逐行相同，连 WARN 都没有）。
        // 现在任何值都给一条**点名**的 WARN —— 但不升成 rc=2：仓库内既有调用方就是这么传的
        // （tests/test_01_cli.py:116/126/175 断言 rc=0），改坏了既有脚本比静默忽略更糟。
        // 文本与证据都在 src/core/flag_scope.cpp 的 physics_selftest_profile_warning 里。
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

            // 越界阻尼被夹取：2.76 的 setDamping 在 btRigidBody.cpp:149-153 里 clamp 到 [0,1]。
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
