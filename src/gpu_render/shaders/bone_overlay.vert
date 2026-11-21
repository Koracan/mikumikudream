#version 450

layout(location = 0) in vec3 corner;
layout(location = 1) in vec4 ends;
layout(location = 2) in vec4 sides;
layout(location = 3) in vec4 paint;
layout(location = 4) in vec4 fill;

layout(location = 0) out vec3 vertex_colour;

layout(binding = 0, row_major) uniform Pixels {
    mat4 pixels;
};

vec3 colour(float slot, vec3 stroke, vec3 middle, vec3 solid) {
    if (slot > 2.5)
        return stroke;
    if (slot > 1.5)
        return solid;
    if (slot > 0.5)
        return middle;
    return stroke;
}

void main() {
    const vec3 stroke = vec3(sides.z, sides.w, paint.x);
    const vec3 middle = vec3(paint.y, paint.z, paint.w);
    const vec3 solid = vec3(fill.x, fill.y, fill.z);
    vec2 at;
    if (corner.z > 2.5) {
        const vec2 line_end = corner.y > 0.5 ? ends.zw : ends.xy;
        at = line_end + sides.xy * corner.x;
    } else {
        at = ends.xy + corner.xy;
    }
    gl_Position = pixels * vec4(at, 0.0, 1.0);
    vertex_colour = colour(corner.z, stroke, middle, solid);
}
