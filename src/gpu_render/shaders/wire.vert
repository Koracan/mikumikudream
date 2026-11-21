#version 450

layout(location = 0) in vec3 position;
layout(location = 1) in vec3 color;

layout(std140, binding = 0) uniform Camera {
    layout(row_major) mat4 viewproj;
};

layout(location = 0) out vec3 v_color;

void main() {
    gl_Position = viewproj * vec4(position, 1.0);
    v_color = color;
}
