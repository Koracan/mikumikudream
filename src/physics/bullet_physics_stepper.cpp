#include "physics/physics_stepper_impl.h"

#include "core/instance_transform.h"
#include "operators/registry.h"   // log_line
#include "physics/math.h"
#include "physics/physics_feasibility.h"
#include "physics/physics_inputs.h"
#include "physics/physics_stepper_factory.h"
#include "physics/physics_text.h"

#include <btBulletDynamicsCommon.h>

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
#include <string>


#include "physics/bullet_physics_stepper_internal.h"

namespace mmdm {

std::uint64_t BulletPhysicsStepper::Impl::current_world_digest(const Scene& scene,
                                                                  const PhysicsProfile& profile) const {
    // N 用**当前**这一个（水印判的是"现在要建的这个世界"与"当初建的那个世界"是不是同一个）。
    // dt 由 resolve_physics_inputs() 从 profile+N 算出来，不读 step_seconds_ —— 后者会被每个
    // substep 的 context 覆盖（那是"谁请求了哪一步"的账，不是世界输入）。
    return physics_world_digest(resolve_physics_inputs(profile, substeps), scene);
}

BulletPhysicsStepper::BulletPhysicsStepper(const PhysicsProfile& profile) : impl_(new Impl()), profile_(profile) {
    impl_->substeps = profile_.substeps;
    step_seconds_ = profile_.step_seconds(impl_->substeps);
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
    // 缺省 = profile 自己那两段：没人调 set_seed_preroll() 时这一份世界与改动之前**逐位相同**。
    seed_preroll_blend_ = profile_.preroll.blend_steps;
    seed_preroll_hold_ = profile_.preroll.hold_steps;
}

BulletPhysicsStepper::~BulletPhysicsStepper() = default;

int BulletPhysicsStepper::substeps() const { return impl_->substeps; }

long long BulletPhysicsStepper::steps() const { return impl_->steps; }

void BulletPhysicsStepper::set_substeps(int substeps) {
    impl_->substeps = substeps > 0 ? substeps : 1;
    step_seconds_ = profile_.step_seconds(impl_->substeps);
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
}

// 这一次建世界带的预滚两段（种子的暂态）。负数一律按 0（"不带"）：长度不是一个可以欠着的账。
void BulletPhysicsStepper::set_seed_preroll(int blend_steps, int hold_steps) {
    seed_preroll_blend_ = blend_steps > 0 ? blend_steps : 0;
    seed_preroll_hold_ = hold_steps > 0 ? hold_steps : 0;
}

// 建世界用的那一份 profile：只有预滚两段换掉。**水印仍然按 profile_ 自己那两段算**（build_world /
// perform_rebuild 里 current_world_digest 用的是 profile_）—— 为什么种子的暂态不进世界输入水印，
// 见 physics/physics_inputs.h 里 physics_inputs_digest_of 的那一段。
PhysicsProfile BulletPhysicsStepper::seeded_profile() const {
    PhysicsProfile seeded = profile_;
    seeded.preroll.blend_steps = seed_preroll_blend_;
    seeded.preroll.hold_steps = seed_preroll_hold_;
    return seeded;
}

void BulletPhysicsStepper::inject_world_inputs(const PhysicsWorldInputSwap& swap) {
    // 注入缝：把"这一次世界真的用的输入"换成另一份。它改的是 profile_ 这一份**副本** ——
    // 建世界的重力与水印里的 profile 身份都从它出发，所以 readings() 交出去的水印就与建库时记下的
    // 那一份不同 ⇒ 调用方那条策略会看到"世界输入换了"并请求重建（判定在它那一侧，不在这里）。
    // 不碰 substeps / step_seconds_：N 那一半走的是生产 API（set_substeps），水印跟着它走。
    if (swap.has_gravity) profile_.gravity = swap.gravity;
    if (swap.has_profile_identity) profile_.name = swap.profile_identity;
}

bool BulletPhysicsStepper::last_frame_advanced() const {
    return impl_ != nullptr && impl_->advanced_this_frame;
}

void BulletPhysicsStepper::build_world(Scene& scene, FrameIndex seed_frame) {
    // 建世界：从 seed_frame 的姿态种下、跑完预滚、速度为零（见 Impl::build 与 preroll）。
    // 水印在 build 之后算：build 只读场景的身份那几格，不会把它算的那一份改掉。
    report_ = PhysicsRunReport{};
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
    impl_->seed_frame = seed_frame;
    // 建世界用的是**有效**那一份（预滚两段 = set_seed_preroll 交下来的那两段）；水印仍然按 profile_
    // 自己那两段算 —— 那两段是 profile 这一份**输入**的属性，不是这一次建法的属性（见 physics_inputs.h）。
    impl_->build(scene, seeded_profile(), report_);
    impl_->built_digest = impl_->current_world_digest(scene, profile_);
}

// 重建真正执行的那一下（把此刻这个世界整个丢掉，按这一次要的世界输入从头再来）。
// 重建的输入只有场景数据与 profile，所以重建本身是确定的；重建之后世界就是"第一次跑"的
// 那个世界（逐位相同的重跑靠这一条）。
void BulletPhysicsStepper::perform_rebuild(Scene& scene, FrameIndex seed_frame,
                                          const PhysicsWorldRebuildNote& note) {
    impl_->reset_world();
    impl_->has_last_frame = false;
    report_ = PhysicsRunReport{};
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;
    impl_->steps = 0;
    impl_->seed_frame = seed_frame;
    impl_->build(scene, seeded_profile(), report_);
    impl_->built_digest = impl_->current_world_digest(scene, profile_);
    // 跨层的结论只有这一处来源：GUI 与 eval_probe 读这个标志，**不再**去匹配下面那句散文
    //（重建发生在哪一帧、之前停在哪一帧、是时间倒回去还是输入换了，仍然只在那句散文里）。
    // 「有没有一个旧世界被丢掉」= 这一格的答案：还没有过世界时（第一次建）不是回溯，也没有"输入换了"
    // 这回事 —— 那是**一条显式请求把世界建起来**（重置物理在没有世界的会话上就是这一种）。
    report_.world_rewound = note.previous_frame >= 0;
    if (note.previous_frame < 0) {
        impl_->warn_once(
            "world-first-build",
            format_text("physics world built at frame %d on an explicit request: there was no world before this one,"
                        " so nothing was discarded and no rewind happened (this is a first build, not a rebuild)",
                        static_cast<int>(seed_frame)));
    } else if (seed_frame < note.previous_frame) {
        impl_->warn_once(
            "world-rewound",
            format_text("physics world rewound: evaluate restarted at frame %d but the previous frame was %d, so "
                        "the physics world was rebuilt from its initial state (this pass therefore reproduces a first "
                        "pass over the same frames bit-for-bit; discarding the world state is the whole point of the "
                        "rewind)",
                        static_cast<int>(seed_frame), static_cast<int>(note.previous_frame)));
    } else {
        // 时间**没有**倒回去，是世界输入换了（或同一帧、世界已经走过）。为什么值得单独一句话：
        // 这两件事的修法完全不同 —— 倒回去要重放，输入换了要拿新输入重新种世界。
        impl_->warn_once(
            "world-inputs-changed",
            format_text("physics world rebuilt at frame %d: the world inputs it was built with are not the ones "
                        "asked for now (world inputs 0x%016llx -> 0x%016llx; the frame number did not go "
                        "backwards, it was %d), so the world was discarded and rebuilt from its initial state "
                        "under the new inputs -- this pass therefore reproduces a first pass under them "
                        "bit-for-bit",
                        static_cast<int>(seed_frame),
                        static_cast<unsigned long long>(note.previous_inputs_digest),
                        static_cast<unsigned long long>(note.wanted_inputs_digest),
                        static_cast<int>(note.previous_frame)));
    }
}

void BulletPhysicsStepper::request_rebuild(FrameIndex seed_frame, const PhysicsWorldRebuildNote& note) {
    // 调用方（策略）**显式请求**重建：步进器不自己判"要不要"，它只执行被告知的那个决定。
    //
    // 为什么是"下一次 begin_frame 时执行"而不是立刻执行：世界的种子是**求值器为那一帧发布的姿态**
    // （预滚的目标就从那里取）。立刻重建读到的还是上一帧留在通道里的姿态，于是同一个请求会种出
    // 另一个世界 —— 而那正是逐位重放要消灭的东西。所以请求先记下，等姿态发布完再执行。
    rebuild_pending_ = true;
    rebuild_seed_frame_ = seed_frame;
    rebuild_note_ = note;
}

void BulletPhysicsStepper::reset_world() { impl_->reset_world(); }

void BulletPhysicsStepper::begin_frame(Scene& scene, FrameIndex frame) {
    // 两个"把世界摆好"的分支，都不是「要不要重建」那三条判定：
    //   * 调用方请求了重建（策略判完三条判定之后调的 request_rebuild）⇒ 在这里执行 —— 姿态已经
    //     发布了，种子取的是这一帧的那一份；
    //   * 世界还不存在 ⇒ 建它。这是没有选择的一步：一步都走不了的世界，除了建起来没有第二条路。
    // 谁要是把三条判定搬回这里，同一条缝就有两处答案。
    if (rebuild_pending_) {
        rebuild_pending_ = false;
        perform_rebuild(scene, rebuild_seed_frame_, rebuild_note_);
    } else if (!impl_->built) {
        build_world(scene, frame);
    }
    impl_->last_frame = frame;
    impl_->has_last_frame = true;
    impl_->advanced_this_frame = false;
    impl_->steps_at_begin_frame = impl_->steps;

    impl_->refresh_bone_poses(scene);
    impl_->place_kinematic_bodies();
}

// 反证开关（**只有反证会设它**）：$MMDM_PHYSICS_CONTINUE_RESETS=1 时，「在同一帧上续走」那一条
// 口**先把世界扔掉重建**。为什么要它：这条口的全部意义就是"不重置"，而"不重置"这件事在它自己
// 工作正常时是静默的 —— 没有一条会红的反证，判据就看不出这一口有没有退化成"重置 + 重放"。
// 只认 "1"：别的取值（包括未设置）一律按没设处理。
bool continue_resets_red_arm() {
    static const bool set = [] {
        const char* text = std::getenv("MMDM_PHYSICS_CONTINUE_RESETS");
        return text != nullptr && std::strcmp(text, "1") == 0;
    }();
    return set;
}

void BulletPhysicsStepper::continue_substeps(Scene& scene, int count, double step_seconds) {
    // 「在同一帧上继续走」：世界已经站在它那一帧上，再走 count 个子步并发布。不重置、不换帧、
    // 不改世界帧号那一格 —— 它是"再要一次同一帧"这件事的另一半答案（导出那条路对同一帧重跑
    // 的答案是重建，这一条路的答案是接着走）。
    if (count <= 0) return;   // 一个子步都不走：没有新东西可发布
    if (continue_resets_red_arm()) {
        // 反证专用：把这一口退化成"重置 + 重放"（先把世界扔掉重建，再照常走那 k 个子步），
        // 于是"续走不重置"那条判据当场红。
        const FrameIndex seed = impl_->has_last_frame ? impl_->last_frame : 0;
        PhysicsWorldRebuildNote note;
        note.previous_frame = seed;
        perform_rebuild(scene, seed, note);
    }
    if (!impl_->built) {
        impl_->warn_once("continue-without-world",
                         "continue_substeps() was called before the world was built: there is nothing to continue "
                         "on, so no substep is taken (build_world() first)");
        return;
    }
    const FrameIndex frame = impl_->has_last_frame ? impl_->last_frame : 0;
    for (int index = 0; index < count; ++index) {
        PhysicsStepContext context;
        context.frame = frame;
        context.substep_index = index;
        context.substep_count = count;
        context.step_seconds = step_seconds;
        substep(scene, context);
    }
    end_frame(scene, frame);
}

PhysicsWorldReadings BulletPhysicsStepper::readings() const {
    PhysicsWorldReadings out;
    if (impl_ == nullptr) return out;
    out.has_world = impl_->built;
    out.world_frame = impl_->has_last_frame ? impl_->last_frame : -1;
    out.steps = impl_->steps;
    out.steps_at_frame_begin = impl_->steps_at_begin_frame;
    out.built_inputs_digest = impl_->built_digest;
    return out;
}

void BulletPhysicsStepper::substep(Scene& scene, const PhysicsStepContext& context) {
    if (!impl_->built) {
        impl_->warn_once("no-begin-frame",
                         "substep() was called before begin_frame(); the world is built on the fly and mode-0 bodies "
                         "stay at their initial pose for this frame");
        begin_frame(scene, context.frame);
    }

    if (context.substep_count < 1 || context.substep_index < 0 ||
        context.substep_index >= context.substep_count) {
        impl_->warn_once("bad-substep-range",
                         format_text("invalid substep range: index %d of count %d -- the physics step is still taken "
                                     "exactly once with the given step_seconds",
                                     context.substep_index, context.substep_count));
    }
    const double expected = profile_.step_seconds(context.substep_count > 0 ? context.substep_count : 1);
    if (!(bullet_stepper_detail::abs_of(context.step_seconds - expected) <= 1e-12 * bullet_stepper_detail::max_of(1.0, bullet_stepper_detail::abs_of(expected)))) {
        impl_->warn_once("bad-step-seconds",
                         format_text("the evaluator asked for step_seconds=%.17g but the profile says 1/(%g fps * %d) "
                                     "= %.17g; the physics advances exactly step_seconds per substep, so the simulated "
                                     "time per frame is no longer 1/%g s",
                                     context.step_seconds, static_cast<double>(profile_.frame_rate),
                                     context.substep_count, expected, static_cast<double>(profile_.frame_rate)));
    }

    impl_->substeps = context.substep_count > 0 ? context.substep_count : 1;
    step_seconds_ = context.step_seconds;
    report_.substeps = impl_->substeps;
    report_.step_seconds = step_seconds_;

    // 逐子步**显式**推进，时间恰好等于固定步长：绝不让 Bullet 走 maxSubSteps 那条自我累加的路
    //（saba 的 stepSimulation(time, maxSubSteps, 1/60) 正是本 spec 禁止的写法）。
    //
    // 「推进了多少」由**世界**说：stepSimulation 返回它积分的固定步数，maxSubSteps=1 把它夹到 1。
    // 步长 <= 0 时它会走 0/0 的分支（返回一个未定义的值），所以那一支根本不调用它。
    // 为什么不是 ++steps：请求一步与走了一步是两件事，dt==0 时世界一步都没走，而姿态通道照样
    // 被回写就等于把"没动"当成"动过"——账本要按世界说的记，回写也要跟着它。
    const btScalar dt = static_cast<btScalar>(context.step_seconds);
    int performed = 0;
    if (dt > static_cast<btScalar>(0)) {
        const int reported = impl_->world->stepSimulation(dt, 1, dt);
        performed = reported > 0 ? (reported > 1 ? 1 : reported) : 0;
    }
    impl_->advanced_this_frame = performed > 0;   // 只有世界真的走了，end_frame 才回写姿态通道
    impl_->steps += performed;
    report_.steps = impl_->steps;
}

void BulletPhysicsStepper::end_frame(Scene& scene, FrameIndex frame) {
    if (!impl_->built) return;

    // 本帧走过 substep 才回写姿态通道（advanced 为假时保留 publish_pose() 发布的 FK 姿态）。
    const bool advanced = impl_->advanced_this_frame;
    for (const auto& binding : impl_->bindings) {
        if (!advanced) break;
        if (binding->mode != RigidBodyMode::Physics && binding->mode != RigidBodyMode::PhysicsAndBone) {
            continue;   // 模式 0：骨骼驱动刚体，物理不反向写
        }
        const btTransform body_world = binding->body->getWorldTransform();
        const btTransform bone_world = body_world * binding->inverse_offset;
        if (binding->bone < 0 || static_cast<std::size_t>(binding->bone) >= impl_->bone_pose[binding->model].size()) {
            continue;   // 没有宿主骨可写（建世界时已经警告过）
        }
        const std::size_t bone = static_cast<std::size_t>(binding->bone);
        // 非有限闸门（写回那一端）：回写之前先判"要写进去的那个变换"是不是有限的。
        //
        // 为什么闸门必须在这一处：这段循环是**唯一**一条「刚体 → bone_pose / 姿态通道」的路，
        // 而非有限的刚体变换只能从这里进通道（通道是下一次求值的输入，也是报告与产物的来源）。
        //
        // 闸门做两件事，缺一不可：
        //   ① **点名**：哪一颗刚体、哪一根骨、哪一帧、两侧变换里哪一侧不是有限值（报告/审计正文）；
        //   ② **不写**：姿态通道与 bone_pose 都保留求值器本帧发布的那个有限 FK 姿态，驱动位
        //      （driven_rotation / physics_driven）因此留 0 —— 读通道的人看得见"这一帧这颗刚体
        //      没有写回"，而不是看见一个被别处洗干净的 0。
        //
        // 判的是 bone_world（= 真正写进通道的那一个变换）而不是只判 body_world：写回值是
        // body_world * inverse_offset，**刚体自己的旋转非有限时，乘法会把非有限值带进 bone_world
        // 的位置**（"位置有限、旋转非有限"的刚体也会在这里被抓住）。两个都判，是为了让判词能说清
        // 是哪一侧不干净。
        if (!bullet_stepper_detail::no_writeback_gate_red_arm() && (!bullet_stepper_detail::finite_of(body_world) || !bullet_stepper_detail::finite_of(bone_world))) {
            const ModelInstance& host = scene.models[binding->model];
            const std::string body_name =
                static_cast<std::size_t>(binding->rigid_body_index) < host.rigid_bodies.size()
                    ? host.rigid_bodies[static_cast<std::size_t>(binding->rigid_body_index)].name
                    : std::string("(out of range)");
            const std::string bone_name =
                bone < host.skeleton.bones.size() ? host.skeleton.bones[bone].name : std::string("(out of range)");
            impl_->warn_once(
                "non-finite-writeback:" + std::to_string(binding->model) + ":" +
                    std::to_string(binding->rigid_body_index),
                format_text("non-finite write-back refused at frame %d: model %zu '%s' rigid body %d '%s' (mode %s) "
                            "would have written a non-finite value into bone %zu '%s' of the pose channel -- the "
                            "rigid body's world transform is %s, and the write-back value (body * inverse offset) is "
                            "%s (both halves -- origin and rotation -- are checked). The write-back for this body is "
                            "SKIPPED for this frame: the pose channel and bone_pose keep the finite FK pose the "
                            "evaluator published, and physics_driven stays 0 for that bone, so the non-finite input "
                            "is named here and is NOT passed into the channel",
                            static_cast<int>(frame), binding->model, host.name.c_str(), binding->rigid_body_index,
                            body_name.c_str(), bullet_stepper_detail::mode_byte_name(binding->mode), bone, bone_name.c_str(),
                            bullet_stepper_detail::finite_of(body_world) ? "finite" : "NOT finite",
                            bullet_stepper_detail::finite_of(bone_world) ? "finite" : "NOT finite"));
            continue;
        }
        btTransform& pose = impl_->bone_pose[binding->model][bone];
        pose.setRotation(bone_world.getRotation());
        impl_->driven_rotation[binding->model][bone] = 1;

        //   setOrigin + setRotation(getRotation())：setRotation **会按 length2 再归一化一次**，
        PoseChannel& channel = scene.models[binding->model].pose;
        const bool posed = channel.aligned(impl_->bone_pose[binding->model].size());
        const btTransform in_model = impl_->instance_inverse_of(binding->model) * bone_world;
        btTransform model_bone;
        model_bone.setOrigin(in_model.getOrigin());
        model_bone.setRotation(in_model.getRotation());
        if (binding->mode == RigidBodyMode::Physics) {
            pose.setOrigin(bone_world.getOrigin());
            impl_->driven_position[binding->model][bone] = 1;
            if (posed) channel.bones[bone].position = bullet_stepper_detail::to_vec3(model_bone.getOrigin());
        }
        // DynamicAndBoneMergeMotionState 就是 btGlobal[3] = global[3]）：通道里的位置是求值发布的
        if (posed) {
            channel.bones[bone].rotation = bullet_stepper_detail::to_vec4(model_bone.getRotation());
            channel.bones[bone].physics_driven = true;
            // 模式 1 的位置**也**由刚体决定（整根骨的世界姿态是刚体给的）；模式 2 不是：
            //   它的位置来自「物理旋转后的父链」（父骨世界 × 自己的局部平移），所以这一位带着 false
            //   往下走，求值器据此只取旋转、把位置留在骨骼层级上（saba 的 btGlobal[3] = global[3]）。
            channel.bones[bone].physics_position = binding->mode == RigidBodyMode::Physics;
        }
    }
    // 「可见起始帧」的快照：种子帧自己的 N 个子步走完之后的那一瞬间。之后不再覆盖
    //（可见帧号一个都不动，两个快照只在种子那一帧上取）。
    if (impl_->want_start_snapshot) {
        impl_->want_start_snapshot = false;
        report_.start_frame.frame = static_cast<long long>(impl_->seed_frame);
        report_.start_frame.boxes = impl_->current_box_snapshot(scene);
        report_.has_start_frame = true;
    }

    report_.bones.clear();
    for (std::size_t model = 0; model < impl_->bone_pose.size(); ++model) {
        for (std::size_t bone = 0; bone < impl_->bone_pose[model].size(); ++bone) {
            PhysicsBonePose entry;
            entry.model = model;
            entry.bone = static_cast<int>(bone);
            if (model < scene.models.size() && bone < scene.models[model].skeleton.bones.size()) {
                entry.name = scene.models[model].skeleton.bones[bone].name;
            }
            const btTransform& pose = impl_->bone_pose[model][bone];
            entry.position = bullet_stepper_detail::to_vec3(pose.getOrigin());
            entry.rotation = bullet_stepper_detail::to_vec4(pose.getRotation());
            entry.physics_driven = impl_->driven_rotation[model][bone] != 0;
            report_.bones.push_back(std::move(entry));
        }
    }
    report_.warnings = impl_->warnings;
}

void BulletPhysicsStepper::current_body_samples(std::vector<PhysicsBodySample>& out) const {
    out.clear();
    if (!impl_ || !impl_->built) return;
    out.reserve(impl_->bindings.size());
    for (const auto& binding : impl_->bindings) {
        PhysicsBodySample sample;
        const btTransform& transform = binding->body->getWorldTransform();
        sample.position = bullet_stepper_detail::to_vec3(transform.getOrigin());
        sample.rotation = bullet_stepper_detail::to_vec4(transform.getRotation());
        sample.linear_velocity = bullet_stepper_detail::to_vec3(binding->body->getLinearVelocity());
        sample.angular_velocity = bullet_stepper_detail::to_vec3(binding->body->getAngularVelocity());
        sample.body_active = binding->body->isActive();
        out.push_back(sample);
    }
}

PhysicsContactStats BulletPhysicsStepper::contacts() const {
    PhysicsContactStats stats;
    if (!impl_ || !impl_->built) return stats;
    const int count = impl_->dispatcher->getNumManifolds();
    for (int i = 0; i < count; ++i) {
        const btPersistentManifold* manifold = impl_->dispatcher->getManifoldByIndexInternal(i);
        const auto* body_a = btRigidBody::upcast(static_cast<const btCollisionObject*>(manifold->getBody0()));
        const auto* body_b = btRigidBody::upcast(static_cast<const btCollisionObject*>(manifold->getBody1()));
        if (body_a == nullptr || body_b == nullptr) continue;
        const auto* tag_a = static_cast<const bullet_stepper_detail::BodyBinding*>(body_a->getUserPointer());
        const auto* tag_b = static_cast<const bullet_stepper_detail::BodyBinding*>(body_b->getUserPointer());
        if (tag_a == nullptr || tag_b == nullptr) continue;
        const bool cross = tag_a->model != tag_b->model;
        if (cross) {
            ++stats.manifolds_cross_model;
        } else {
            ++stats.manifolds_same_model;
        }
        for (int point = 0; point < manifold->getNumContacts(); ++point) {
            if (manifold->getContactPoint(point).getDistance() <= 0.0f) {
                if (cross) ++stats.contact_points_cross_model;
                break;
            }
        }
    }
    return stats;
}

std::unique_ptr<PhysicsStepper> make_bullet_physics_stepper(const PhysicsProfile& profile) {
    return std::unique_ptr<PhysicsStepper>(new BulletPhysicsStepper(profile));
}
}  // namespace mmdm
