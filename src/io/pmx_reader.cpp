module;

#include "core/path_text.h"
#include "io/nanoem_support.h"
#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <memory>
#include <string>
#include <system_error>
#include <utility>
#include <vector>

module mmdm.pmx;

import mmdm.model;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace {

std::atomic<long long> model_parse_count{0};

const char *joint_type_consequence(JointType type) {
    switch (type) {
    case JointType::Spring6Dof:
        return "a 6DOF spring (btGeneric6DofSpringConstraint): the file's limits and stiffness are used as-is";
    case JointType::Dof6:
        return "btGeneric6DofConstraint with the file's limits (approximate: MMD's exact interpretation of this type "
               "is not verified)";
    case JointType::P2P:
        return "btPoint2PointConstraint (approximate): the two bodies keep the joint point coincident, and because a "
               "point-to-point constraint has no limits the file's limits are ignored";
    case JointType::ConeTwist:
        return "btConeTwistConstraint (approximate): the swing/twist spans come from max(|lower|, |upper|) of the "
               "angular limits and the axis assignment is not verified against MMD";
    case JointType::Slider:
        return "btSliderConstraint (approximate): only the joint frame's X axis slides/rotates, the file's Y/Z "
               "limits are ignored";
    case JointType::Hinge:
        return "btHingeConstraint (approximate): the frame's X axis is the hinge axis and only the angular X limits "
               "are used; non-zero linear limits are ignored (a hinge has no linear DOF in Bullet)";
    case JointType::Unknown:
    default:
        return "an unknown type; the physics layer falls back to a 6DOF spring constraint";
    }
}

using namespace mmdm::nanoem_support;

struct PmxHeader {
    bool is_pmx = false;
    bool is_pmd = false;
    float version = 0.0f;
    int info_length = 0;
    int text_encoding = 0;
    int additional_uv_count = 0;
    int index_size[6] = {0};
    std::string format;
};

bool parse_header(const std::vector<std::uint8_t> &bytes, PmxHeader &header, std::string &error) {
    if (bytes.size() < 4) {
        error = TextBuilder()
                    .literal("file is too short to carry a model signature (")
                    .integer(static_cast<long long>(bytes.size()))
                    .literal(" bytes)")
                    .take();
        return false;
    }
    const std::uint8_t *p = bytes.data();
    const bool pmx = std::memcmp(p, "PMX ", 4) == 0;
    const bool pmd = std::memcmp(p, "Pmd", 3) == 0;
    if (!pmx && !pmd) {
        error = "not a PMX/PMD file: the signature is neither 'PMX ' nor 'Pmd'";
        return false;
    }
    if (pmd) {
        header.is_pmd = true;
        header.format = "PMD 1.0";
        return true;
    }
    header.is_pmx = true;
    if (bytes.size() < 17) {
        error = TextBuilder()
                    .literal("PMX header is truncated: need at least 17 bytes, got ")
                    .integer(static_cast<long long>(bytes.size()))
                    .take();
        return false;
    }
    std::memcpy(&header.version, p + 4, 4);
    if (!(header.version >= 1.0f && header.version < 3.0f)) {
        error = TextBuilder()
                    .literal("PMX version ")
                    .literal(std::to_string(header.version))
                    .literal(" is outside the supported range [1.0, 3.0)")
                    .take();
        return false;
    }
    header.info_length = p[8];
    // nanoem 对畸形 PMX（info_length != 8）会返回成功却给出空模型：必须自检。

    if (header.info_length != 8) {
        error = TextBuilder()
                    .literal("PMX header info_length is ")
                    .integer(static_cast<long long>(header.info_length))
                    .literal(", expected 8 -- nanoem reports success with an EMPTY model in this case, so we refuse "
                             "the file")
                    .take();
        return false;
    }
    header.text_encoding = p[9];
    if (header.text_encoding != 0 && header.text_encoding != 1) {
        error = TextBuilder()
                    .literal("PMX header text encoding flag is ")
                    .integer(static_cast<long long>(header.text_encoding))
                    .literal(", expected 0 (UTF-16LE) or 1 (UTF-8)")
                    .take();
        return false;
    }
    header.additional_uv_count = p[10];
    if (header.additional_uv_count < 0 || header.additional_uv_count > 4) {
        error = TextBuilder()
                    .literal("PMX header additional UV count is ")
                    .integer(static_cast<long long>(header.additional_uv_count))
                    .literal(", expected 0..4")
                    .take();
        return false;
    }
    const char *names[6] = {"vertex", "texture", "material", "bone", "morph", "rigid body"};
    for (int i = 0; i < 6; i++) {
        const int size = p[11 + i];
        header.index_size[i] = size;
        if (size < 1 || size > 4) {
            error = TextBuilder()
                        .literal("PMX header ")
                        .literal(names[i])
                        .literal(" index size is ")
                        .integer(static_cast<long long>(size))
                        .literal(", expected 1..4")
                        .take();
            return false;
        }
    }
    header.format = header.version >= 2.1f ? "PMX 2.1" : "PMX 2.0";
    return true;
}

int object_index(const nanoem_model_object_t *object) {
    if (object == nullptr) {
        return -1;
    }
    return static_cast<int>(nanoemModelObjectGetIndex(object));
}

int bone_index(const nanoem_model_bone_t *bone) {
    return bone != nullptr ? object_index(nanoemModelBoneGetModelObject(bone)) : -1;
}

int rigid_body_index(const nanoem_model_rigid_body_t *body) {
    return body != nullptr ? object_index(nanoemModelRigidBodyGetModelObject(body)) : -1;
}

int morph_index(const nanoem_model_morph_t *morph) {
    return morph != nullptr ? object_index(nanoemModelMorphGetModelObject(morph)) : -1;
}

int material_index(const nanoem_model_material_t *material) {
    return material != nullptr ? object_index(nanoemModelMaterialGetModelObject(material)) : -1;
}

int vertex_index(const nanoem_model_vertex_t *vertex) {
    return vertex != nullptr ? object_index(nanoemModelVertexGetModelObject(vertex)) : -1;
}

int texture_index(const nanoem_model_texture_t *texture) {
    return texture != nullptr ? object_index(nanoemModelTextureGetModelObject(texture)) : -1;
}

void convert_vertices(nanoem_model_t *model, ModelAsset &out, std::string &error) {
    nanoem_rsize_t count = 0;
    const auto *vertices = nanoemModelGetAllVertexObjects(model, &count);
    out.additional_uv_count = static_cast<std::size_t>(nanoemModelGetAdditionalUVSize(model));
    out.vertices.resize(static_cast<std::size_t>(count));
    if (out.additional_uv_count > 0) {
        out.additional_uvs.resize(static_cast<std::size_t>(count) * out.additional_uv_count);
    }
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_model_vertex_t *source = vertices[i];
        Vertex &vertex = out.vertices[static_cast<std::size_t>(i)];
        vertex.origin = to_vec3(nanoemModelVertexGetOrigin(source));
        vertex.normal = to_vec3(nanoemModelVertexGetNormal(source));
        const nanoem_f32_t *uv = nanoemModelVertexGetTexCoord(source);
        if (uv != nullptr) {
            vertex.texcoord.x = uv[0];
            vertex.texcoord.y = uv[1];
        }
        for (std::size_t k = 0; k < out.additional_uv_count; k++) {
            out.additional_uvs[static_cast<std::size_t>(i) * out.additional_uv_count + k] =
                to_vec4(nanoemModelVertexGetAdditionalUV(source, static_cast<nanoem_rsize_t>(k)));
        }
        vertex.edge_scale = nanoemModelVertexGetEdgeSize(source);
        switch (nanoemModelVertexGetType(source)) {
        case NANOEM_MODEL_VERTEX_TYPE_BDEF1:
            vertex.bone_type = VertexBoneType::Bdef1;
            break;
        case NANOEM_MODEL_VERTEX_TYPE_BDEF2:
            vertex.bone_type = VertexBoneType::Bdef2;
            break;
        case NANOEM_MODEL_VERTEX_TYPE_BDEF4:
            vertex.bone_type = VertexBoneType::Bdef4;
            break;
        case NANOEM_MODEL_VERTEX_TYPE_SDEF:
            vertex.bone_type = VertexBoneType::Sdef;
            break;
        case NANOEM_MODEL_VERTEX_TYPE_QDEF:
            vertex.bone_type = VertexBoneType::Qdef;
            break;
        default:
            vertex.bone_type = VertexBoneType::Unknown;
            error = TextBuilder()
                        .literal("vertex ")
                        .integer(static_cast<long long>(i))
                        .literal(" has an unknown skinning type")
                        .take();
            return;
        }
        int weights = 1;
        if (vertex.bone_type == VertexBoneType::Bdef2 || vertex.bone_type == VertexBoneType::Sdef) {
            weights = 2;
        } else if (vertex.bone_type == VertexBoneType::Bdef4 || vertex.bone_type == VertexBoneType::Qdef) {
            weights = 4;
        }
        vertex.num_bone_weights = weights;
        for (int k = 0; k < weights; k++) {
            vertex.bone_weights[static_cast<std::size_t>(k)].bone =
                bone_index(nanoemModelVertexGetBoneObject(source, static_cast<nanoem_rsize_t>(k)));
            vertex.bone_weights[static_cast<std::size_t>(k)].weight =
                nanoemModelVertexGetBoneWeight(source, static_cast<nanoem_rsize_t>(k));
        }
        if (vertex.bone_type == VertexBoneType::Sdef) {
            vertex.sdef_c = to_vec3(nanoemModelVertexGetSdefC(source));
            vertex.sdef_r0 = to_vec3(nanoemModelVertexGetSdefR0(source));
            vertex.sdef_r1 = to_vec3(nanoemModelVertexGetSdefR1(source));
        }
    }
}

