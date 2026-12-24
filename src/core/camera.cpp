module;

#include <cmath>
#include <string>

module mmdm.camera;

import mmdm.math;
import mmdm.text;
import mmdm.types;

namespace mmdm {

Vec3 camera_eye(const Vec3 &look_at, const Quat &rotation, float distance) {
    return look_at + quat_rotate(quat_normalize(rotation), Vec3{0.0f, 0.0f, distance});
}

static Mat4 perspective_matrix(float fov_degrees, float aspect) {
    float fov = fov_degrees;
    if (!(fov > 0.1f))
        fov = 0.1f;
    if (fov > 179.0f)
        fov = 179.0f;
    if (!(aspect > 0.0f))
        aspect = 1.0f;

    const float f = 1.0f / std::tan(fov * kPi / 360.0f);
    const float near_z = kCameraNearClip;
    const float far_z = kCameraFarClip;

    Mat4 m;
    m.m[0] = f / aspect;
    m.m[5] = f;
    m.m[10] = far_z / (far_z - near_z);
    m.m[11] = -(near_z * far_z) / (far_z - near_z);
    m.m[14] = 1.0f;
    m.m[15] = 0.0f;
    return m;
}

static Mat4 orthographic_matrix(float distance, float aspect) {
    if (!(aspect > 0.0f))
        aspect = 1.0f;
    float height = kCameraOrthoHeightPerDistance * std::fabs(distance);
    // 正交视野在 |distance|≈0 时退化成一条线：夹到极小非零高度，避免除零出 inf/nan。

    if (!(height > 1e-6f))
        height = 1e-6f;
    const float width = height * aspect;
    const float near_z = kCameraNearClip;
    const float far_z = kCameraFarClip;

    Mat4 m;
    m.m[0] = 2.0f / width;
    m.m[5] = 2.0f / height;
    m.m[10] = 1.0f / (far_z - near_z);
    m.m[11] = -near_z / (far_z - near_z);
    m.m[14] = 0.0f;
    m.m[15] = 1.0f;
    return m;
}

CameraViewProjection camera_view_projection(const CameraParameters &camera, float aspect) {
    CameraViewProjection out;
    const Mat4 world = mat4_from_trs(camera.eye, quat_normalize(camera.rotation));
    out.view = mat4_inverse_rigid(world);
    out.projection = camera.perspective ? perspective_matrix(camera.fov_degrees, aspect)
                                        : orthographic_matrix(camera.distance, aspect);
    return out;
}

bool project_world_to_pixel(const Mat4 &view, const Mat4 &projection, int width, int height, const Vec3 &point,
                            Vec2 *out, std::string *error) {
    if (out == nullptr)
        return refuse(error, TextBuilder().literal("no output pixel given"));
    if (width <= 0 || height <= 0)
        return refuse(error, TextBuilder()
                                 .literal("viewport pixels must be non-zero, got ")
                                 .integer(width)
                                 .literal("x")
                                 .integer(height));
    const float p00 = projection.m[0];
    const float p11 = projection.m[5];
    if (p00 == 0.0f || p11 == 0.0f)
        return refuse(error, TextBuilder().literal(
                                 "the projection matrix is degenerate (m[0] or m[5] is 0): it cannot be projected"));

    const Vec3 camera = mat4_transform_point(view, point);
    const bool orthographic = (projection.m[15] != 0.0f);
    float ndc_x = 0.0f;
    float ndc_y = 0.0f;
    if (orthographic) {
        ndc_x = p00 * camera.x;
        ndc_y = p11 * camera.y;
    } else {
        if (!(camera.z > 0.0f))
            return refuse(
                error, TextBuilder().literal("the point is BEHIND the camera (camera space z <= 0): under a perspective"
                                             " projection it has no pixel"));
        ndc_x = p00 * camera.x / camera.z;
        ndc_y = p11 * camera.y / camera.z;
    }
    out->x = (ndc_x + 1.0f) * 0.5f * static_cast<float>(width);
    out->y = (1.0f - ndc_y) * 0.5f * static_cast<float>(height);
    return true;
}

bool world_per_pixel_at(const Mat4 &view, const Mat4 &projection, int height, const Vec3 &point, float *out,
                        std::string *error) {
    if (out == nullptr)
        return refuse(error, TextBuilder().literal("no output length given"));
    if (height <= 0)
        return refuse(error,
                      TextBuilder().literal("viewport pixels must be non-zero, got a height of ").integer(height));
    const float p11 = projection.m[5];
    const float height_f = static_cast<float>(height);
    if (p11 == 0.0f)
        return refuse(error,
                      TextBuilder().literal("the projection matrix is degenerate (m[5] is 0): it cannot be measured"));
    const Vec3 camera = mat4_transform_point(view, point);
    const bool orthographic = (projection.m[15] != 0.0f);
    if (!orthographic && !(camera.z > 0.0f))
        return refuse(error, TextBuilder().literal(
                                 "the point is BEHIND the camera (camera space z <= 0): under a perspective projection"
                                 " it has no pixel size"));
    const float world = orthographic ? (2.0f / (p11 * height_f)) : (2.0f * camera.z / (p11 * height_f));
    if (!(world > 0.0f))
        return refuse(error, TextBuilder()
                                 .literal("the length of one pixel at this point is not positive (")
                                 .number(world)
                                 .literal(")"));
    *out = world;
    return true;
}

}
