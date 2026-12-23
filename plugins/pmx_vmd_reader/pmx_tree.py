import os

from pmx_vmd_reader.model_tree import Lazy, Node
from pmx_vmd_reader.words import (bool_text, enum_name, field, flagged, hex_bytes, index_name, num,
                                  printable, told, vec)


_SKIN_NAMES = {0: 'BDEF1', 1: 'BDEF2', 2: 'BDEF4', 3: 'SDEF', 4: 'QDEF'}
_MORPH_CATEGORIES = {
    0: ('system', 'System'),
    1: ('eyebrow', 'Eyebrow'),
    2: ('eye', 'Eye'),
    3: ('mouth', 'Mouth'),
    4: ('other', 'Other'),
}
_MORPH_TYPES = {
    0: ('group', 'Group'),
    1: ('vertex', 'Vertex'),
    2: ('bone', 'Bone'),
    3: ('uv', 'UV'),
    4: ('additional_uv1', 'Additional UV 1'),
    5: ('additional_uv2', 'Additional UV 2'),
    6: ('additional_uv3', 'Additional UV 3'),
    7: ('additional_uv4', 'Additional UV 4'),
    8: ('material', 'Material'),
    9: ('flip', 'Flip'),
    10: ('impulse', 'Impulse'),
}
_MORPH_OPERATIONS = {0: ('multiply', 'Multiply'), 1: ('add', 'Add')}
_FRAME_TARGETS = {0: ('bone', 'Bone'), 1: ('morph', 'Morph')}
_SPHERE_MODES = {
    0: ('none', 'None'),
    1: ('multiply', 'Multiply'),
    2: ('add', 'Add'),
    3: ('subtexture', 'Sub-texture'),
}
_SHAPES = {0: ('sphere', 'Sphere'), 1: ('box', 'Box'), 2: ('capsule', 'Capsule')}
_PHYSICS_MODES = {
    0: ('static', 'Follow bone'),
    1: ('dynamic', 'Dynamic'),
    2: ('dynamic_bone', 'Dynamic with bone position'),
}
_JOINT_TYPES = {
    0: ('spring6dof', '6DOF spring'),
    1: ('dof6', '6DOF'),
    2: ('point', 'Point to point'),
    3: ('cone_twist', 'Cone twist'),
    4: ('slider', 'Slider'),
    5: ('hinge', 'Hinge'),
}
_SOFT_SHAPES = {0: ('tri_mesh', 'TriMesh'), 1: ('rope', 'Rope')}
_BONE_FLAGS = (
    (0x0001, 'tail_is_bone', 'Tail is a bone index'),
    (0x0002, 'rotatable', 'Rotatable'),
    (0x0004, 'movable', 'Movable'),
    (0x0008, 'visible', 'Visible'),
    (0x0010, 'controllable', 'Controllable'),
    (0x0020, 'ik', 'IK'),
    (0x0100, 'append_rotate', 'Inherit rotation'),
    (0x0200, 'append_move', 'Inherit translation'),
    (0x0400, 'fixed_axis', 'Fixed axis'),
    (0x0800, 'local_axis', 'Local axis'),
    (0x1000, 'deform_after_physics', 'Deform after physics'),
    (0x2000, 'external_parent', 'External parent'),
)
_MATERIAL_FLAGS = (
    (0x01, 'double_sided', 'Double sided'),
    (0x02, 'ground_shadow', 'Ground shadow'),
    (0x04, 'self_shadow_map', 'Self shadow map'),
    (0x08, 'self_shadow', 'Self shadow'),
    (0x10, 'edge', 'Edge'),
)
_SOFT_FLAGS = (
    (0x01, 'b_lnk', 'B-Lnk'),
    (0x02, 'cluster', 'Cluster'),
    (0x04, 'link', 'Link'),
)


def _f(suffix, english, *values):
    return told('plugin.pmx_vmd_reader.field.' + suffix, english, *values)