void convert_indices(nanoem_model_t *model, ModelAsset &out) {
    nanoem_rsize_t count = 0;
    const nanoem_u32_t *indices = nanoemModelGetAllVertexIndices(model, &count);
    out.indices.assign(indices, indices + static_cast<std::size_t>(count));
}

void convert_bones(nanoem_unicode_string_factory_t *factory, nanoem_model_t *model, ModelAsset &out) {
    nanoem_rsize_t count = 0;
    const auto *bones = nanoemModelGetAllBoneObjects(model, &count);
    out.skeleton.bones.resize(static_cast<std::size_t>(count));
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_model_bone_t *source = bones[i];
        Bone &bone = out.skeleton.bones[static_cast<std::size_t>(i)];
        bone.index = static_cast<BoneIndex>(i);
        bone.name = to_utf8(factory, nanoemModelBoneGetName(source, NANOEM_LANGUAGE_TYPE_JAPANESE));
        bone.name_en = to_utf8(factory, nanoemModelBoneGetName(source, NANOEM_LANGUAGE_TYPE_ENGLISH));
        bone.parent = bone_index(nanoemModelBoneGetParentBoneObject(source));
        bone.deform_layer = nanoemModelBoneGetStageIndex(source);
        bone.origin = to_vec3(nanoemModelBoneGetOrigin(source));
        bone.movable = nanoemModelBoneIsMovable(source) != 0;
        bone.rotateable = nanoemModelBoneIsRotateable(source) != 0;
        bone.visible = nanoemModelBoneIsVisible(source) != 0;
        bone.user_handleable = nanoemModelBoneIsUserHandleable(source) != 0;
        bone.deform_after_physics = nanoemModelBoneIsAffectedByPhysicsSimulation(source) != 0;
        bone.append.translation = nanoemModelBoneHasInherentTranslation(source) != 0;
        bone.append.orientation = nanoemModelBoneHasInherentOrientation(source) != 0;
        bone.append.local = nanoemModelBoneHasLocalInherent(source) != 0;
        bone.append.external = nanoemModelBoneHasExternalParentBone(source) != 0;
        if (bone.append.translation || bone.append.orientation) {
            bone.append.parent = bone_index(nanoemModelBoneGetInherentParentBoneObject(source));
            bone.append.ratio = nanoemModelBoneGetInherentCoefficient(source);
        }
        const bool has_destination_bone = nanoemModelBoneHasDestinationBone(source) != 0;
        if (has_destination_bone) {
            bone.connection_bone = bone_index(nanoemModelBoneGetTargetBoneObject(source));
            bone.has_connection_bone = bone.connection_bone >= 0;
        } else {
            bone.connection_offset = to_vec3(nanoemModelBoneGetDestinationOrigin(source));
        }
        if (nanoemModelBoneHasFixedAxis(source)) {
            bone.has_fixed_axis = true;
            bone.fixed_axis = to_vec3(nanoemModelBoneGetFixedAxis(source));
        }
        if (nanoemModelBoneHasLocalAxes(source)) {
            bone.has_local_axes = true;
            bone.local_x_axis = to_vec3(nanoemModelBoneGetLocalXAxis(source));
            bone.local_z_axis = to_vec3(nanoemModelBoneGetLocalZAxis(source));
        }
        if (nanoemModelBoneHasConstraint(source)) {
            const nanoem_model_constraint_t *constraint = nanoemModelBoneGetConstraintObject(source);
            bone.ik.enabled = true;
            bone.ik.target = bone_index(nanoemModelConstraintGetEffectorBoneObject(constraint));
            bone.ik.iteration_count = nanoemModelConstraintGetNumIterations(constraint);
            if (bone.ik.iteration_count < 0) {
                bone.ik.iteration_count = 0;
            }
            bone.ik.angle_limit = nanoemModelConstraintGetAngleLimit(constraint);
            nanoem_rsize_t num_joints = 0;
            const auto *joints = nanoemModelConstraintGetAllJointObjects(constraint, &num_joints);
            bone.ik.joint_limits.resize(static_cast<std::size_t>(num_joints));
            for (nanoem_rsize_t k = 0; k < num_joints; k++) {
                IkJointLimit &limit = bone.ik.joint_limits[static_cast<std::size_t>(k)];
                limit.bone = bone_index(nanoemModelConstraintJointGetBoneObject(joints[k]));
                limit.has_angle_limit = nanoemModelConstraintJointHasAngleLimit(joints[k]) != 0;
                limit.lower_limit = to_vec3(nanoemModelConstraintJointGetLowerLimit(joints[k]));
                limit.upper_limit = to_vec3(nanoemModelConstraintJointGetUpperLimit(joints[k]));
            }
        }
    }
}

