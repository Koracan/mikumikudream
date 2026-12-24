#version 450

layout(location = 0) in vec3 position;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec2 uv;
layout(location = 3) in vec4 bone;
layout(location = 4) in vec4 weight;
//   x = 蒙皮种类（0 BDEF1 / 1 BDEF2 / 2 BDEF4 / 3 SDEF），y = 有几条骨权重，
//   z = 这个顶点的形态偏移表从哪一段起，w = 那一段有几条。
layout(location = 5) in vec4 shape;
layout(location = 6) in vec3 sdef_c;
layout(location = 7) in vec3 sdef_r0;
layout(location = 8) in vec3 sdef_r1;

layout(location = 0) out vec3 world_normal;
layout(location = 1) out vec2 out_uv;
layout(location = 2) out vec3 world_position;
layout(location = 3) out vec3 view_normal;

layout(binding = 0, row_major) uniform Camera {
    mat4 viewproj;
    mat4 view;
    //   xyz = 相机在世界空间里的位置（高光要的那一支"表面指向相机"用它）
    vec4 eye;
    vec4 spare;
};

//   骨矩阵流：每根骨占四格，一格是那条 4x4 矩阵的一行；最后一根之后那四格是单位矩阵（它替"没有骨"那一档，
//   与 CPU 那一侧同一行）。一条恒定缓冲最多 64 KiB（1024 条 mat4），一具骨架的骨数没有这个上限，于是这一族与
//   形态偏移表一样走贴图：顶点阶段读缓冲的 SRV 在 D3D11 那一侧读出来全是 0。
//   列数由这张贴图自己答，一根骨的四格不跨行（建它的那一侧让列数是 4 的倍数）。
layout(binding = 5) uniform sampler2D bone_stream;

//   形态权重：第 m 个形态在第 m/4 行的第 m%4 格。
layout(binding = 6) uniform MorphWeights {
    vec4 morph_weights[256];
};

//   形态的顶点偏移表：每一段是 (形态号, 偏移 xyz)，一段接一段，铺在一张 RGBA32F 纹理上。
//   顶点阶段不读缓冲的 SRV（D3D11 那一侧读出来全是 0），所以这一族走纹理；一行的段数见 kMorphHitColumns。
layout(binding = 7) uniform sampler2D morph_hits;

//   骨的四格按行的次序铺开，而 mat4 的构造取的是四列：这里转一次，于是 m * v 与 CPU 那一侧同一份算式。
mat4 bone_matrix(int bone) {
    const int columns = textureSize(bone_stream, 0).x;
    const int at = bone * 4;
    const int column = at % columns;
    const int row = at / columns;
    const vec4 r0 = texelFetch(bone_stream, ivec2(column, row), 0);
    const vec4 r1 = texelFetch(bone_stream, ivec2(column + 1, row), 0);
    const vec4 r2 = texelFetch(bone_stream, ivec2(column + 2, row), 0);
    const vec4 r3 = texelFetch(bone_stream, ivec2(column + 3, row), 0);
    return mat4(vec4(r0.x, r1.x, r2.x, r3.x), vec4(r0.y, r1.y, r2.y, r3.y), vec4(r0.z, r1.z, r2.z, r3.z),
                vec4(r0.w, r1.w, r2.w, r3.w));
}

//   core/math.cppm 那几个四元数运算的同一份算式：矩阵转四元数（按迹分四支）、单位化、slerp、绕四元数转。
vec4 quat_from_matrix(mat4 m) {
    const float trace = m[0][0] + m[1][1] + m[2][2];
    vec4 q;
    if (trace > 0.0) {
        const float s = sqrt(trace + 1.0) * 2.0;
        q = vec4((m[1][2] - m[2][1]) / s, (m[2][0] - m[0][2]) / s, (m[0][1] - m[1][0]) / s, 0.25 * s);
    } else if (m[0][0] > m[1][1] && m[0][0] > m[2][2]) {
        const float s = sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2.0;
        q = vec4(0.25 * s, (m[1][0] + m[0][1]) / s, (m[2][0] + m[0][2]) / s, (m[1][2] - m[2][1]) / s);
    } else if (m[1][1] > m[2][2]) {
        const float s = sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2.0;
        q = vec4((m[1][0] + m[0][1]) / s, 0.25 * s, (m[2][1] + m[1][2]) / s, (m[2][0] - m[0][2]) / s);
    } else {
        const float s = sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2.0;
        q = vec4((m[2][0] + m[0][2]) / s, (m[2][1] + m[1][2]) / s, 0.25 * s, (m[0][1] - m[1][0]) / s);
    }
    const float length_of = sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w);
    if (length_of <= 0.0)
        return vec4(0.0, 0.0, 0.0, 1.0);
    return q / length_of;
}

vec4 quat_slerp_between(vec4 a, vec4 b, float t) {
    float cos_theta = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w;
    if (cos_theta < 0.0) {
        cos_theta = -cos_theta;
        b = -b;
    }
    if (cos_theta > 0.9995) {
        const vec4 mixed = vec4(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t,
                                 a.w + (b.w - a.w) * t);
        const float length_of = sqrt(mixed.x * mixed.x + mixed.y * mixed.y + mixed.z * mixed.z + mixed.w * mixed.w);
        return length_of <= 0.0 ? vec4(0.0, 0.0, 0.0, 1.0) : mixed / length_of;
    }
    const float theta = acos(cos_theta);
    const float sin_theta = sin(theta);
    const float wa = sin((1.0 - t) * theta) / sin_theta;
    const float wb = sin(t * theta) / sin_theta;
    return vec4(a.x * wa + b.x * wb, a.y * wa + b.y * wb, a.z * wa + b.z * wb, a.w * wa + b.w * wb);
}

