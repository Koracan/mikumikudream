import os

from pmx_vmd_reader import vmd
from pmx_vmd_reader.model_tree import Lazy, Node
from pmx_vmd_reader.words import (bool_text, curve_text, enum_name, field, hex_bytes, num, printable,
                                  told, vec)


_PROJECTIONS = {0: ('perspective', 'Perspective'), 1: ('orthographic', 'Orthographic')}
_SHADOW_MODES = {0: ('off', 'Off'), 1: ('mode1', 'Mode 1'), 2: ('mode2', 'Mode 2')}
_BONE_CHANNELS = (
    ('curve_x', 'X curve'),
    ('curve_y', 'Y curve'),
    ('curve_z', 'Z curve'),
    ('curve_rotation', 'Rotation curve'),
)
_CAMERA_CHANNELS = (
    ('curve_x', 'X curve'),
    ('curve_y', 'Y curve'),
    ('curve_z', 'Z curve'),
    ('curve_rotation', 'Rotation curve'),
    ('curve_distance', 'Distance curve'),
    ('curve_fov', 'Field of view curve'),
)


def _f(suffix, english, *values):
    return told('plugin.pmx_vmd_reader.field.' + suffix, english, *values)


def _w(suffix, english, *values):
    return told('plugin.pmx_vmd_reader.' + suffix, english, *values)


def _grouped(keys):
    order = []
    groups = {}
    for key in keys:
        if key.name not in groups:
            groups[key.name] = []
            order.append(key.name)
        groups[key.name].append(key)
    return tuple((name, tuple(groups[name])) for name in order)


def _named_title(key, english, index, name):
    base = _w(key, english, index)
    if not name:
        return base
    return '%s: %s' % (base, printable(name))