void convert_materials(nanoem_unicode_string_factory_t *factory, nanoem_model_t *model, ModelAsset &out) {
    nanoem_rsize_t count = 0;
    const auto *materials = nanoemModelGetAllMaterialObjects(model, &count);
    out.materials.resize(static_cast<std::size_t>(count));
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_model_material_t *source = materials[i];
        Material &material = out.materials[static_cast<std::size_t>(i)];
        material.name = to_utf8(factory, nanoemModelMaterialGetName(source, NANOEM_LANGUAGE_TYPE_JAPANESE));
        material.name_en = to_utf8(factory, nanoemModelMaterialGetName(source, NANOEM_LANGUAGE_TYPE_ENGLISH));
        material.diffuse = to_vec4(nanoemModelMaterialGetDiffuseColor(source));
        material.diffuse.w = nanoemModelMaterialGetDiffuseOpacity(source);
        material.ambient = to_vec3(nanoemModelMaterialGetAmbientColor(source));
        material.specular = to_vec3(nanoemModelMaterialGetSpecularColor(source));
        material.specular_power = nanoemModelMaterialGetSpecularPower(source);
        material.edge_color = to_vec3(nanoemModelMaterialGetEdgeColor(source));
        material.edge_size = nanoemModelMaterialGetEdgeSize(source);
        material.diffuse_texture = texture_index(nanoemModelMaterialGetDiffuseTextureObject(source));
        material.sphere_texture = texture_index(nanoemModelMaterialGetSphereMapTextureObject(source));
        material.toon_texture = nanoemModelMaterialGetToonTextureIndex(source);
        material.toon_is_shared = nanoemModelMaterialIsToonShared(source) != 0;
        material.sphere_mode = static_cast<int>(nanoemModelMaterialGetSphereMapTextureType(source));
        material.edge_enabled = nanoemModelMaterialIsEdgeEnabled(source) != 0;
        material.culling_disabled = nanoemModelMaterialIsCullingDisabled(source) != 0;
        material.casting_shadow = nanoemModelMaterialIsCastingShadowEnabled(source) != 0;
        material.casting_shadow_map = nanoemModelMaterialIsCastingShadowMapEnabled(source) != 0;
        material.shadow_map_enabled = nanoemModelMaterialIsShadowMapEnabled(source) != 0;
        material.vertex_color_enabled = nanoemModelMaterialIsVertexColorEnabled(source) != 0;
        material.point_draw = nanoemModelMaterialIsPointDrawEnabled(source) != 0;
        material.line_draw = nanoemModelMaterialIsLineDrawEnabled(source) != 0;
        material.vertex_index_count = static_cast<std::uint32_t>(nanoemModelMaterialGetNumVertexIndices(source));
    }
}

void convert_textures(nanoem_unicode_string_factory_t *factory, nanoem_model_t *model, ModelAsset &out) {
    nanoem_rsize_t count = 0;
    const auto *textures = nanoemModelGetAllTextureObjects(model, &count);
    out.textures.resize(static_cast<std::size_t>(count));
    for (nanoem_rsize_t i = 0; i < count; i++) {
        out.textures[static_cast<std::size_t>(i)].path = to_utf8(factory, nanoemModelTextureGetPath(textures[i]));
    }
}