vec3 quat_rotate_by(vec4 q, vec3 v) {
    const vec3 u = q.xyz;
    const vec3 t = cross(u, v) + v * q.w;
    return v + cross(u, t) * 2.0;
}

//   一个顶点的形态：偏移按它自己那一段依次叠加上去，权重是 0 的那一段不参与（与 CPU 那一侧同一个次序）。
vec3 shape_position(vec3 rest, vec4 shape) {
    vec3 position_at = rest;
    for (int k = 0; k < int(shape.w); k++) {
        const int at = int(shape.z) + k;
        const vec4 hit = texelFetch(morph_hits, ivec2(at % 2048, at / 2048), 0);
        const int key = int(hit.x);
        const float weight = morph_weights[key >> 2][key & 3];
        position_at = position_at + hit.yzw * weight;
    }
    return position_at;
}

void main() {
    const vec3 morphed_position = shape_position(position, shape);
    const int kind = int(shape.x);
    const int weights = int(shape.y);

    vec3 skinned_position = morphed_position;
    vec3 skinned_normal = normal;
    if (kind == 3 && weights >= 2) {
        //   SDEF：中心与两个偏移随权重摊平，旋转取两条骨的四元数 slerp，位移按各骨的权重加。
        const float w0 = weight.x;
        const float w1 = 1.0 - w0;
        const mat4 m0 = bone_matrix(int(bone.x));
        const mat4 m1 = bone_matrix(int(bone.y));
        const vec3 rw = sdef_r0 * w0 + sdef_r1 * w1;
        const vec3 r0 = sdef_c + sdef_r0 - rw;
        const vec3 r1 = sdef_c + sdef_r1 - rw;
        const vec3 cr0 = (sdef_c + r0) * 0.5;
        const vec3 cr1 = (sdef_c + r1) * 0.5;
        const vec4 rotation = quat_slerp_between(quat_from_matrix(m0), quat_from_matrix(m1), 1.0 - w0);
        skinned_position = quat_rotate_by(rotation, morphed_position - sdef_c) + (m0 * vec4(cr0, 1.0)).xyz * w0 +
                           (m1 * vec4(cr1, 1.0)).xyz * w1;
        skinned_normal = normalize(quat_rotate_by(rotation, normal));
    } else if ((kind == 0 || kind == 3) && weights < 2) {
        //   SDEF 只有一条骨权重时与 BDEF1 同一支（CPU 那一侧也是从这个 case 穿过去的）。
        if (weights == 1) {
            const mat4 m0 = bone_matrix(int(bone.x));
            skinned_position = (m0 * vec4(morphed_position, 1.0)).xyz;
            skinned_normal = normalize((m0 * vec4(normal, 0.0)).xyz);
        }
    } else if (kind == 2) {
        vec3 position_sum = vec3(0.0, 0.0, 0.0);
        vec3 normal_sum = vec3(0.0, 0.0, 0.0);
        float weight_sum = 0.0;
        for (int k = 0; k < 4; k++) {
            if (k >= weights)
                continue;
            const mat4 m = bone_matrix(int(bone[k]));
            position_sum = position_sum + (m * vec4(morphed_position, 1.0)).xyz * weight[k];
            normal_sum = normal_sum + (m * vec4(normal, 0.0)).xyz * weight[k];
            weight_sum += weight[k];
        }
        if (weight_sum > 0.0) {
            skinned_position = position_sum;
            skinned_normal = normalize(normal_sum);
        }
    } else if (kind == 0 || kind == 1) {
        //   BDEF1 带两条骨（资产里那一种）与 BDEF2 是同一份两骨混合：权重从第 0 格起算，另一条取 1 - w0。
        const float w0 = weight.x;
        const mat4 m0 = bone_matrix(int(bone.x));
        const mat4 m1 = weights >= 2 ? bone_matrix(int(bone.y)) : m0;
        const vec3 p0 = (m0 * vec4(morphed_position, 1.0)).xyz;
        const vec3 p1 = (m1 * vec4(morphed_position, 1.0)).xyz;
        const vec3 n0 = (m0 * vec4(normal, 0.0)).xyz;
        const vec3 n1 = (m1 * vec4(normal, 0.0)).xyz;
        skinned_position = p0 * w0 + p1 * (1.0 - w0);
        skinned_normal = normalize(n0 * w0 + n1 * (1.0 - w0));
    }

    gl_Position = viewproj * vec4(skinned_position, 1.0);
    world_normal = skinned_normal;
    out_uv = uv;
    //   蒙出来的位置已经是世界坐标，这一格随顶点一起交出去。
    world_position = skinned_position;
    //   法线跟着相机那一格走：视空间的法线是球面 uv 的取样依据，而 w = 0 就是"只取旋转部分、不平移"。
    view_normal = (view * vec4(skinned_normal, 0.0)).xyz;
}
