#pragma once

#include "core/scene.h"
#include "physics/physics_profile.h"

#include <cstddef>
#include <cstdint>
#include <string>

namespace mmdm {

// ---------------------------------------------------------------------------
// 世界输入水印
// ---------------------------------------------------------------------------
// 为什么要有它：**重建世界的判据必须是世界输入，不是帧号**。帧号只说"从头跑到哪一帧"，
// 它判不出"同一帧号换了 profile / 子步数 / 重力 / 实例摆位"这件事 —— 那种改变今天会让世界
// 带着上一份输入的动量继续跑，而读的人看不出自己拿到的不是他要的那个世界。
//
// 水印是一个**确定纯函数**：同输入 ⇒ 同水印（逐位），换一处输入 ⇒ 换水印。它只用来比较相等，
// 不是哈希表的键，也不进任何产物字节。FNV-1a 64：短、无依赖、逐位确定。
//
// 谁在里面：
//   * profile 的**全部世界输入**：身份（名字 + schema + 版本 + 来源 + 路径）与每一个真的会进到世界里
//     的字段（重力、求解器、睡眠、附加阻尼、关节、预滚两段）—— 名字相同、内容不同也是另一个世界；
//   * 帧率、N、dt —— 同一份 profile 换 N 也是另一个世界（dt 变了）；
//   * 参与实例的身份（名字 + 实例变换 + 骨骼/刚体/关节条数）。
// 谁**不在**里面：帧号（它是"从头跑到哪一帧"的账，由 begin_frame 自己判回溯）、姿态通道与动作
// （那些由"编辑 ⇒ 世界失效 ⇒ 从起始帧重跑"那条路管，不在这个世界水印的射程里）。
//
// 比的是**逐位**：-0.0 与 0.0 会被算成两个世界。保守的方向是多重建一次，不是漏重建。
constexpr std::uint64_t kPhysicsDigestSeed = 14695981039346656037ULL;   // FNV-1a 64 offset basis

inline std::uint64_t digest_mix_bytes(std::uint64_t hash, const void* bytes, std::size_t size) {
    const unsigned char* data = static_cast<const unsigned char*>(bytes);
    for (std::size_t i = 0; i < size; ++i) {
        hash ^= static_cast<std::uint64_t>(data[i]);
        hash *= 1099511628211ULL;   // FNV-1a 64 prime
    }
    return hash;
}

inline std::uint64_t digest_mix_u64(std::uint64_t hash, std::uint64_t value) {
    return digest_mix_bytes(hash, &value, sizeof(value));
}

inline std::uint64_t digest_mix_text(std::uint64_t hash, const std::string& text) {
    const std::uint64_t size = static_cast<std::uint64_t>(text.size());
    return digest_mix_bytes(digest_mix_u64(hash, size), text.data(), text.size());
}

inline std::uint64_t digest_mix_double(std::uint64_t hash, double value) {
    return digest_mix_bytes(hash, &value, sizeof(value));
}

inline std::uint64_t digest_mix_float(std::uint64_t hash, float value) {
    return digest_mix_bytes(hash, &value, sizeof(value));
}

inline std::uint64_t digest_mix_vec3(std::uint64_t hash, const Vec3& value) {
    return digest_mix_float(digest_mix_float(digest_mix_float(hash, value.x), value.y), value.z);
}

inline std::uint64_t digest_mix_vec4(std::uint64_t hash, const Vec4& value) {
    return digest_mix_float(digest_mix_float(digest_mix_float(digest_mix_float(hash, value.x), value.y),
                                            value.z),
                            value.w);
}

// 参与实例的身份：换模型 / 换实例摆位 / 换资产（骨骼/刚体/关节条数变了）就是另一个世界。
// 这里的"身份"刻意**不含**姿态通道与静置数据：它们每一帧都在变，放进来等于每帧重建一次
//（那是性能灾难，不是不变量）。
inline std::uint64_t physics_instance_identity_digest(const Scene& scene) {
    std::uint64_t hash = kPhysicsDigestSeed;
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(scene.models.size()));
    for (const ModelInstance& model : scene.models) {
        hash = digest_mix_text(hash, model.name);
        hash = digest_mix_vec3(hash, model.transform.translation);
        hash = digest_mix_vec4(hash, model.transform.rotation);
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.skeleton.bones.size()));
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.rigid_bodies.size()));
        hash = digest_mix_u64(hash, static_cast<std::uint64_t>(model.joints.size()));
    }
    return hash;
}