void convert_morphs(nanoem_unicode_string_factory_t *factory, nanoem_model_t *model, ModelAsset &out) {
    nanoem_rsize_t count = 0;
    const auto *morphs = nanoemModelGetAllMorphObjects(model, &count);
    out.morphs.resize(static_cast<std::size_t>(count));
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_model_morph_t *source = morphs[i];
        Morph &morph = out.morphs[static_cast<std::size_t>(i)];
        morph.name = to_utf8(factory, nanoemModelMorphGetName(source, NANOEM_LANGUAGE_TYPE_JAPANESE));
        morph.name_en = to_utf8(factory, nanoemModelMorphGetName(source, NANOEM_LANGUAGE_TYPE_ENGLISH));
        switch (nanoemModelMorphGetCategory(source)) {
        case NANOEM_MODEL_MORPH_CATEGORY_BASE:
            morph.category = MorphCategory::System;
            break;
        case NANOEM_MODEL_MORPH_CATEGORY_EYEBROW:
            morph.category = MorphCategory::Eyebrow;
            break;
        case NANOEM_MODEL_MORPH_CATEGORY_EYE:
            morph.category = MorphCategory::Eye;
            break;
        case NANOEM_MODEL_MORPH_CATEGORY_LIP:
            morph.category = MorphCategory::Mouth;
            break;
        case NANOEM_MODEL_MORPH_CATEGORY_OTHER:
            morph.category = MorphCategory::Other;
            break;
        default:
            morph.category = MorphCategory::Unknown;
            break;
        }
        switch (nanoemModelMorphGetType(source)) {
        case NANOEM_MODEL_MORPH_TYPE_GROUP:
            morph.type = MorphType::Group;
            break;
        case NANOEM_MODEL_MORPH_TYPE_VERTEX:
            morph.type = MorphType::Vertex;
            break;
        case NANOEM_MODEL_MORPH_TYPE_BONE:
            morph.type = MorphType::Bone;
            break;
        case NANOEM_MODEL_MORPH_TYPE_TEXTURE:
            morph.type = MorphType::Texture;
            break;
        case NANOEM_MODEL_MORPH_TYPE_UVA1:
            morph.type = MorphType::Uv1;
            break;
        case NANOEM_MODEL_MORPH_TYPE_UVA2:
            morph.type = MorphType::Uv2;
            break;
        case NANOEM_MODEL_MORPH_TYPE_UVA3:
            morph.type = MorphType::Uv3;
            break;
        case NANOEM_MODEL_MORPH_TYPE_UVA4:
            morph.type = MorphType::Uv4;
            break;
        case NANOEM_MODEL_MORPH_TYPE_MATERIAL:
            morph.type = MorphType::Material;
            break;
        case NANOEM_MODEL_MORPH_TYPE_FLIP:
            morph.type = MorphType::Flip;
            break;
        case NANOEM_MODEL_MORPH_TYPE_IMPULUSE:
            morph.type = MorphType::Impulse;
            break;
        default:
            morph.type = MorphType::Unknown;
            break;
        }
        nanoem_rsize_t n = 0;
        if (const auto *items = nanoemModelMorphGetAllVertexMorphObjects(source, &n)) {
            morph.vertices.resize(static_cast<std::size_t>(n));
            for (nanoem_rsize_t k = 0; k < n; k++) {
                morph.vertices[static_cast<std::size_t>(k)].vertex =
                    static_cast<std::uint32_t>(vertex_index(nanoemModelMorphVertexGetVertexObject(items[k])));
                morph.vertices[static_cast<std::size_t>(k)].offset =
                    to_vec3(nanoemModelMorphVertexGetPosition(items[k]));
            }
        }
        if (const auto *items = nanoemModelMorphGetAllUVMorphObjects(source, &n)) {
            morph.uvs.resize(static_cast<std::size_t>(n));
            for (nanoem_rsize_t k = 0; k < n; k++) {
                morph.uvs[static_cast<std::size_t>(k)].vertex =
                    static_cast<std::uint32_t>(vertex_index(nanoemModelMorphUVGetVertexObject(items[k])));
                morph.uvs[static_cast<std::size_t>(k)].offset = to_vec4(nanoemModelMorphUVGetPosition(items[k]));
            }
        }
        if (const auto *items = nanoemModelMorphGetAllBoneMorphObjects(source, &n)) {
            morph.bones.resize(static_cast<std::size_t>(n));
            for (nanoem_rsize_t k = 0; k < n; k++) {
                MorphBoneOffset &item = morph.bones[static_cast<std::size_t>(k)];
                item.bone = bone_index(nanoemModelMorphBoneGetBoneObject(items[k]));
                item.translation = to_vec3(nanoemModelMorphBoneGetTranslation(items[k]));
                item.orientation = to_vec4(nanoemModelMorphBoneGetOrientation(items[k]));
            }
        }
        if (const auto *items = nanoemModelMorphGetAllGroupMorphObjects(source, &n)) {
            morph.groups.resize(static_cast<std::size_t>(n));
            for (nanoem_rsize_t k = 0; k < n; k++) {
                morph.groups[static_cast<std::size_t>(k)].morph =
                    morph_index(nanoemModelMorphGroupGetMorphObject(items[k]));
                morph.groups[static_cast<std::size_t>(k)].weight = nanoemModelMorphGroupGetWeight(items[k]);
            }
        }
        if (const auto *items = nanoemModelMorphGetAllFlipMorphObjects(source, &n)) {
            morph.flips.resize(static_cast<std::size_t>(n));
            for (nanoem_rsize_t k = 0; k < n; k++) {
                morph.flips[static_cast<std::size_t>(k)].morph =
                    morph_index(nanoemModelMorphFlipGetMorphObject(items[k]));
                morph.flips[static_cast<std::size_t>(k)].weight = nanoemModelMorphFlipGetWeight(items[k]);
            }
        }
        if (const auto *items = nanoemModelMorphGetAllImpulseMorphObjects(source, &n)) {
            morph.impulses.resize(static_cast<std::size_t>(n));
            for (nanoem_rsize_t k = 0; k < n; k++) {
                MorphImpulseOffset &impulse = morph.impulses[static_cast<std::size_t>(k)];
                impulse.rigid_body = rigid_body_index(nanoemModelMorphImpulseGetRigidBodyObject(items[k]));
                impulse.local = nanoemModelMorphImpulseIsLocal(items[k]) != 0;
                impulse.velocity = to_vec3(nanoemModelMorphImpulseGetVelocity(items[k]));
                impulse.torque = to_vec3(nanoemModelMorphImpulseGetTorque(items[k]));
            }
        }
        if (const auto *items = nanoemModelMorphGetAllMaterialMorphObjects(source, &n)) {
            morph.materials.resize(static_cast<std::size_t>(n));
            for (nanoem_rsize_t k = 0; k < n; k++) {
                const nanoem_model_morph_material_t *item = items[k];
                MorphMaterialOffset &material = morph.materials[static_cast<std::size_t>(k)];
                material.material = material_index(nanoemModelMorphMaterialGetMaterialObject(item));
                material.operation = static_cast<int>(nanoemModelMorphMaterialGetOperationType(item));
                material.ambient = to_vec3(nanoemModelMorphMaterialGetAmbientColor(item));
                material.diffuse = to_vec3(nanoemModelMorphMaterialGetDiffuseColor(item));
                material.specular = to_vec3(nanoemModelMorphMaterialGetSpecularColor(item));
                material.edge_color = to_vec3(nanoemModelMorphMaterialGetEdgeColor(item));
                material.diffuse_opacity = nanoemModelMorphMaterialGetDiffuseOpacity(item);
                material.edge_opacity = nanoemModelMorphMaterialGetEdgeOpacity(item);
                material.specular_power = nanoemModelMorphMaterialGetSpecularPower(item);
                material.edge_size = nanoemModelMorphMaterialGetEdgeSize(item);
                material.texture_blend = to_vec4(nanoemModelMorphMaterialGetDiffuseTextureBlend(item));
                material.sphere_blend = to_vec4(nanoemModelMorphMaterialGetSphereMapTextureBlend(item));
                material.toon_blend = to_vec4(nanoemModelMorphMaterialGetToonTextureBlend(item));
            }
        }
    }
}

void convert_display_frames(nanoem_unicode_string_factory_t *factory, nanoem_model_t *model, ModelAsset &out) {
    nanoem_rsize_t count = 0;
    const auto *labels = nanoemModelGetAllLabelObjects(model, &count);
    out.display_frames.resize(static_cast<std::size_t>(count));
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_model_label_t *source = labels[i];
        DisplayFrame &frame = out.display_frames[static_cast<std::size_t>(i)];
        frame.name = to_utf8(factory, nanoemModelLabelGetName(source, NANOEM_LANGUAGE_TYPE_JAPANESE));
        frame.name_en = to_utf8(factory, nanoemModelLabelGetName(source, NANOEM_LANGUAGE_TYPE_ENGLISH));
        frame.special = nanoemModelLabelIsSpecial(source) != 0;
        nanoem_rsize_t n = 0;
        const auto *items = nanoemModelLabelGetAllItemObjects(source, &n);
        frame.items.resize(static_cast<std::size_t>(n));
        for (nanoem_rsize_t k = 0; k < n; k++) {
            DisplayFrameItem &item = frame.items[static_cast<std::size_t>(k)];
            switch (nanoemModelLabelItemGetType(items[k])) {
            case NANOEM_MODEL_LABEL_ITEM_TYPE_BONE:
                item.type = DisplayFrameItemType::Bone;
                item.bone = bone_index(nanoemModelLabelItemGetBoneObject(items[k]));
                break;
            case NANOEM_MODEL_LABEL_ITEM_TYPE_MORPH:
                item.type = DisplayFrameItemType::Morph;
                item.morph = morph_index(nanoemModelLabelItemGetMorphObject(items[k]));
                break;
            default:
                item.type = DisplayFrameItemType::Unknown;
                break;
            }
        }
    }
}

