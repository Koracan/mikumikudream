#version 450

layout(location = 0) in vec3 world_normal;
layout(location = 1) in vec2 uv;
layout(location = 2) in vec3 world_position;
layout(location = 3) in vec3 view_normal;

layout(location = 0) out vec4 fragment_colour;

layout(binding = 0, row_major) uniform Camera {
    mat4 viewproj;
    mat4 view;
    vec4 eye;
    vec4 spare;
};

layout(binding = 1) uniform Material {
    vec4 diffuse;
    //   x = alpha test 的阈值，y = 1 表示这一格贴图是"解不开"的替代品
    vec4 alpha_and_marker;
    //   替代品的那个颜色（1x1 贴图上的字节与这里取的是同一份常量）
    vec4 marker_rgb;
    //   不乘材质色的那一项环境色
    vec4 ambient;
    //   高光色，w 是它的幂（材质的那个高光强度）
    vec4 specular;
    //   toon 取样轴：x = 钉住的那个坐标（另外三格空着）
    vec4 toon_axis;
    //   球面：x = 这一段的球面模式（0 关 / 1 乘算 / 2 加算），y = 球面 uv 的 y 符号
    vec4 sphere;
    //   按部位染色：rgb 是这一段所在组的颜色，a > 0.5 表示这一帧染色
    vec4 part_colour;
};

layout(binding = 2) uniform sampler2D diffuse_texture;
layout(binding = 3) uniform sampler2D toon_texture;
layout(binding = 4) uniform sampler2D sphere_texture;

void main() {
    //   染色的那一帧交出的就是这一段自己的颜色：不采贴图、不过 alpha test、不打光，于是图上每一块颜色都只说
    //   "这片表面属于哪一组"，与答案里那张对照表逐行对得上。
    if (part_colour.a > 0.5) {
        fragment_colour = vec4(part_colour.rgb, 1.0);
        return;
    }
    const vec3 normal = normalize(world_normal);
    const vec3 unit_view_normal = normalize(view_normal);
    const vec3 light = normalize(vec3(0.35, 0.80, -0.45));
    const vec4 texel = texture(diffuse_texture, uv);
    //   alpha test 比的是贴图自己的 alpha：材质不透明度不参与这一比，它留给混合。
    if (texel.a < alpha_and_marker.x)
        discard;
    //   能解开的贴图：基色是材质色乘贴图色。解不开的那一格：基色直接是标记色，不乘材质色。
    vec3 base = alpha_and_marker.y > 0.5 ? marker_rgb.rgb : diffuse.rgb * texel.rgb;
    //   球面：视空间法线的 xy 映到 uv（它贴着屏幕、不跟着模型转，依据就是这一格）。乘算与加算只碰 RGB：
    //   球面自己的 alpha 既不进 alpha test，也不进最终 alpha。
    if (sphere.x > 0.5) {
        const vec2 sphere_uv = vec2(0.5 + 0.5 * unit_view_normal.x, 0.5 + 0.5 * sphere.y * unit_view_normal.y);
        const vec3 tint = texture(sphere_texture, sphere_uv).rgb;
        base = sphere.x < 1.5 ? base * tint : base + tint;
    }
    //   toon：0.5 - 0.5·N·L 走一个坐标、另一个钉在 0.5，采到的那一格就是这一档的明暗。
    const vec2 toon_uv = vec2(toon_axis.x, 0.5 - 0.5 * dot(normal, light));
    const vec3 ramp = texture(toon_texture, toon_uv).rgb;
    //   高光：Blinn-Phong，幂就是材质的那个数；幂不大于 0 的材质没有高光。
    const vec3 to_camera = normalize(eye.xyz - world_position);
    const vec3 half_vector = normalize(light + to_camera);
    const float highlight = specular.w > 0.0 ? pow(clamp(dot(normal, half_vector), 0.0, 1.0), specular.w) : 0.0;
    //   环境色按一个份额抬亮基色：它乘的是一个标量，不是往每个通道上加一份白（PMX 里几乎所有材质的
    //   环境色都是 0.5，直接加会把整张画面冲成白）。
    const vec3 lit = base * (ramp + ambient.rgb * ambient.w) + specular.rgb * highlight;
    //   alpha = 贴图 alpha × 材质不透明度，就是这一格在混合里的权重：两档管线都混合，于是 alpha 为 1 的那一片
    //   与不混合逐位相同，作者描在 0 与 1 之间的软边按它那份浓度压上去。
    fragment_colour = vec4(clamp(lit, 0.0, 1.0), texel.a * diffuse.a);
}