// 一次模拟的**世界输入**：有没有物理、子步数 N、时间基、**有效重力**，以及由它们算出来的那**一个** dt。
// 为什么要有这一个对象：dt 原来是各处自己算的（求值器按仓库的 30fps 算、探针按 profile.frame_rate 算），
// 于是 frame_rate != 30 的 profile 会在两条路上给出两个时间 —— 同一份输入两个世界。
// 所以「谁来解析」只有这一处：谁要 dt（或重力）就从这里拿。
struct ResolvedPhysicsInputs {
    bool physics = false;             // 这一次有没有物理世界（空步进器 = 没有）
    int substeps = 1;                 // N：每一帧几个子步
    double frame_rate = 0.0;          // 时间基（来自 profile；没有物理时是仓库的整数帧时间基）
    double step_seconds = 0.0;        // 1/(frame_rate * N)：**dt 只有这一个来源**
    // **有效重力**：这一次世界真的用的那一个。它是一件世界输入，不是求值的副产品 —— 所以它住在
    // 这个对象里，而不是「求值的时候顺手写回 Scene」（Scene 的那一格是**工程状态**，见 T07）。
    Vec3 gravity{0.0f, -98.0f, 0.0f};
    std::string gravity_source;       // "profile" / "project"（谁提供了这一个值）
    // 世界输入水印的**一半**：profile 的全部世界输入 + 帧率 + N + dt（上面那几样，见
    // physics_inputs_digest_of）。加上"参与实例的身份"（physics_instance_identity_digest）才是
    // **整个世界**的水印 —— 参与实例只有场景知道，所以合成那一步是 physics_world_digest()。
    std::uint64_t inputs_digest = 0;
};

// 水印的（输入那一半）：profile 里**每一个真的会进到世界里**的字段，加上这一次的 N 与 dt。
// 为什么不是"只取名字"：名字相同、内容不同就是另一个世界（同一个名字解析到另一份文件，正是
// "身份"要钉住的那件事），所以来源（含路径）与全部物理参数都在里面。多混一个字段的代价只是"多重建一次"，
// 漏混一个的代价是"拿着旧世界算新输入"。
inline std::uint64_t physics_inputs_digest_of(const PhysicsProfile& profile, const ResolvedPhysicsInputs& inputs) {
    std::uint64_t hash = kPhysicsDigestSeed;
    hash = digest_mix_text(hash, "physics-inputs");
    // 身份：哪一份 profile（名字 + schema + 版本 + 来源 + 路径）
    hash = digest_mix_text(hash, profile.schema);
    hash = digest_mix_text(hash, profile.name);
    hash = digest_mix_text(hash, profile.version);
    hash = digest_mix_text(hash, profile.origin_name());
    hash = digest_mix_text(hash, profile.source_path);
    // 时间：帧率、N、dt
    hash = digest_mix_double(hash, inputs.frame_rate);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(inputs.substeps));
    hash = digest_mix_double(hash, inputs.step_seconds);
    // 世界怎么被建起来：重力、求解器、睡眠、附加阻尼、关节、预滚两段（预滚是"世界种子"的一部分）
    // 混的是**有效**重力（inputs.gravity）：T07 之后它可能来自工程文件里那一格而不是 profile，
    // 而「用户改了工程的重力」必须换水印、必须重建 —— 拿 profile.gravity 会让那种改动看不见。
    hash = digest_mix_vec3(hash, inputs.gravity);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(profile.solver.iterations));
    hash = digest_mix_u64(hash, profile.solver.split_impulse ? 1u : 0u);
    hash = digest_mix_float(hash, profile.solver.split_impulse_penetration_threshold);
    hash = digest_mix_float(hash, profile.erp);
    hash = digest_mix_float(hash, profile.erp2);
    hash = digest_mix_float(hash, profile.sleeping.linear_threshold);
    hash = digest_mix_float(hash, profile.sleeping.angular_threshold_deg);
    hash = digest_mix_u64(hash, profile.sleeping.disable_deactivation ? 1u : 0u);
    hash = digest_mix_u64(hash, profile.additional_damping.enabled ? 1u : 0u);
    hash = digest_mix_float(hash, profile.additional_damping.factor);
    hash = digest_mix_float(hash, profile.additional_damping.linear_threshold_sqr);
    hash = digest_mix_float(hash, profile.additional_damping.angular_threshold_sqr);
    hash = digest_mix_u64(hash, profile.joints.disable_collisions_between_linked_bodies ? 1u : 0u);
    // **profile 自己那两段**（不是"这一次建世界真的跑了几步"）：它回答的是"这一份 profile 说这个世界
    // 该怎么种"，而"这一次建法带不带种子的暂态"（set_seed_preroll 交下来的那两段）**不进**水印。
    //
    // 为什么后者不进：水印是"这一份世界输入换了没有"的那把尺子，而暂态的选择不是会话级的世界输入 ——
    // 它是每条策略建世界时的**建法**（导出那份照 profile 跑预滚、实时那份不带暂态，两者都是常数）。
    // 把它混进来会让同一份输入下的两种建法报成"输入换了"：切到导出（那一趟重建带预滚）再切回实时
    // （那一趟**不重建**、接着那份世界继续走）之后，下一次点名读就会看见"输入换了"而把世界重建一次 ——
    // 那正好把"切回实时接着那份世界继续走"与"实时下擦洗不重置世界"两条判据打红。
    //
    // 于是这把尺子量的仍然是"会话级世界输入"（profile 身份、重力、N、dt、参与实例身份）；判"我手里
    // 这份世界是不是我要的那一份"时，还有建法那一格在策略那侧（导出那条路换预览时本来就会重建：
    // 帧号倒回去 / 同一帧世界已经走过，两条判定各有一份读数）。
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(profile.preroll.blend_steps));
    return digest_mix_u64(hash, static_cast<std::uint64_t>(profile.preroll.hold_steps));
}

