//   * MMD 重力 = (0, -9.8*10, 0)
//   * 固定步长，逐子步调 stepSimulation(dt, 1, dt)，绝不用 Bullet 自己的累加器
//   * 阻尼越界值由 btRigidBody::setDamping 夹到 [0,1]（2.76 就有这个行为）
// 所以物理步长 dt = 1/(30*N)，一帧的物理时间是 N*dt = 1/30 秒。
// 默认 N=2 等价于 dt=1/60（MMD 自己的物理频率），也就是冒烟配方里的那个步长。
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
    op.summary = "self-check: one body drops and comes to rest under MMD gravity";
    // 本算子**故意不声明** op.flag_scope_error。--profile 是"点名 WARN"
    // （证据：tests/test_01_cli.py:116/126/175 断言 rc=0），声明成拒绝会把它变成 rc=2。
    // 由 execute 自己发 WARN —— 这里不是"第二张会漂的清单"，而是"本条按 WARN 处理"的决定本身。
    op.params = {
        {"profile", false, true,
         "accepted but ignored: this self check always runs its built-in recipe and never reads a profile file, whatever value is given. Use bake, export_abc, dump_bones or physics_probe when a named profile has to be resolved", "", ParamType::Text},
        {"substeps", false, true,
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
        // ---- 第三个世界：physics_selftest 是**另一个独立世界** ----
        //
        // 它的配方编译在二进制里（重力 -98、帧率 30、默认 N=2、自己的地面盒与两个单位盒、自己的阻尼
        // 配方），它**不读**任何 profile 文件。这件事必须由算子自己说出来 —— 读者不该靠读源码才知道
        // 他看到的数不是 bake/物理探针那个世界里的数。
        c.lines.push_back(log_line(
            LogLevel::Info,
            "world: physics_selftest is its own independent world -- a compiled-in recipe (frame_rate=30, "
            "gravity=(0, -98, 0), default N=2, its own 50x1x50 ground box and two unit boxes at y=10) that reads "
            "NO profile file. It is not the world bake / dump_bones / export_abc / physics_probe drive; use those "
            "when a named profile has to be resolved."));

        std::string profile_name = "builtin-mmd";
        // --profile 的处理（spec 的「登记不做」第 8 条：常量与 profile 不一致时必须报出来）：
        //   * 名字查不到 / 走文档化的内置别名 ⇒ 既有的**点名 WARN** + 退回内置默认，rc=0
        //     （仓库内既有调用方就是这么传的：tests/test_01_cli.py:116/126/175、
        //     tests/test_29_silent_flags.py:186-204 都断言 rc=0）；
        //   * 解析得到一份 profile，而它的**配方常量**（frame_rate / gravity / 默认 N）与编译进来的那一份
        //     不一致 ⇒ **点名拒绝**：那份 profile 会给出另一个世界，而这个算子无法履行它 ——
        //     "接受并忽略"会让同一个 flag 在 bake 上是另一个结果，而读的人看不出来；
        //   * 一致 ⇒ 照旧一条点名 WARN（"NO effect" 仍然成立：算子不读 profile 的任何字段）。
        const auto profile_it = params.find("profile");
        if (profile_it != params.end()) {
            const std::string* requested = &profile_it->second;
            const PhysicsProfileLoad loaded = resolve_physics_profile(*requested);
            // 读不到（名字查不到 / 路径打错 / 文件坏了）：这不是"另一份配方"，而是"没有配方" —— 对这个
            // 不读 profile 文件的算子，两者是同一件事，所以照旧走下面那条**点名 WARN**、rc=0。既有调用方
            // 就是这么传的（tests/test_01_cli.py:116/126/175、tests/test_29_silent_flags.py:193）。
            // 读得到：只比**配方常量**（frame_rate / gravity / 默认 N）。它们一致时 --profile 无论如何都
            // 不改变这一跑的数（WARN 那一句"NO effect"成立）；不一致时它就是一个**另一个世界**，
            // 而本算子无法履行它 —— 那时点名拒绝，而不是接受并忽略。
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