void convert_rigid_bodies(nanoem_unicode_string_factory_t *factory, nanoem_model_t *model, ModelAsset &out) {
    nanoem_rsize_t count = 0;
    const auto *bodies = nanoemModelGetAllRigidBodyObjects(model, &count);
    out.rigid_bodies.resize(static_cast<std::size_t>(count));
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_model_rigid_body_t *source = bodies[i];
        RigidBody &body = out.rigid_bodies[static_cast<std::size_t>(i)];
        body.name = to_utf8(factory, nanoemModelRigidBodyGetName(source, NANOEM_LANGUAGE_TYPE_JAPANESE));
        body.name_en = to_utf8(factory, nanoemModelRigidBodyGetName(source, NANOEM_LANGUAGE_TYPE_ENGLISH));
        body.bone = bone_index(nanoemModelRigidBodyGetBoneObject(source));
        body.collision_group = nanoemModelRigidBodyGetCollisionGroupId(source);
        body.collision_mask = static_cast<std::uint16_t>(nanoemModelRigidBodyGetCollisionMask(source) & 0xFFFF);
        switch (nanoemModelRigidBodyGetShapeType(source)) {
        case NANOEM_MODEL_RIGID_BODY_SHAPE_TYPE_SPHERE:
            body.shape = RigidBodyShape::Sphere;
            break;
        case NANOEM_MODEL_RIGID_BODY_SHAPE_TYPE_BOX:
            body.shape = RigidBodyShape::Box;
            break;
        case NANOEM_MODEL_RIGID_BODY_SHAPE_TYPE_CAPSULE:
            body.shape = RigidBodyShape::Capsule;
            break;
        default:
            body.shape = RigidBodyShape::Unknown;
            break;
        }
        switch (nanoemModelRigidBodyGetTransformType(source)) {
        case NANOEM_MODEL_RIGID_BODY_TRANSFORM_TYPE_FROM_BONE_TO_SIMULATION:
            body.mode = RigidBodyMode::FollowBone;
            break;
        case NANOEM_MODEL_RIGID_BODY_TRANSFORM_TYPE_FROM_SIMULATION_TO_BONE:
            body.mode = RigidBodyMode::Physics;
            break;
        case NANOEM_MODEL_RIGID_BODY_TRANSFORM_TYPE_FROM_BONE_ORIENTATION_AND_SIMULATION_TO_BONE:
            body.mode = RigidBodyMode::PhysicsAndBone;
            break;
        default:
            body.mode = RigidBodyMode::Unknown;
            break;
        }
        body.size = to_vec3(nanoemModelRigidBodyGetShapeSize(source));
        body.origin = to_vec3(nanoemModelRigidBodyGetOrigin(source));
        body.orientation = to_vec3(nanoemModelRigidBodyGetOrientation(source));
        body.mass = nanoemModelRigidBodyGetMass(source);
        body.linear_damping = nanoemModelRigidBodyGetLinearDamping(source);
        body.angular_damping = nanoemModelRigidBodyGetAngularDamping(source);
        body.restitution = nanoemModelRigidBodyGetRestitution(source);
        body.friction = nanoemModelRigidBodyGetFriction(source);
        body.bone_relative_position = nanoemModelRigidBodyIsBoneRelativePosition(source) != 0;
    }
}

void convert_joints(nanoem_unicode_string_factory_t *factory, nanoem_model_t *model, ModelAsset &out) {
    nanoem_rsize_t count = 0;
    const auto *joints = nanoemModelGetAllJointObjects(model, &count);
    out.joints.resize(static_cast<std::size_t>(count));
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_model_joint_t *source = joints[i];
        Joint &joint = out.joints[static_cast<std::size_t>(i)];
        joint.name = to_utf8(factory, nanoemModelJointGetName(source, NANOEM_LANGUAGE_TYPE_JAPANESE));
        joint.name_en = to_utf8(factory, nanoemModelJointGetName(source, NANOEM_LANGUAGE_TYPE_ENGLISH));
        joint.rigid_body_a = rigid_body_index(nanoemModelJointGetRigidBodyAObject(source));
        joint.rigid_body_b = rigid_body_index(nanoemModelJointGetRigidBodyBObject(source));
        joint.origin = to_vec3(nanoemModelJointGetOrigin(source));
        joint.orientation = to_vec3(nanoemModelJointGetOrientation(source));
        joint.linear_lower_limit = to_vec3(nanoemModelJointGetLinearLowerLimit(source));
        joint.linear_upper_limit = to_vec3(nanoemModelJointGetLinearUpperLimit(source));
        joint.angular_lower_limit = to_vec3(nanoemModelJointGetAngularLowerLimit(source));
        joint.angular_upper_limit = to_vec3(nanoemModelJointGetAngularUpperLimit(source));
        joint.linear_stiffness = to_vec3(nanoemModelJointGetLinearStiffness(source));
        joint.angular_stiffness = to_vec3(nanoemModelJointGetAngularStiffness(source));
        const int joint_type_byte = static_cast<int>(nanoemModelJointGetType(source));
        joint.type_byte = joint_type_byte;
        switch (joint_type_byte) {
        case NANOEM_MODEL_JOINT_TYPE_GENERIC_6DOF_SPRING_CONSTRAINT:
            joint.type = JointType::Spring6Dof;
            break;
        case NANOEM_MODEL_JOINT_TYPE_GENERIC_6DOF_CONSTRAINT:
            joint.type = JointType::Dof6;
            break;
        case NANOEM_MODEL_JOINT_TYPE_POINT2POINT_CONSTRAINT:
            joint.type = JointType::P2P;
            break;
        case NANOEM_MODEL_JOINT_TYPE_CONE_TWIST_CONSTRAINT:
            joint.type = JointType::ConeTwist;
            break;
        case NANOEM_MODEL_JOINT_TYPE_SLIDER_CONSTRAINT:
            joint.type = JointType::Slider;
            break;
        case NANOEM_MODEL_JOINT_TYPE_HINGE_CONSTRAINT:
            joint.type = JointType::Hinge;
            break;
        default:
            joint.type = JointType::Unknown;
            break;
        }
    }
}