// 整个**世界**的水印：这一次世界输入 ⊕ 参与实例的身份。步进器记住建库时这一份，
// begin_frame 里再算一次，两份不同就重建（帧号只是这件事的另一半，见 bullet_physics_stepper.cpp）。
inline std::uint64_t physics_world_digest(const ResolvedPhysicsInputs& inputs, const Scene& scene) {
    return digest_mix_u64(inputs.inputs_digest, physics_instance_identity_digest(scene));
}

// profile != none：dt = 1/(profile.frame_rate * N)。重力默认取 profile 自己那一份；调用方有更权威的
// 来源（工程文件里那一格）时，把那个值交进来并把来源说清楚。
inline ResolvedPhysicsInputs resolve_physics_inputs(const PhysicsProfile& profile, int substeps,
                                                    const Vec3* gravity_override = nullptr,
                                                    const char* override_source = "project") {
    ResolvedPhysicsInputs inputs;
    inputs.physics = true;
    inputs.substeps = substeps > 0 ? substeps : 1;
    inputs.frame_rate = static_cast<double>(profile.frame_rate);
    inputs.step_seconds = profile.step_seconds(inputs.substeps);
    inputs.gravity = gravity_override != nullptr ? *gravity_override : profile.gravity;
    inputs.gravity_source = gravity_override != nullptr ? override_source : "profile";
    // 水印在**重力定下来之后**算：它覆盖的就是「这个世界真的用的那几样」。
    inputs.inputs_digest = physics_inputs_digest_of(profile, inputs);
    return inputs;
}

// profile == none（空步进器）：没有物理世界，dt 只是记账 —— 用仓库的整数帧时间基（kTimelineFPS）。
// 水印照样有（没有物理也是**一个**世界）：marker 与上面那一半不同，所以"有没有物理"本身就不会
// 被读成同一个世界。
inline ResolvedPhysicsInputs resolve_physics_inputs_without_physics(int substeps) {
    ResolvedPhysicsInputs inputs;
    inputs.physics = false;
    inputs.substeps = substeps > 0 ? substeps : 1;
    inputs.frame_rate = static_cast<double>(kTimelineFPS);
    inputs.step_seconds = 1.0 / (inputs.frame_rate * static_cast<double>(inputs.substeps));
    std::uint64_t hash = kPhysicsDigestSeed;
    hash = digest_mix_text(hash, "no-physics");
    hash = digest_mix_double(hash, inputs.frame_rate);
    hash = digest_mix_u64(hash, static_cast<std::uint64_t>(inputs.substeps));
    inputs.inputs_digest = digest_mix_double(hash, inputs.step_seconds);
    return inputs;
}

}  // namespace mmdm
