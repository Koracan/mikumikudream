#!/usr/bin/env python3
"""A Polygon Movie maker 0002 file built byte by byte: the importer's criteria read this, never an MMD product."""
import struct

SIGNATURE = b'Polygon Movie maker 0002'
CODE_PAGE = 'cp932'
LINEAR = (20, 20, 107, 107)
IDENTITY_ROTATION = (0.0, 0.0, 0.0, 1.0)
NO_TRANSLATION = (0.0, 0.0, 0.0)


def _encoded(text):
    return text if isinstance(text, bytes) else text.encode(CODE_PAGE, 'replace')


def _fixed(text, size):
    raw = _encoded(text)
    if len(raw) >= size:
        raise ValueError('%r does not fit a %d byte field' % (text, size))
    return raw + b'\x00' * (size - len(raw))


def _variable(text):
    raw = _encoded(text)
    if len(raw) > 255:
        raise ValueError('%r does not fit a variable string' % (text,))
    return bytes((len(raw),)) + raw


def _base(frame, previous, following, index=None):
    out = b'' if index is None else struct.pack('<i', index)
    return out + struct.pack('<iii', frame, previous, following)


def _curve(values):
    return bytes(values)


def _curves(four=None):
    four = LINEAR if four is None else four
    return b''.join(_curve(four) for _ in range(4))