void convert_soft_bodies(nanoem_unicode_string_factory_t *factory, nanoem_model_t *model, ModelAsset &out) {
    nanoem_rsize_t count = 0;
    const auto *bodies = nanoemModelGetAllSoftBodyObjects(model, &count);
    out.soft_bodies.resize(static_cast<std::size_t>(count));
    for (nanoem_rsize_t i = 0; i < count; i++) {
        const nanoem_model_soft_body_t *source = bodies[i];
        SoftBody &body = out.soft_bodies[static_cast<std::size_t>(i)];
        body.name = to_utf8(factory, nanoemModelSoftBodyGetName(source, NANOEM_LANGUAGE_TYPE_JAPANESE));
        body.name_en = to_utf8(factory, nanoemModelSoftBodyGetName(source, NANOEM_LANGUAGE_TYPE_ENGLISH));
        body.shape = static_cast<int>(nanoemModelSoftBodyGetShapeType(source));
        body.material = material_index(nanoemModelSoftBodyGetMaterialObject(source));
        body.collision_group = nanoemModelSoftBodyGetCollisionGroupId(source);
        body.collision_mask = static_cast<std::uint16_t>(nanoemModelSoftBodyGetCollisionMask(source) & 0xFFFF);
        body.aero_model = static_cast<int>(nanoemModelSoftBodyGetAeroModel(source));
        body.cluster_count = nanoemModelSoftBodyGetClusterCount(source);
        body.total_mass = nanoemModelSoftBodyGetTotalMass(source);
        body.collision_margin = nanoemModelSoftBodyGetCollisionMargin(source);
        body.bending_constraints_distance = nanoemModelSoftBodyGetBendingConstraintsDistance(source);
        body.velocity_solver_iterations = nanoemModelSoftBodyGetVelocitySolverIterations(source);
        body.positions_solver_iterations = nanoemModelSoftBodyGetPositionsSolverIterations(source);
        body.drift_solver_iterations = nanoemModelSoftBodyGetDriftSolverIterations(source);
        body.cluster_solver_iterations = nanoemModelSoftBodyGetClusterSolverIterations(source);
        body.bending_constraints_enabled = nanoemModelSoftBodyIsBendingConstraintsEnabled(source) != 0;
        body.clusters_enabled = nanoemModelSoftBodyIsClustersEnabled(source) != 0;
        body.randomize_constraints = nanoemModelSoftBodyIsRandomizeConstraintsNeeded(source) != 0;
        nanoem_rsize_t n = 0;
        if (const auto *anchors = nanoemModelSoftBodyGetAllAnchorObjects(source, &n)) {
            body.anchors.resize(static_cast<std::size_t>(n));
            for (nanoem_rsize_t k = 0; k < n; k++) {
                SoftBodyAnchor &anchor = body.anchors[static_cast<std::size_t>(k)];
                anchor.rigid_body = rigid_body_index(nanoemModelSoftBodyAnchorGetRigidBodyObject(anchors[k]));
                anchor.vertex =
                    static_cast<std::uint32_t>(vertex_index(nanoemModelSoftBodyAnchorGetVertexObject(anchors[k])));
                anchor.near_enabled = nanoemModelSoftBodyAnchorIsNearEnabled(anchors[k]) != 0;
            }
        }
        if (const nanoem_u32_t *pinned = nanoemModelSoftBodyGetAllPinnedVertexIndices(source, &n)) {
            body.pinned_vertices.assign(pinned, pinned + static_cast<std::size_t>(n));
        }
    }
}

bool check_reference(int value, std::size_t limit, const char *what, std::string &error) {
    if (value < -1 || (value >= 0 && static_cast<std::size_t>(value) >= limit)) {
        error = TextBuilder()
                    .literal(what)
                    .literal(" refers to index ")
                    .integer(static_cast<long long>(value))
                    .literal(", but that array has ")
                    .integer(static_cast<long long>(limit))
                    .literal(" entries")
                    .take();
        return false;
    }
    return true;
}

bool validate_model(const ModelAsset &model, std::string &error) {
    const std::size_t num_bones = model.skeleton.bones.size();
    const std::size_t num_vertices = model.vertices.size();
    const std::size_t num_morphs = model.morphs.size();
    const std::size_t num_rigid_bodies = model.rigid_bodies.size();
    const std::size_t num_materials = model.materials.size();

    if (num_vertices == 0) {
        error = "model has no vertices (a structurally valid model always has some)";
        return false;
    }
    if (num_bones == 0) {
        error = "model has no bones (a structurally valid model always has some)";
        return false;
    }
    if (model.indices.size() % 3 != 0) {
        error = TextBuilder()
                    .literal("vertex index count ")
                    .integer(static_cast<long long>(model.indices.size()))
                    .literal(" is not a multiple of 3")
                    .take();
        return false;
    }
    for (std::size_t i = 0; i < model.indices.size(); i++) {
        if (model.indices[i] >= num_vertices) {
            error = TextBuilder()
                        .literal("vertex index #")
                        .integer(static_cast<long long>(i))
                        .literal(" is ")
                        .integer(static_cast<long long>(model.indices[i]))
                        .literal(", but the model has only ")
                        .integer(static_cast<long long>(num_vertices))
                        .literal(" vertices")
                        .take();
            return false;
        }
    }
    for (std::size_t i = 0; i < num_bones; i++) {
        const Bone &bone = model.skeleton.bones[i];
        if (!check_reference(bone.parent, num_bones, "bone.parent", error))
            return false;
        if (!check_reference(bone.append.parent, num_bones, "bone.append.parent", error))
            return false;
        if (!check_reference(bone.connection_bone, num_bones, "bone.connection_bone", error))
            return false;
        if (!check_reference(bone.ik.target, num_bones, "bone.ik.target", error))
            return false;
        for (const auto &limit : bone.ik.joint_limits) {
            if (!check_reference(limit.bone, num_bones, "bone.ik.joint_limits[].bone", error))
                return false;
        }
        if (bone.name.empty()) {
            error =
                TextBuilder().literal("bone #").integer(static_cast<long long>(i)).literal(" has an empty name").take();
            return false;
        }
    }
    for (std::size_t i = 0; i < num_vertices; i++) {
        const Vertex &vertex = model.vertices[i];
        if (vertex.bone_type == VertexBoneType::Unknown) {
            error = TextBuilder()
                        .literal("vertex #")
                        .integer(static_cast<long long>(i))
                        .literal(" has an unknown skinning type")
                        .take();
            return false;
        }
        for (int k = 0; k < vertex.num_bone_weights; k++) {
            if (!check_reference(vertex.bone_weights[static_cast<std::size_t>(k)].bone, num_bones,
                                 "vertex.bone_weights[].bone", error)) {
                return false;
            }
        }
    }
    for (std::size_t i = 0; i < model.rigid_bodies.size(); i++) {
        const RigidBody &body = model.rigid_bodies[i];
        if (!check_reference(body.bone, num_bones, "rigid_body.bone", error))
            return false;
        if (body.shape == RigidBodyShape::Unknown) {
            error = TextBuilder()
                        .literal("rigid body #")
                        .integer(static_cast<long long>(i))
                        .literal(" has an unknown shape type")
                        .take();
            return false;
        }
        if (body.mode == RigidBodyMode::Unknown) {
            error = TextBuilder()
                        .literal("rigid body #")
                        .integer(static_cast<long long>(i))
                        .literal(" has an unknown transform type")
                        .take();
            return false;
        }
    }
    for (std::size_t i = 0; i < model.joints.size(); i++) {
        if (!check_reference(model.joints[i].rigid_body_a, num_rigid_bodies, "joint.rigid_body_a", error))
            return false;
        if (!check_reference(model.joints[i].rigid_body_b, num_rigid_bodies, "joint.rigid_body_b", error))
            return false;
    }
    for (std::size_t i = 0; i < num_morphs; i++) {
        const Morph &morph = model.morphs[i];
        if (morph.type == MorphType::Unknown) {
            error = TextBuilder()
                        .literal("morph #")
                        .integer(static_cast<long long>(i))
                        .literal(" has an unknown type")
                        .take();
            return false;
        }
        for (const auto &offset : morph.vertices) {
            if (offset.vertex >= num_vertices) {
                error = TextBuilder()
                            .literal("morph '")
                            .literal(morph.name)
                            .literal("' offsets vertex #")
                            .integer(static_cast<long long>(offset.vertex))
                            .literal(", but the model has only ")
                            .integer(static_cast<long long>(num_vertices))
                            .literal(" vertices")
                            .take();
                return false;
            }
        }
        for (const auto &offset : morph.uvs) {
            if (offset.vertex >= num_vertices) {
                error = TextBuilder()
                            .literal("morph '")
                            .literal(morph.name)
                            .literal("' offsets the UV of vertex #")
                            .integer(static_cast<long long>(offset.vertex))
                            .literal(", but the model has only ")
                            .integer(static_cast<long long>(num_vertices))
                            .literal(" vertices")
                            .take();
                return false;
            }
        }
        for (const auto &offset : morph.bones) {
            if (!check_reference(offset.bone, num_bones, "morph.bones[].bone", error))
                return false;
        }
        for (const auto &offset : morph.groups) {
            if (!check_reference(offset.morph, num_morphs, "morph.groups[].morph", error))
                return false;
        }
        for (const auto &offset : morph.flips) {
            if (!check_reference(offset.morph, num_morphs, "morph.flips[].morph", error))
                return false;
        }
        for (const auto &offset : morph.materials) {
            if (!check_reference(offset.material, num_materials, "morph.materials[].material", error))
                return false;
        }
        for (const auto &offset : morph.impulses) {
            if (!check_reference(offset.rigid_body, num_rigid_bodies, "morph.impulses[].rigid_body", error))
                return false;
        }
    }
    for (const auto &frame : model.display_frames) {
        for (const auto &item : frame.items) {
            if (item.type == DisplayFrameItemType::Bone &&
                !check_reference(item.bone, num_bones, "display_frame.bone", error)) {
                return false;
            }
            if (item.type == DisplayFrameItemType::Morph &&
                !check_reference(item.morph, num_morphs, "display_frame.morph", error)) {
                return false;
            }
        }
    }
    for (const auto &body : model.soft_bodies) {
        if (!check_reference(body.material, num_materials, "soft_body.material", error))
            return false;
        for (const auto &anchor : body.anchors) {
            if (!check_reference(anchor.rigid_body, num_rigid_bodies, "soft_body.anchors[].rigid_body", error))
                return false;
            if (anchor.vertex >= num_vertices) {
                error = TextBuilder()
                            .literal("soft body '")
                            .literal(body.name)
                            .literal("' anchors vertex #")
                            .integer(static_cast<long long>(anchor.vertex))
                            .literal(", but the model has only ")
                            .integer(static_cast<long long>(num_vertices))
                            .literal(" vertices")
                            .take();
                return false;
            }
        }
        for (std::uint32_t pinned : body.pinned_vertices) {
            if (pinned >= num_vertices) {
                error = TextBuilder()
                            .literal("soft body '")
                            .literal(body.name)
                            .literal("' pins vertex #")
                            .integer(static_cast<long long>(pinned))
                            .literal(", but the model has only ")
                            .integer(static_cast<long long>(num_vertices))
                            .literal(" vertices")
                            .take();
                return false;
            }
        }
    }
    return true;
}