def _w(suffix, english, *values):
    return told('plugin.pmx_vmd_reader.' + suffix, english, *values)


def _named_title(key, english, index, name):
    base = _w(key, english, index)
    if not name:
        return base
    return '%s: %s' % (base, printable(name))


class _Builder:
    def __init__(self, model):
        self.model = model
        self.bone_names = tuple(bone.name for bone in model.bones)
        self.morph_names = tuple(morph.name for morph in model.morphs)
        self.material_names = tuple(material.name for material in model.materials)
        self.rigid_names = tuple(body.name for body in model.rigid_bodies)
        self.texture_names = model.textures

    def build(self, path, size):
        version_text = '2.1' if self.model.version_code == 21 else '2.0'
        format_text = _w('format.pmx', 'PMX %s model', version_text)
        children = [
            self.header_node(),
            self.model_info_node(),
            self.vertices_section(),
            self.faces_section(),
            self.textures_section(),
            self.materials_section(),
            self.bones_section(),
            self.morphs_section(),
            self.frames_section(),
            self.rigid_bodies_section(),
            self.joints_section(),
        ]
        if self.model.version_code == 21:
            children.append(self.soft_bodies_section())
        if self.model.trailing[1] > 0:
            children.append(_trailing_node(self.model.trailing))
        rows = [
            field(_f('file_path', 'File path'), 'string', printable(path)),
            field(_f('format', 'Format'), 'string', format_text),
            field(_f('file_size', 'File size'), 'bytes', str(size)),
        ]
        if self.model.trailing[1] > 0:
            rows.append(field(_f('trailing_bytes', 'Trailing bytes'), 'bytes', str(self.model.trailing[1])))
        title = os.path.basename(path) or path
        return Node(printable(title), rows, children)

    def header_node(self):
        model = self.model

        def fields():
            encoding = 'UTF-16LE' if model.encoding_id == 0 else 'UTF-8'
            sizes = model.index_sizes
            return [
                field(_f('magic', 'Magic'), 'string', printable(model_magic())),
                field(_f('version', 'Version'), 'string', '2.1' if model.version_code == 21 else '2.0'),
                field(_f('encoding', 'Encoding'), 'enum', encoding),
                field(_f('settings_count', 'Settings count'), 'integer', str(model.settings_count)),
                field(_f('additional_uv_count', 'Additional UV count'), 'integer', str(model.additional_uvs)),
                field(_f('vertex_index_size', 'Vertex index size'), 'integer', str(sizes[0])),
                field(_f('texture_index_size', 'Texture index size'), 'integer', str(sizes[1])),
                field(_f('material_index_size', 'Material index size'), 'integer', str(sizes[2])),
                field(_f('bone_index_size', 'Bone index size'), 'integer', str(sizes[3])),
                field(_f('morph_index_size', 'Morph index size'), 'integer', str(sizes[4])),
                field(_f('rigid_index_size', 'Rigid body index size'), 'integer', str(sizes[5])),
            ]

        return Node(_w('section.header', 'Header'), fields)

    def model_info_node(self):
        model = self.model

        def fields():
            return [
                field(_f('name', 'Name'), 'string', printable(model.model_name)),
                field(_f('name_en', 'Name (English)'), 'string', printable(model.model_name_en)),
                field(_f('comment', 'Comment'), 'string', printable(model.comment)),
                field(_f('comment_en', 'Comment (English)'), 'string', printable(model.comment_en)),
            ]

        return Node(_w('section.model_info', 'Model Info'), fields)

    def vertices_section(self):
        items = self.model.vertices
        return Node(
            _w('section.vertices', 'Vertices (%d)', len(items)),
            lambda: [field(_f('count', 'Count'), 'integer', str(len(items)))],
            Lazy(len(items), lambda row: self.vertex_node(row)),
        )

    def vertex_node(self, index):
        vertex = self.model.vertices[index]

        def fields():
            rows = [
                field(_f('position', 'Position'), 'vector3', vec(vertex.position)),
                field(_f('normal', 'Normal'), 'vector3', vec(vertex.normal)),
                field(_f('uv', 'UV'), 'vector2', vec(vertex.uv)),
            ]
            for number, uv in enumerate(vertex.additional_uvs, start=1):
                rows.append(field(_f('additional_uv', 'Additional UV %d', number), 'vector4', vec(uv)))
            rows.append(field(_f('skinning', 'Skinning'), 'enum', _SKIN_NAMES.get(vertex.skinning,
                                                                                 str(vertex.skinning))))
            for number, bone in enumerate(vertex.bones, start=1):
                rows.append(field(_f('bone_number', 'Bone %d', number), 'index',
                                  index_name(bone, self.bone_names)))
                if number <= len(vertex.weights):
                    rows.append(field(_f('weight_number', 'Weight %d', number), 'float',
                                      num(vertex.weights[number - 1])))
            if vertex.skinning == 3:
                rows.append(field(_f('sdef_c', 'SDEF C'), 'vector3', vec(vertex.sdef_c)))
                rows.append(field(_f('sdef_r0', 'SDEF R0'), 'vector3', vec(vertex.sdef_r0)))
                rows.append(field(_f('sdef_r1', 'SDEF R1'), 'vector3', vec(vertex.sdef_r1)))
            rows.append(field(_f('edge_scale', 'Edge scale'), 'float', num(vertex.edge)))
            return rows

        return Node(_w('node.vertex', 'Vertex %d', index), fields)

    def faces_section(self):
        faces = self.model.faces
        triangles = len(faces) // 3
        remainder = len(faces) % 3

        def fields():
            rows = [
                field(_f('index_count', 'Index count'), 'integer', str(len(faces))),
                field(_f('triangle_count', 'Triangle count'), 'integer', str(triangles)),
            ]
            if remainder:
                rows.append(field(_f('remaining_indices', 'Remaining indices'), 'integer', str(remainder)))
            return rows

        return Node(
            _w('section.faces', 'Faces (%d)', triangles + (1 if remainder else 0)),
            fields,
            Lazy(triangles + (1 if remainder else 0), lambda row: self.face_node(row)),
        )

    def face_node(self, index):
        faces = self.model.faces
        start = index * 3
        values = faces[start:start + 3]
        complete = len(values) == 3

        def fields():
            return [field(_f('vertex_number', 'Vertex %d', number), 'index', str(value))
                    for number, value in enumerate(values, start=1)]

        title = _w('node.face', 'Face %d', index) if complete else _w('node.incomplete_face', 'Incomplete face')
        return Node(title, fields)

    def textures_section(self):
        textures = self.model.textures
        return Node(
            _w('section.textures', 'Textures (%d)', len(textures)),
            lambda: [field(_f('count', 'Count'), 'integer', str(len(textures)))],
            Lazy(len(textures), lambda row: Node(
                _named_title('node.texture', 'Texture %d', row, textures[row]),
                lambda: [
                    field(_f('index', 'Index'), 'integer', str(row)),
                    field(_f('path', 'Path'), 'string', printable(textures[row])),
                ],
            )),
        )

    def materials_section(self):
        items = self.model.materials
        return Node(
            _w('section.materials', 'Materials (%d)', len(items)),
            lambda: [field(_f('count', 'Count'), 'integer', str(len(items)))],
            Lazy(len(items), lambda row: self.material_node(row)),
        )

    def material_node(self, index):
        material = self.model.materials[index]

        def fields():
            rows = [
                field(_f('name', 'Name'), 'string', printable(material.name)),
                field(_f('name_en', 'Name (English)'), 'string', printable(material.name_en)),
                field(_f('diffuse', 'Diffuse'), 'vector4', vec(material.diffuse)),
                field(_f('specular', 'Specular'), 'vector3', vec(material.specular)),
                field(_f('specularity', 'Specular strength'), 'float', num(material.specularity)),
                field(_f('ambient', 'Ambient'), 'vector3', vec(material.ambient)),
                field(_f('draw_flags', 'Drawing flags'), 'flags',
                      flagged(material.draw_flags, _MATERIAL_FLAGS, 'material', 2)),
                field(_f('edge_color', 'Edge color'), 'vector4', vec(material.edge_color)),
                field(_f('edge_size', 'Edge size'), 'float', num(material.edge_size)),
                field(_f('diffuse_texture', 'Diffuse texture'), 'index',
                      index_name(material.diffuse_texture, self.texture_names)),
                field(_f('sphere_texture', 'Sphere texture'), 'index',
                      index_name(material.sphere_texture, self.texture_names)),
                field(_f('sphere_mode', 'Sphere mode'), 'enum',
                      enum_name('sphere_mode', material.sphere_mode, _SPHERE_MODES, 'None')),
                field(_f('toon_shared', 'Shared toon'), 'boolean', bool_text(material.toon_shared)),
            ]
            if material.toon_shared:
                rows.append(field(_f('toon_index', 'Toon index'), 'integer', str(material.toon_index)))
            else:
                rows.append(field(_f('toon_index', 'Toon index'), 'index',
                                  index_name(material.toon_index, self.texture_names)))
            rows.append(field(_f('memo', 'Memo'), 'string', printable(material.memo)))
            rows.append(field(_f('index_count', 'Index count'), 'integer', str(material.index_count)))
            return rows

        return Node(_named_title('node.material', 'Material %d', index, material.name), fields)

    def bones_section(self):
        items = self.model.bones
        return Node(
            _w('section.bones', 'Bones (%d)', len(items)),
            lambda: [field(_f('count', 'Count'), 'integer', str(len(items)))],
            Lazy(len(items), lambda row: self.bone_node(row)),
        )

    def bone_node(self, index):
        bone = self.model.bones[index]

        def fields():
            rows = [
                field(_f('name', 'Name'), 'string', printable(bone.name)),
                field(_f('name_en', 'Name (English)'), 'string', printable(bone.name_en)),
                field(_f('position', 'Position'), 'vector3', vec(bone.position)),
                field(_f('parent', 'Parent'), 'index', index_name(bone.parent, self.bone_names)),
                field(_f('layer', 'Layer'), 'integer', str(bone.layer)),
                field(_f('bone_flags', 'Flags'), 'flags', flagged(bone.flags, _BONE_FLAGS, 'bone', 4)),
            ]
            if bone.flags & 0x0001:
                rows.append(field(_f('tail', 'Tail'), 'index', index_name(bone.tail_bone, self.bone_names)))
            else:
                rows.append(field(_f('tail_offset', 'Tail offset'), 'vector3', vec(bone.tail_offset)))
            if bone.flags & 0x0300:
                rows.append(field(_f('append_parent', 'Append parent'), 'index',
                                  index_name(bone.append_parent, self.bone_names)))
                rows.append(field(_f('append_weight', 'Append weight'), 'float', num(bone.append_weight)))
            if bone.flags & 0x0400:
                rows.append(field(_f('fixed_axis', 'Fixed axis'), 'vector3', vec(bone.fixed_axis)))
            if bone.flags & 0x0800:
                rows.append(field(_f('local_axis_x', 'Local axis X'), 'vector3', vec(bone.local_axis_x)))
                rows.append(field(_f('local_axis_z', 'Local axis Z'), 'vector3', vec(bone.local_axis_z)))
            if bone.external_key is not None:
                rows.append(field(_f('external_key', 'External parent key'), 'integer', str(bone.external_key)))
            if bone.flags & 0x0020:
                rows.append(field(_f('ik_target', 'IK target'), 'index',
                                  index_name(bone.ik_target, self.bone_names)))
                rows.append(field(_f('ik_loop', 'IK loop count'), 'integer', str(bone.ik_loop)))
                rows.append(field(_f('ik_angle_limit', 'IK angle limit'), 'float', num(bone.ik_angle_limit)))
                for number, link in enumerate(bone.ik_links, start=1):
                    rows.append(field(_f('ik_link', 'IK link %d bone', number), 'index',
                                      index_name(link.bone, self.bone_names)))
                    if link.angle_limit:
                        rows.append(field(_f('ik_link_limit', 'IK link %d angle limit', number), 'string',
                                          '%s .. %s' % (vec(link.limit_min), vec(link.limit_max))))
            return rows

        return Node(_named_title('node.bone', 'Bone %d', index, bone.name), fields)

    def morphs_section(self):
        items = self.model.morphs
        return Node(
            _w('section.morphs', 'Morphs (%d)', len(items)),
            lambda: [field(_f('count', 'Count'), 'integer', str(len(items)))],
            Lazy(len(items), lambda row: self.morph_node(row)),
        )

    def morph_node(self, index):
        morph = self.model.morphs[index]

        def fields():
            return [
                field(_f('name', 'Name'), 'string', printable(morph.name)),
                field(_f('name_en', 'Name (English)'), 'string', printable(morph.name_en)),
                field(_f('category', 'Category'), 'enum',
                      enum_name('morph_category', morph.category, _MORPH_CATEGORIES, 'Other')),
                field(_f('morph_type', 'Type'), 'enum',
                      enum_name('morph_type', morph.kind, _MORPH_TYPES, 'Unknown')),
                field(_f('offset_count', 'Offset count'), 'integer', str(len(morph.offsets))),
            ]

        return Node(
            _named_title('node.morph', 'Morph %d', index, morph.name),
            fields,
            Lazy(len(morph.offsets), lambda row: self.offset_node(morph, row)),
        )

    def offset_node(self, morph, index):
        offset = morph.offsets[index]
        kind = morph.kind

        def fields():
            if kind == 0:
                return [
                    field(_f('morph_index', 'Morph index'), 'index',
                          index_name(offset[0], self.morph_names)),
                    field(_f('weight', 'Weight'), 'float', num(offset[1])),
                ]
            if kind == 1:
                return [
                    field(_f('vertex_index', 'Vertex index'), 'index', str(offset[0])),
                    field(_f('offset', 'Offset'), 'vector3', vec(offset[1])),
                ]
            if kind == 2:
                return [
                    field(_f('bone_index', 'Bone index'), 'index',
                          index_name(offset[0], self.bone_names)),
                    field(_f('translation', 'Translation'), 'vector3', vec(offset[1])),
                    field(_f('rotation', 'Rotation'), 'quaternion', vec(offset[2])),
                ]
            if 3 <= kind <= 7:
                return [
                    field(_f('vertex_index', 'Vertex index'), 'index', str(offset[0])),
                    field(_f('offset', 'Offset'), 'vector4', vec(offset[1])),
                ]
            if kind == 8:
                return [
                    field(_f('material_index', 'Material index'), 'index',
                          index_name(offset[0], self.material_names)),
                    field(_f('operation', 'Operation'), 'enum',
                          enum_name('morph_operation', offset[1], _MORPH_OPERATIONS, 'Multiply')),
                    field(_f('diffuse', 'Diffuse'), 'vector4', vec(offset[2])),
                    field(_f('specular', 'Specular'), 'vector3', vec(offset[3])),
                    field(_f('specularity', 'Specular strength'), 'float', num(offset[4])),
                    field(_f('ambient', 'Ambient'), 'vector3', vec(offset[5])),
                    field(_f('edge_color', 'Edge color'), 'vector4', vec(offset[6])),
                    field(_f('edge_size', 'Edge size'), 'float', num(offset[7])),
                    field(_f('texture_blend', 'Texture blend'), 'vector4', vec(offset[8])),
                    field(_f('sphere_blend', 'Sphere blend'), 'vector4', vec(offset[9])),
                    field(_f('toon_blend', 'Toon blend'), 'vector4', vec(offset[10])),
                ]
            if kind == 9:
                return [
                    field(_f('morph_index', 'Morph index'), 'index',
                          index_name(offset[0], self.morph_names)),
                    field(_f('weight', 'Weight'), 'float', num(offset[1])),
                ]
            return [
                field(_f('rigid_body_index', 'Rigid body index'), 'index',
                      index_name(offset[0], self.rigid_names)),
                field(_f('local', 'Local'), 'boolean', bool_text(offset[1])),
                field(_f('velocity', 'Velocity'), 'vector3', vec(offset[2])),
                field(_f('torque', 'Torque'), 'vector3', vec(offset[3])),
            ]

        return Node(_w('node.offset', 'Offset %d', index), fields)

    def frames_section(self):
        items = self.model.display_frames
        return Node(
            _w('section.frames', 'Display Frames (%d)', len(items)),
            lambda: [field(_f('count', 'Count'), 'integer', str(len(items)))],
            Lazy(len(items), lambda row: self.frame_node(row)),
        )

    def frame_node(self, index):
        frame = self.model.display_frames[index]

        def fields():
            return [
                field(_f('name', 'Name'), 'string', printable(frame.name)),
                field(_f('name_en', 'Name (English)'), 'string', printable(frame.name_en)),
                field(_f('special_flag', 'Special flag'), 'boolean', bool_text(bool(frame.special_flag))),
                field(_f('entry_count', 'Entry count'), 'integer', str(len(frame.elements))),
            ]

        return Node(
            _named_title('node.display_frame', 'Display Frame %d', index, frame.name),
            fields,
            Lazy(len(frame.elements), lambda row: self.frame_element_node(frame, row)),
        )

    def frame_element_node(self, frame, index):
        target, element_index = frame.elements[index]

        def fields():
            names = self.bone_names if target == 0 else self.morph_names
            return [
                field(_f('target', 'Target'), 'enum',
                      enum_name('frame_target', target, _FRAME_TARGETS, 'Bone')),
                field(_f('index', 'Index'), 'index', index_name(element_index, names)),
            ]

        return Node(_w('node.entry', 'Entry %d', index), fields)

    def rigid_bodies_section(self):
        items = self.model.rigid_bodies
        return Node(
            _w('section.rigid_bodies', 'Rigid Bodies (%d)', len(items)),
            lambda: [field(_f('count', 'Count'), 'integer', str(len(items)))],
            Lazy(len(items), lambda row: self.rigid_node(row)),
        )

    def rigid_node(self, index):
        body = self.model.rigid_bodies[index]

        def fields():
            return [
                field(_f('name', 'Name'), 'string', printable(body.name)),
                field(_f('name_en', 'Name (English)'), 'string', printable(body.name_en)),
                field(_f('bone_index', 'Bone index'), 'index', index_name(body.bone, self.bone_names)),
                field(_f('group', 'Group'), 'integer', str(body.group)),
                field(_f('collision_mask', 'Collision mask'), 'hex', '0x%04x' % body.mask),
                field(_f('shape', 'Shape'), 'enum', enum_name('shape', body.shape, _SHAPES, 'Sphere')),
                field(_f('size', 'Size'), 'vector3', vec(body.size)),
                field(_f('position', 'Position'), 'vector3', vec(body.position)),
                field(_f('rotation', 'Rotation'), 'vector3', vec(body.rotation)),
                field(_f('mass', 'Mass'), 'float', num(body.mass)),
                field(_f('linear_damping', 'Linear damping'), 'float', num(body.linear_damping)),
                field(_f('angular_damping', 'Angular damping'), 'float', num(body.angular_damping)),
                field(_f('restitution', 'Restitution'), 'float', num(body.restitution)),
                field(_f('friction', 'Friction'), 'float', num(body.friction)),
                field(_f('physics_mode', 'Physics mode'), 'enum',
                      enum_name('physics_mode', body.mode, _PHYSICS_MODES, 'Dynamic')),
            ]

        return Node(_named_title('node.rigid_body', 'Rigid Body %d', index, body.name), fields)

    def joints_section(self):
        items = self.model.joints
        return Node(
            _w('section.joints', 'Joints (%d)', len(items)),
            lambda: [field(_f('count', 'Count'), 'integer', str(len(items)))],
            Lazy(len(items), lambda row: self.joint_node(row)),
        )

    def joint_node(self, index):
        joint = self.model.joints[index]

        def fields():
            return [
                field(_f('name', 'Name'), 'string', printable(joint.name)),
                field(_f('name_en', 'Name (English)'), 'string', printable(joint.name_en)),
                field(_f('joint_type', 'Joint type'), 'enum',
                      enum_name('joint_type', joint.kind, _JOINT_TYPES, '6DOF spring')),
                field(_f('rigid_body_a', 'Rigid body A'), 'index',
                      index_name(joint.rigid_a, self.rigid_names)),
                field(_f('rigid_body_b', 'Rigid body B'), 'index',
                      index_name(joint.rigid_b, self.rigid_names)),
                field(_f('position', 'Position'), 'vector3', vec(joint.position)),
                field(_f('rotation', 'Rotation'), 'vector3', vec(joint.rotation)),
                field(_f('translation_limit_min', 'Translation limit min'), 'vector3',
                      vec(joint.translation_min)),
                field(_f('translation_limit_max', 'Translation limit max'), 'vector3',
                      vec(joint.translation_max)),
                field(_f('rotation_limit_min', 'Rotation limit min'), 'vector3', vec(joint.rotation_min)),
                field(_f('rotation_limit_max', 'Rotation limit max'), 'vector3', vec(joint.rotation_max)),
                field(_f('spring_translation', 'Spring translation'), 'vector3',
                      vec(joint.spring_translation)),
                field(_f('spring_rotation', 'Spring rotation'), 'vector3', vec(joint.spring_rotation)),
            ]

        return Node(_named_title('node.joint', 'Joint %d', index, joint.name), fields)

    def soft_bodies_section(self):
        items = self.model.soft_bodies
        return Node(
            _w('section.soft_bodies', 'Soft Bodies (%d)', len(items)),
            lambda: [field(_f('count', 'Count'), 'integer', str(len(items)))],
            Lazy(len(items), lambda row: self.soft_body_node(row)),
        )

    def soft_body_node(self, index):
        body = self.model.soft_bodies[index]

        def fields():
            return [
                field(_f('name', 'Name'), 'string', printable(body.name)),
                field(_f('name_en', 'Name (English)'), 'string', printable(body.name_en)),
                field(_f('shape', 'Shape'), 'enum',
                      enum_name('soft_shape', body.shape, _SOFT_SHAPES, 'TriMesh')),
                field(_f('material_index', 'Material index'), 'index',
                      index_name(body.material, self.material_names)),
                field(_f('group', 'Group'), 'integer', str(body.group)),
                field(_f('collision_mask', 'Collision mask'), 'hex', '0x%04x' % body.mask),
                field(_f('flags', 'Flags'), 'flags', flagged(body.flags, _SOFT_FLAGS, 'soft_body', 2)),
                field(_f('blink_distance', 'Blink distance'), 'integer', str(body.blink_distance)),
                field(_f('cluster_count', 'Cluster count'), 'integer', str(body.cluster_count)),
                field(_f('total_mass', 'Total mass'), 'float', num(body.total_mass)),
                field(_f('collision_margin', 'Collision margin'), 'float', num(body.collision_margin)),
                field(_f('aero_model', 'Aero model'), 'integer', str(body.aero_model)),
                field(_f('vcf', 'VCF'), 'float', num(body.vcf)),
                field(_f('dp', 'DP'), 'float', num(body.dp)),
                field(_f('dg', 'DG'), 'float', num(body.dg)),
                field(_f('lf', 'LF'), 'float', num(body.lf)),
                field(_f('pr', 'PR'), 'float', num(body.pr)),
                field(_f('vc', 'VC'), 'float', num(body.vc)),
                field(_f('df', 'DF'), 'float', num(body.df)),
                field(_f('mt', 'MT'), 'float', num(body.mt)),
                field(_f('chr', 'CHR'), 'float', num(body.chr)),
                field(_f('khr', 'KHR'), 'float', num(body.khr)),
                field(_f('shr', 'SHR'), 'float', num(body.shr)),
                field(_f('ahr', 'AHR'), 'float', num(body.ahr)),
                field(_f('srhr_cl', 'SRHR_CL'), 'float', num(body.srhr_cl)),
                field(_f('skhr_cl', 'SKHR_CL'), 'float', num(body.skhr_cl)),
                field(_f('sshr_cl', 'SSHR_CL'), 'float', num(body.sshr_cl)),
                field(_f('sr_splt_cl', 'SR_SPLT_CL'), 'float', num(body.sr_splt_cl)),
                field(_f('sk_splt_cl', 'SK_SPLT_CL'), 'float', num(body.sk_splt_cl)),
                field(_f('ss_splt_cl', 'SS_SPLT_CL'), 'float', num(body.ss_splt_cl)),
                field(_f('v_it', 'V_IT'), 'integer', str(body.v_it)),
                field(_f('p_it', 'P_IT'), 'integer', str(body.p_it)),
                field(_f('d_it', 'D_IT'), 'integer', str(body.d_it)),
                field(_f('c_it', 'C_IT'), 'integer', str(body.c_it)),
                field(_f('lst', 'LST'), 'float', num(body.lst)),
                field(_f('ast', 'AST'), 'float', num(body.ast)),
                field(_f('vst', 'VST'), 'float', num(body.vst)),
                field(_f('anchor_count', 'Anchor count'), 'integer', str(len(body.anchors))),
                field(_f('pinned_count', 'Pinned vertex count'), 'integer', str(len(body.pinned))),
            ]

        total = len(body.anchors) + len(body.pinned)
        return Node(
            _named_title('node.soft_body', 'Soft Body %d', index, body.name),
            fields,
            Lazy(total, lambda row: self.soft_body_child(body, row)),
        )

    def soft_body_child(self, body, row):
        if row < len(body.anchors):
            rigid, vertex, near = body.anchors[row]
            return Node(
                _w('node.anchor', 'Anchor %d', row),
                lambda: [
                    field(_f('rigid_body_index', 'Rigid body index'), 'index',
                          index_name(rigid, self.rigid_names)),
                    field(_f('vertex_index', 'Vertex index'), 'index', str(vertex)),
                    field(_f('near_mode', 'Near mode'), 'boolean', bool_text(near)),
                ],
            )
        pin_index = row - len(body.anchors)
        return Node(
            _w('node.pinned_vertex', 'Pinned Vertex %d', pin_index),
            lambda: [field(_f('vertex_index', 'Vertex index'), 'index', str(body.pinned[pin_index]))],
        )


def model_magic():
    return 'PMX '


def _trailing_node(trailing):
    offset, size, preview = trailing

    def fields():
        return [
            field(_f('offset', 'Offset'), 'integer', str(offset)),
            field(_f('size', 'Size'), 'bytes', str(size)),
            field(_f('raw_bytes', 'Raw bytes'), 'hex', hex_bytes(preview, 128)),
        ]

    return Node(_w('section.trailing_bytes', 'Trailing Bytes'), fields)


def build(model, path, size):
    return _Builder(model).build(path, size)