class Model(object):

    def __init__(self, path, name='', name_en='', bone_names=(), morph_names=(), constraints=(), outside=()):
        self.path = path
        self.name = name
        self.name_en = name_en
        self.bone_names = list(bone_names)
        self.morph_names = list(morph_names)
        self.constraints = list(constraints)
        self.outside = list(outside)
        self.draw_order = 0
        self.visible = True
        self.last_frame = 0
        self.initial_bones = [dict(frame=0, translation=NO_TRANSLATION, rotation=IDENTITY_ROTATION, curves=None,
                                   physics=False) for _ in self.bone_names]
        self.bones = []
        self.initial_morphs = [dict(frame=0, weight=0.0) for _ in self.morph_names]
        self.morphs = []
        self.initial_model = dict(frame=0, visible=True, constraints=None, selected=False)
        self.models = []

    def bone(self, name, frame, translation=NO_TRANSLATION, rotation=IDENTITY_ROTATION, curves=None, physics=False):
        self.bones.append(dict(bone=self.bone_names.index(name), frame=frame, translation=translation,
                               rotation=rotation, curves=curves, physics=physics))
        return self

    def bone_initial(self, name, translation=NO_TRANSLATION, rotation=IDENTITY_ROTATION, curves=None, frame=0,
                     physics=False):
        self.initial_bones[self.bone_names.index(name)] = dict(frame=frame, translation=translation, rotation=rotation,
                                                               curves=curves, physics=physics)
        return self

    def morph(self, name, frame, weight):
        self.morphs.append(dict(morph=self.morph_names.index(name), frame=frame, weight=weight))
        return self

    def morph_initial(self, name, weight=0.0, frame=0):
        self.initial_morphs[self.morph_names.index(name)] = dict(frame=frame, weight=weight)
        return self

    def model_key(self, frame, visible=True, constraints=None):
        self.models.append(dict(frame=frame, visible=visible, constraints=constraints, index=len(self.models)))
        return self

    def _tracks(self, keys, initial_count, slot):
        ordered = sorted(keys, key=lambda key: (key[slot], key['frame']))
        chains = [[position] for position in range(initial_count)]
        combined = initial_count + len(ordered)
        for offset, key in enumerate(ordered):
            chains[key[slot]].append(initial_count + offset)
        previous = {}
        following = {}
        for chain in chains:
            for position, entry in enumerate(chain):
                previous[entry] = chain[position - 1] if position else 0
                following[entry] = chain[position + 1] if position + 1 < len(chain) else entry
        return ordered, chains, previous, following, combined

    def bytes(self):
        out = bytearray(b'\x01' if self.visible else b'\x00')
        out += _variable(self.name) + _variable(self.name_en) + _fixed(self.path, 256)
        out += b'\x00'
        out += struct.pack('<i', len(self.bone_names))
        for name in self.bone_names:
            out += _variable(name)
        out += struct.pack('<i', len(self.morph_names))
        for name in self.morph_names:
            out += _variable(name)
        out += struct.pack('<i', len(self.constraints))
        for bone in self.constraints:
            out += struct.pack('<i', bone)
        out += struct.pack('<i', len(self.outside))
        for bone in self.outside:
            out += struct.pack('<i', bone)
        out += struct.pack('<BB', self.draw_order, 1 if self.visible else 0)
        out += struct.pack('<i', -1)
        out += struct.pack('<iiii', -1, -1, -1, -1)
        out += b'\x00'
        out += struct.pack('<i', 0)
        out += struct.pack('<i', self.last_frame)
        for key in self.initial_bones:
            out += _base(key['frame'], 0, 0)
            out += _curves(key['curves'])
            out += struct.pack('<3f4f', *key['translation'], *key['rotation'])
            out += struct.pack('<BB', 0, 1 if key['physics'] else 0)
        ordered, _chains, previous, following, _combined = self._tracks(self.bones, len(self.bone_names), 'bone')
        out += struct.pack('<i', len(ordered))
        for position, key in enumerate(ordered):
            combined = len(self.bone_names) + position
            out += _base(key['frame'], previous[combined], following[combined], combined)
            out += _curves(key['curves'])
            out += struct.pack('<3f4f', *key['translation'], *key['rotation'])
            out += struct.pack('<BB', 0, 1 if key['physics'] else 0)
        for key in self.initial_morphs:
            out += _base(key['frame'], 0, 0)
            out += struct.pack('<fB', key['weight'], 0)
        ordered, _chains, previous, following, _combined = self._tracks(self.morphs, len(self.morph_names), 'morph')
        out += struct.pack('<i', len(ordered))
        for position, key in enumerate(ordered):
            combined = len(self.morph_names) + position
            out += _base(key['frame'], previous[combined], following[combined], combined)
            out += struct.pack('<fB', key['weight'], 0)
        out += self._model_key(self.initial_model, None)
        out += struct.pack('<i', len(self.models))
        for position, key in enumerate(self.models):
            out += self._model_key(key, position)
        for _ in self.bone_names:
            out += struct.pack('<3f4fBBB', 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0, 0, 0)
        for _ in self.morph_names:
            out += struct.pack('<f', 0.0)
        for enabled in self._constraint_states():
            out += b'\x01' if enabled else b'\x00'
        for _ in self.outside:
            out += struct.pack('<iiii', 0, 0, -1, -1)
        out += struct.pack('<BfBB', 1, 1.0, 1, 0)
        return bytes(out)

    def _constraint_states(self):
        states = self.initial_model['constraints']
        return [True] * len(self.constraints) if states is None else states

    def _model_key(self, key, index):
        out = _base(key['frame'], 0, 0, index)
        out += b'\x01' if key['visible'] else b'\x00'
        states = self._constraint_states() if key['constraints'] is None else key['constraints']
        for enabled in states:
            out += b'\x01' if enabled else b'\x00'
        for _ in self.outside:
            out += struct.pack('<ii', -1, -1)
        out += b'\x00'
        return out