void collect_warnings(ModelAsset &out) {
    constexpr std::size_t kMaxPerKind = 5;
    std::size_t shown = 0;
    for (const auto &body : out.soft_bodies) {
        if (++shown > kMaxPerKind)
            break;
        out.warn("pmx21.soft_body",
                 TextBuilder()
                     .literal("PMX 2.1 soft body '")
                     .literal(body.name)
                     .literal("' (")
                     .integer(static_cast<long long>(body.anchors.size()))
                     .literal(" anchors, ")
                     .integer(static_cast<long long>(body.pinned_vertices.size()))
                     .literal(" pinned vertices): this build does not simulate soft bodies, so it stays at the rest "
                              "pose; the anchors and pinned vertices are kept in the scene model for inspection only")
                     .take());
    }
    if (out.soft_bodies.size() > kMaxPerKind) {
        out.warn("pmx21.soft_body.truncated", TextBuilder()
                                                  .integer(static_cast<long long>(out.soft_bodies.size() - kMaxPerKind))
                                                  .literal(" more soft bodies are not listed")
                                                  .take());
    }
    shown = 0;
    for (const auto &morph : out.morphs) {
        if (morph.type != MorphType::Flip)
            continue;
        if (++shown > kMaxPerKind)
            break;
        out.warn("pmx21.flip_morph",
                 TextBuilder()
                     .literal("PMX 2.1 flip morph '")
                     .literal(morph.name)
                     .literal("': this build does not evaluate flip morphs, so a weight on it has no effect on the "
                              "deform skeleton (its sub-morphs are kept for inspection only)")
                     .take());
    }
    shown = 0;
    for (const auto &morph : out.morphs) {
        if (morph.type != MorphType::Impulse)
            continue;
        if (++shown > kMaxPerKind)
            break;
        out.warn("pmx21.impulse_morph",
                 TextBuilder()
                     .literal("PMX 2.1 impulse morph '")
                     .literal(morph.name)
                     .literal("': this build does not apply physics impulses from morphs, so the driven rigid bodies "
                              "are not pushed")
                     .take());
    }
    shown = 0;
    std::size_t joint_total = 0;
    for (std::size_t i = 0; i < out.joints.size(); i++) {
        const Joint &joint = out.joints[i];
        if (joint.type == JointType::Spring6Dof)
            continue;
        joint_total++;
        if (shown >= kMaxPerKind)
            continue;
        shown++;
        if (joint.type == JointType::Unknown) {
            out.warn("joint.type_unknown",
                     TextBuilder()
                         .literal("joint '")
                         .literal(joint.name)
                         .literal("' declares type byte ")
                         .integer(static_cast<long long>(joint.type_byte))
                         .literal(", which is outside the PMX range 0..5: the physics layer cannot tell what MMD "
                                  "meant by it and falls back to a 6DOF spring constraint (the same mapping as type "
                                  "0) -- the constraint is NOT dropped")
                         .take());
        } else {
            out.warn("joint.type_not_evaluated",
                     TextBuilder()
                         .literal("joint '")
                         .literal(joint.name)
                         .literal("' is a ")
                         .literal(joint_type_name(joint.type))
                         .literal(" (type byte ")
                         .integer(static_cast<long long>(joint.type_byte))
                         .literal("), not the usual 6DOF spring; the physics layer handles it as: ")
                         .literal(joint_type_consequence(joint.type))
                         .take());
        }
    }
    if (joint_total > kMaxPerKind) {
        out.warn("joint.type_not_evaluated.truncated",
                 TextBuilder()
                     .integer(static_cast<long long>(joint_total - kMaxPerKind))
                     .literal(" more joints are of a type other than 6DOF spring; the physics layer maps types 1..5 "
                              "to the corresponding Bullet constraints (approximate) and reports each one itself")
                     .take());
    }
    shown = 0;
    std::size_t external_total = 0;
    for (const auto &bone : out.skeleton.bones) {
        if (!bone.append.external)
            continue;
        external_total++;
        if (++shown > kMaxPerKind)
            continue;
        out.warn("pmx.external_parent",
                 TextBuilder()
                     .literal("bone '")
                     .literal(bone.name)
                     .literal("' has an external parent (the append parent bone lives in another model): this build "
                              "evaluates one model instance at a time, so that append is ignored")
                     .take());
    }
    if (external_total > kMaxPerKind) {
        out.warn("pmx.external_parent.truncated", TextBuilder()
                                                      .integer(static_cast<long long>(external_total - kMaxPerKind))
                                                      .literal(" more bones have an external parent")
                                                      .take());
    }
}

}