class _Builder:
    def __init__(self, motion):
        self.motion = motion
        self.bone_groups = _grouped(motion.bone_keys)
        self.morph_groups = _grouped(motion.morph_keys)

    def build(self, path, size):
        format_text = _w('format.vmd', 'VMD %d motion', self.motion.version)
        rows = [
            field(_f('file_path', 'File path'), 'string', printable(path)),
            field(_f('format', 'Format'), 'string', format_text),
            field(_f('file_size', 'File size'), 'bytes', str(size)),
        ]
        children = [
            self.header_node(),
            self.bone_section(),
            self.morph_section(),
            self.camera_section(),
            self.light_section(),
            self.shadow_section(),
            self.ik_section(),
        ]
        if self.motion.trailing[1] > 0:
            children.append(_trailing_node(self.motion.trailing))
            rows.append(field(_f('trailing_bytes', 'Trailing bytes'), 'bytes',
                              str(self.motion.trailing[1])))
        title = os.path.basename(path) or path
        return Node(printable(title), rows, children)

    def header_node(self):
        motion = self.motion

        def fields():
            return [
                field(_f('signature', 'Signature'), 'string', printable(motion.signature)),
                field(_f('version', 'Version'), 'integer', str(motion.version)),
                field(_f('model_name', 'Model name'), 'string', printable(motion.model_name)),
            ]

        return Node(_w('section.header', 'Header'), fields)

    def bone_section(self):
        keys = self.motion.bone_keys

        def fields():
            return [
                field(_f('keyframe_count', 'Keyframe count'), 'integer', str(len(keys))),
                field(_f('bone_count', 'Bone count'), 'integer', str(len(self.bone_groups))),
            ]

        return Node(
            _w('section.bone_keys', 'Bone Keyframes (%d)', len(keys)),
            fields,
            Lazy(len(self.bone_groups), lambda row: self.bone_group_node(row)),
        )

    def bone_group_node(self, index):
        name, keys = self.bone_groups[index]

        def fields():
            return [
                field(_f('bone_name', 'Bone name'), 'string', printable(name)),
                field(_f('keyframe_count', 'Keyframe count'), 'integer', str(len(keys))),
            ]

        title = printable(name) if name else _w('value.unnamed', '(unnamed)')
        return Node(
            title,
            fields,
            Lazy(len(keys), lambda row: self.bone_key_node(keys[row])),
        )

    def bone_key_node(self, key):
        def fields():
            rows = [
                field(_f('bone_name', 'Bone name'), 'string', printable(key.name)),
                field(_f('frame', 'Frame'), 'integer', str(key.frame)),
                field(_f('translation', 'Translation'), 'vector3', vec(key.translation)),
                field(_f('rotation', 'Rotation'), 'quaternion', vec(key.rotation)),
            ]
            curves = vmd.bone_curves(key.interpolation)
            for number, (label, fallback) in enumerate(_BONE_CHANNELS):
                rows.append(field(_f(label, fallback), 'curve', curve_text(curves[number])))
            rows.append(field(_f('raw_bytes', 'Raw bytes'), 'hex', hex_bytes(key.interpolation)))
            return rows

        return Node(_w('node.frame', 'Frame %d', key.frame), fields)

    def morph_section(self):
        keys = self.motion.morph_keys

        def fields():
            return [
                field(_f('keyframe_count', 'Keyframe count'), 'integer', str(len(keys))),
                field(_f('morph_count', 'Morph count'), 'integer', str(len(self.morph_groups))),
            ]

        return Node(
            _w('section.morph_keys', 'Morph Keyframes (%d)', len(keys)),
            fields,
            Lazy(len(self.morph_groups), lambda row: self.morph_group_node(row)),
        )

    def morph_group_node(self, index):
        name, keys = self.morph_groups[index]

        def fields():
            return [
                field(_f('morph_name', 'Morph name'), 'string', printable(name)),
                field(_f('keyframe_count', 'Keyframe count'), 'integer', str(len(keys))),
            ]

        title = printable(name) if name else _w('value.unnamed', '(unnamed)')
        return Node(
            title,
            fields,
            Lazy(len(keys), lambda row: self.morph_key_node(keys[row])),
        )

    def morph_key_node(self, key):
        def fields():
            return [
                field(_f('morph_name', 'Morph name'), 'string', printable(key.name)),
                field(_f('frame', 'Frame'), 'integer', str(key.frame)),
                field(_f('weight', 'Weight'), 'float', num(key.weight)),
            ]

        return Node(_w('node.frame', 'Frame %d', key.frame), fields)

    def camera_section(self):
        keys = self.motion.camera_keys
        return Node(
            _w('section.camera_keys', 'Camera Keyframes (%d)', len(keys)),
            lambda: [field(_f('keyframe_count', 'Keyframe count'), 'integer', str(len(keys)))],
            Lazy(len(keys), lambda row: self.camera_key_node(keys[row])),
        )

    def camera_key_node(self, key):
        def fields():
            rows = [
                field(_f('frame', 'Frame'), 'integer', str(key.frame)),
                field(_f('distance', 'Distance'), 'float', num(key.distance)),
                field(_f('look_at', 'Look-at'), 'vector3', vec(key.position)),
                field(_f('rotation', 'Rotation'), 'vector3', vec(key.rotation)),
                field(_f('fov', 'Field of view'), 'integer', str(key.fov)),
                field(_f('projection', 'Projection'), 'enum',
                      enum_name('projection', key.projection, _PROJECTIONS, 'Perspective')),
            ]
            curves = vmd.camera_curves(key.interpolation)
            for number, (label, fallback) in enumerate(_CAMERA_CHANNELS):
                rows.append(field(_f(label, fallback), 'curve', curve_text(curves[number])))
            rows.append(field(_f('raw_bytes', 'Raw bytes'), 'hex', hex_bytes(key.interpolation)))
            return rows

        return Node(_w('node.frame', 'Frame %d', key.frame), fields)

    def light_section(self):
        keys = self.motion.light_keys
        return Node(
            _w('section.light_keys', 'Light Keyframes (%d)', len(keys)),
            lambda: [field(_f('keyframe_count', 'Keyframe count'), 'integer', str(len(keys)))],
            Lazy(len(keys), lambda row: self.light_key_node(keys[row])),
        )

    def light_key_node(self, key):
        def fields():
            return [
                field(_f('frame', 'Frame'), 'integer', str(key.frame)),
                field(_f('color', 'Color'), 'vector3', vec(key.color)),
                field(_f('direction', 'Direction'), 'vector3', vec(key.direction)),
            ]

        return Node(_w('node.frame', 'Frame %d', key.frame), fields)

    def shadow_section(self):
        keys = self.motion.shadow_keys
        return Node(
            _w('section.shadow_keys', 'Self Shadow Keyframes (%d)', len(keys)),
            lambda: [field(_f('keyframe_count', 'Keyframe count'), 'integer', str(len(keys)))],
            Lazy(len(keys), lambda row: self.shadow_key_node(keys[row])),
        )

    def shadow_key_node(self, key):
        def fields():
            return [
                field(_f('frame', 'Frame'), 'integer', str(key.frame)),
                field(_f('mode', 'Mode'), 'enum',
                      enum_name('shadow_mode', key.mode, _SHADOW_MODES, 'Off')),
                field(_f('distance', 'Distance'), 'float', num(key.distance)),
            ]

        return Node(_w('node.frame', 'Frame %d', key.frame), fields)

    def ik_section(self):
        keys = self.motion.ik_keys
        return Node(
            _w('section.ik_keys', 'IK Keyframes (%d)', len(keys)),
            lambda: [field(_f('keyframe_count', 'Keyframe count'), 'integer', str(len(keys)))],
            Lazy(len(keys), lambda row: self.ik_key_node(keys[row])),
        )

    def ik_key_node(self, key):
        def fields():
            return [
                field(_f('frame', 'Frame'), 'integer', str(key.frame)),
                field(_f('visible', 'Visible'), 'boolean', bool_text(key.visible)),
                field(_f('entry_count', 'Entry count'), 'integer', str(len(key.entries))),
            ]

        return Node(
            _w('node.frame', 'Frame %d', key.frame),
            fields,
            Lazy(len(key.entries), lambda row: self.ik_entry_node(key.entries[row], row)),
        )

    def ik_entry_node(self, entry, index):
        name, enabled = entry

        def fields():
            return [
                field(_f('name', 'Name'), 'string', printable(name)),
                field(_f('enabled', 'Enabled'), 'boolean', bool_text(enabled)),
            ]

        return Node(_named_title('node.entry', 'Entry %d', index, name), fields)


def _trailing_node(trailing):
    offset, size, preview = trailing

    def fields():
        return [
            field(_f('offset', 'Offset'), 'integer', str(offset)),
            field(_f('size', 'Size'), 'bytes', str(size)),
            field(_f('raw_bytes', 'Raw bytes'), 'hex', hex_bytes(preview, 128)),
        ]

    return Node(_w('section.trailing_bytes', 'Trailing Bytes'), fields)


def build(motion, path, size):
    return _Builder(motion).build(path, size)