class Project(object):

    def __init__(self, width=16, height=9, timeline=297, fov=30.0, physics=2):
        self.width = width
        self.height = height
        self.timeline = timeline
        self.fov = fov
        self.physics = physics
        self.models = []
        self.initial_camera = dict(frame=0, distance=-45.0, look_at=(0.0, 10.0, 0.0), angle=(0.0, 0.0, 0.0),
                                   curves=None, fov=30, perspective=True)
        self.camera_keys = []
        self.light_keys = []
        self.accessories = []
        self.audio_path = ''
        self.audio_enabled = False
        self.video_path = ''
        self.video_enabled = False
        self.image_path = ''
        self.image_enabled = False
        self.current_frame = 0

    def model(self, model):
        self.models.append(model)
        return model

    def camera(self, frame, distance=-45.0, look_at=(0.0, 10.0, 0.0), angle=(0.0, 0.0, 0.0), curves=None, fov=30,
               perspective=True):
        self.camera_keys.append(dict(frame=frame, distance=distance, look_at=look_at, angle=angle, curves=curves,
                                     fov=fov, perspective=perspective, index=len(self.camera_keys)))
        return self

    def camera_initial(self, frame=0, distance=-45.0, look_at=(0.0, 10.0, 0.0), angle=(0.0, 0.0, 0.0), curves=None,
                       fov=30, perspective=True):
        self.initial_camera = dict(frame=frame, distance=distance, look_at=look_at, angle=angle, curves=curves,
                                   fov=fov, perspective=perspective)
        return self

    def light(self, frame, color=(1.0, 1.0, 1.0), direction=(-0.5, -1.0, 0.5)):
        self.light_keys.append(dict(frame=frame, color=color, direction=direction, index=len(self.light_keys)))
        return self

    def accessory(self, name, path):
        self.accessories.append(dict(name=name, path=path))
        return self

    def bytes(self):
        out = bytearray(SIGNATURE + b'\x00' * (30 - len(SIGNATURE)))
        out += struct.pack('<iii f', self.width, self.height, self.timeline, self.fov)
        out += b'\x00' + b'\x01' * 6
        out += struct.pack('<BB', 0, len(self.models))
        for model in self.models:
            out += model.bytes()
        out += self._camera_initial()
        out += struct.pack('<i', len(self.camera_keys))
        for key in self.camera_keys:
            out += _base(key['frame'], 0, 0, key['index'])
            out += struct.pack('<f3f3fii', key['distance'], *key['look_at'], *key['angle'], -1, -1)
            out += _curves_six(key['curves'])
            out += struct.pack('<BiB', 0 if key['perspective'] else 1, key['fov'], 0)
        out += struct.pack('<3f3f3fB', 0.0, 10.0, 0.0, 0.0, 10.0, 45.0, 0.0, 0.0, 0.0, 0)
        out += self._light_initial()
        out += struct.pack('<i', len(self.light_keys))
        for key in self.light_keys:
            out += _base(key['frame'], 0, 0, key['index'])
            out += struct.pack('<3f3fB', *key['color'], *key['direction'], 0)
        out += struct.pack('<3f3f', 0.6, 0.6, 0.6, -0.5, -1.0, 0.5)
        out += struct.pack('<Bi', 0, 0)
        out += struct.pack('<B', len(self.accessories))
        for accessory in self.accessories:
            out += self._accessory(accessory)
        out += struct.pack('<i', self.current_frame)
        out += struct.pack('<ii', 0, 0)
        out += struct.pack('<i', 0) + struct.pack('<B', 0)
        out += struct.pack('<BBB', 0, 0, 0)
        out += struct.pack('<ii', 0, 0)
        out += b'\x00' + _fixed(self.audio_path, 256)
        out += struct.pack('<iif', 0, 0, 1.0) + _fixed(self.video_path, 256)
        out += struct.pack('<i', 1 if self.video_enabled else 0)
        out += struct.pack('<iif', 0, 0, 1.0) + _fixed(self.image_path, 256)
        out += struct.pack('<B', 1 if self.image_enabled else 0)
        out += struct.pack('<BBB', 0, 0, 0)
        out += struct.pack('<f', 30.0)
        out += struct.pack('<ii', 0, -1)
        out += struct.pack('<f', 1.0)
        out += struct.pack('<BB', 0, self.physics)
        return bytes(out)

    def _camera_initial(self):
        key = self.initial_camera
        out = _base(key['frame'], 0, 0)
        out += struct.pack('<f3f3fii', key['distance'], *key['look_at'], *key['angle'], -1, -1)
        out += _curves_six(key['curves'])
        out += struct.pack('<BiB', 0 if key['perspective'] else 1, key['fov'], 0)
        return out

    def _light_initial(self):
        return _base(0, 0, 0) + struct.pack('<3f3fB', 0.6, 0.6, 0.6, -0.5, -1.0, 0.5, 0)

    def _accessory(self, accessory):
        out = b'\x00' + _fixed(accessory['name'], 100) + _fixed(accessory['path'], 256)
        out += b'\x00'
        out += _base(0, 0, 0)
        out += struct.pack('<Bii3f3ffBB', 0x80 | 100, -1, -1, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 10.0, 1, 0)
        out += struct.pack('<i', 0)
        out += struct.pack('<Bii3ff3fBB', 0x80 | 100, -1, -1, 0.0, 0.0, 0.0, 10.0, 0.0, 0.0, 0.0, 1, 0)
        return bytes(out)


def _curves_six(curves=None):
    four = LINEAR if curves is None else curves
    return b''.join(bytes(four) for _ in range(6))