long long model_parses() { return model_parse_count.load(); }

bool load_model_asset(const AssetKey &key, ModelAsset &out, std::string &error, LoadStats *stats) {
    using clock = std::chrono::steady_clock;
    const auto t_start = clock::now();

    std::vector<std::uint8_t> bytes;
    if (!read_binary_file(key.path, bytes, error)) {
        return false;
    }
    const auto t_read = clock::now();

    PmxHeader header;
    if (!parse_header(bytes, header, error)) {
        return false;
    }

    Factory factory;
    if (!factory.ok()) {
        error = factory.error();
        return false;
    }

    Model model(factory.get());
    if (!model.ok()) {
        error = "cannot create a nanoem model object";
        return false;
    }

    nanoem_status_t status = NANOEM_STATUS_SUCCESS;
    {
        Buffer buffer(bytes.data(), bytes.size());
        if (!buffer.ok()) {
            error = buffer.error();
            return false;
        }
        const nanoem_bool_t loaded = nanoemModelLoadFromBuffer(model.get(), buffer.get(), &status);
        const std::size_t consumed = buffer.offset();
        const std::size_t total = buffer.length();
        if (!loaded || status != NANOEM_STATUS_SUCCESS) {
            error = TextBuilder().literal("nanoem rejected the file: ").literal(status_text(status)).take();
            return false;
        }
        if (header.is_pmx && consumed != total) {
            error = TextBuilder()
                        .literal("nanoem consumed only ")
                        .integer(static_cast<long long>(consumed))
                        .literal(" of ")
                        .integer(static_cast<long long>(total))
                        .literal(" bytes: the remaining data is something nanoem does not understand and would "
                                 "silently drop, so we refuse the file")
                        .take();
            return false;
        }
    }
    const auto t_parse = clock::now();

    if (nanoemModelGetFormatType(model.get()) == NANOEM_MODEL_FORMAT_TYPE_UNKNOWN) {
        error = "nanoem parsed the file but reports an unknown model format";
        return false;
    }

    out.key = key;
    out.format = header.format;
    out.text_encoding = header.text_encoding;
    out.name = to_utf8(factory.get(), nanoemModelGetName(model.get(), NANOEM_LANGUAGE_TYPE_JAPANESE));
    out.name_en = to_utf8(factory.get(), nanoemModelGetName(model.get(), NANOEM_LANGUAGE_TYPE_ENGLISH));
    out.comment = to_utf8(factory.get(), nanoemModelGetComment(model.get(), NANOEM_LANGUAGE_TYPE_JAPANESE));
    out.comment_en = to_utf8(factory.get(), nanoemModelGetComment(model.get(), NANOEM_LANGUAGE_TYPE_ENGLISH));

    convert_vertices(model.get(), out, error);
    if (!error.empty()) {
        return false;
    }
    convert_indices(model.get(), out);
    convert_bones(factory.get(), model.get(), out);
    convert_textures(factory.get(), model.get(), out);
    convert_materials(factory.get(), model.get(), out);
    convert_morphs(factory.get(), model.get(), out);
    convert_display_frames(factory.get(), model.get(), out);
    convert_rigid_bodies(factory.get(), model.get(), out);
    convert_joints(factory.get(), model.get(), out);
    convert_soft_bodies(factory.get(), model.get(), out);

    const auto t_convert = clock::now();

    if (!validate_model(out, error)) {
        return false;
    }
    collect_warnings(out);
    out.skeleton.names.build(out.skeleton.bones);
    out.skeleton.ik_links.build(out.skeleton.bones);

    out.source_bytes = std::move(bytes);

    if (stats != nullptr) {
        stats->read_ms = std::chrono::duration<double, std::milli>(t_read - t_start).count();
        stats->parse_ms = std::chrono::duration<double, std::milli>(t_parse - t_read).count();
        stats->convert_ms = std::chrono::duration<double, std::milli>(t_convert - t_parse).count();
    }
    model_parse_count++;
    return true;
}

bool asset_key_of(const std::string &path, AssetKey *key, std::string *error) {
    AssetKey wanted;
    //   One file named two ways is one file: the key carries the absolute, lexically normal path, and a model's record
    //   (which holds this very path, and is looked up by it) does not answer differently from another directory.
    std::error_code here_problem;
    const std::filesystem::path walked = from_utf8(path);
    const std::filesystem::path absolute = std::filesystem::absolute(walked, here_problem);
    if (here_problem) {
        if (error != nullptr)
            *error = TextBuilder()
                         .literal(" cannot resolve '")
                         .literal(path)
                         .literal("': ")
                         .literal(here_problem.message())
                         .take();
        return false;
    }
    wanted.path = to_utf8(absolute.lexically_normal().make_preferred());
    std::error_code status;
    const std::filesystem::path on_disk = from_utf8(wanted.path);
    const std::uintmax_t size = std::filesystem::file_size(on_disk, status);
    if (status) {
        if (error != nullptr)
            *error = TextBuilder()
                         .literal(" cannot measure '")
                         .literal(path)
                         .literal("': ")
                         .literal(status.message())
                         .take();
        return false;
    }
    const std::filesystem::file_time_type written = std::filesystem::last_write_time(on_disk, status);
    if (status) {
        if (error != nullptr)
            *error = TextBuilder()
                         .literal(" cannot read when '")
                         .literal(path)
                         .literal("' was written: ")
                         .literal(status.message())
                         .take();
        return false;
    }
    wanted.size = size;
    wanted.modified = written.time_since_epoch().count();
    if (key != nullptr)
        *key = std::move(wanted);
    return true;
}

bool load_model_file(const std::string &path, ModelAsset &out, std::string &error, LoadStats *stats) {
    AssetKey key;
    if (!asset_key_of(path, &key, &error)) {
        return false;
    }
    if (!load_model_asset(key, out, error, stats)) {
        return false;
    }
    return true;
}

}
