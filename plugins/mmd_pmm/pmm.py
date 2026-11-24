import ctypes
import struct
import sys

SIGNATURE = b'Polygon Movie maker 0002'
_CODE_PAGE = 'cp932'
_FIXED_PATH = 256
_ACCESSORY_NAME = 100
_PRIVATE_USE = (0xE000, 0xF8FF)
_REPLACEMENT = 0xFFFD


class PmmError(ValueError):
    pass


class Curve:
    __slots__ = ('x0', 'y0', 'x1', 'y1')

    def __init__(self, x0, y0, x1, y1):
        self.x0 = x0
        self.y0 = y0
        self.x1 = x1
        self.y1 = y1

    def as_tuple(self):
        return (self.x0, self.y0, self.x1, self.y1)


class BoneKey:
    __slots__ = ('frame', 'previous', 'following', 'curves', 'translation', 'rotation', 'selected',
                 'physics_disabled', 'index')

    def __init__(self):
        self.frame = 0
        self.previous = 0
        self.following = 0
        self.curves = ()
        self.translation = (0.0, 0.0, 0.0)
        self.rotation = (0.0, 0.0, 0.0, 1.0)
        self.selected = False
        self.physics_disabled = False
        self.index = -1


class MorphKey:
    __slots__ = ('frame', 'previous', 'following', 'weight', 'selected', 'index')

    def __init__(self):
        self.frame = 0
        self.previous = 0
        self.following = 0
        self.weight = 0.0
        self.selected = False
        self.index = -1


class ModelKey:
    __slots__ = ('frame', 'previous', 'following', 'visible', 'constraints', 'outside_parents', 'selected', 'index')

    def __init__(self):
        self.frame = 0
        self.previous = 0
        self.following = 0
        self.visible = True
        self.constraints = ()
        self.outside_parents = ()
        self.selected = False
        self.index = -1


class BoneState:
    __slots__ = ('translation', 'rotation', 'dirty', 'physics_disabled', 'tracks_selected')

    def __init__(self):
        self.translation = (0.0, 0.0, 0.0)
        self.rotation = (0.0, 0.0, 0.0, 1.0)
        self.dirty = False
        self.physics_disabled = False
        self.tracks_selected = 0


class OutsideParentState:
    __slots__ = ('begin', 'end', 'model', 'bone')

    def __init__(self):
        self.begin = 0
        self.end = 0
        self.model = -1
        self.bone = -1


class CameraKey:
    __slots__ = ('frame', 'previous', 'following', 'distance', 'look_at', 'angle', 'parent_model',
                 'parent_bone', 'curves', 'perspective', 'fov', 'selected', 'index')

    def __init__(self):
        self.frame = 0
        self.previous = 0
        self.following = 0
        self.distance = 0.0
        self.look_at = (0.0, 0.0, 0.0)
        self.angle = (0.0, 0.0, 0.0)
        self.parent_model = -1
        self.parent_bone = -1
        self.curves = ()
        self.perspective = True
        self.fov = 30
        self.selected = False
        self.index = -1


class LightKey:
    __slots__ = ('frame', 'previous', 'following', 'color', 'direction', 'selected', 'index')

    def __init__(self):
        self.frame = 0
        self.previous = 0
        self.following = 0
        self.color = (0.6, 0.6, 0.6)
        self.direction = (-0.5, -1.0, 0.5)
        self.selected = False
        self.index = -1


class AccessoryKey:
    __slots__ = ('frame', 'previous', 'following', 'opacity', 'visible', 'parent_model', 'parent_bone',
                 'translation', 'orientation', 'scale', 'shadow', 'selected', 'index')

    def __init__(self):
        self.frame = 0
        self.previous = 0
        self.following = 0
        self.opacity = 1.0
        self.visible = True
        self.parent_model = -1
        self.parent_bone = -1
        self.translation = (0.0, 0.0, 0.0)
        self.orientation = (0.0, 0.0, 0.0)
        self.scale = 10.0
        self.shadow = True
        self.selected = False
        self.index = -1


class Accessory:
    __slots__ = ('name', 'path', 'draw_order', 'opacity', 'visible', 'parent_model', 'parent_bone',
                 'translation', 'scale', 'orientation', 'shadow', 'add_blend', 'initial', 'keys')

    def __init__(self):
        self.name = ''
        self.path = ''
        self.draw_order = 0
        self.opacity = 1.0
        self.visible = True
        self.parent_model = -1
        self.parent_bone = -1
        self.translation = (0.0, 0.0, 0.0)
        self.scale = 10.0
        self.orientation = (0.0, 0.0, 0.0)
        self.shadow = True
        self.add_blend = False
        self.initial = None
        self.keys = []


class Model:
    __slots__ = ('name_ja', 'name_en', 'path', 'fixed_tracks', 'bone_names', 'morph_names',
                 'constraint_bones', 'outside_parent_bones', 'draw_order', 'visible', 'selected_bone',
                 'selected_morphs', 'expansion_states', 'vertical_scroll', 'last_frame', 'initial_bone_keys',
                 'bone_keys', 'initial_morph_keys', 'morph_keys', 'initial_model_key', 'model_keys',
                 'bone_states', 'morph_states', 'constraint_states', 'outside_parent_states', 'blend_enabled',
                 'edge_width', 'self_shadow_enabled', 'transform_order')

    def __init__(self):
        self.name_ja = ''
        self.name_en = ''
        self.path = ''
        self.fixed_tracks = 0
        self.bone_names = []
        self.morph_names = []
        self.constraint_bones = []
        self.outside_parent_bones = []
        self.draw_order = 0
        self.visible = True
        self.selected_bone = -1
        self.selected_morphs = (-1, -1, -1, -1)
        self.expansion_states = ()
        self.vertical_scroll = 0
        self.last_frame = 0
        self.initial_bone_keys = []
        self.bone_keys = []
        self.initial_morph_keys = []
        self.morph_keys = []
        self.initial_model_key = None
        self.model_keys = []
        self.bone_states = []
        self.morph_states = []
        self.constraint_states = []
        self.outside_parent_states = []
        self.blend_enabled = True
        self.edge_width = 0.0
        self.self_shadow_enabled = True
        self.transform_order = 0

    def bone_index(self, name):
        try:
            return self.bone_names.index(name)
        except ValueError:
            return -1


class Project:
    __slots__ = ('output_width', 'output_height', 'timeline_width', 'camera_fov', 'models', 'camera',
                 'camera_keys', 'light', 'light_keys', 'accessories', 'audio_path', 'audio_enabled',
                 'background_video_path', 'background_video_enabled', 'background_image_path',
                 'background_image_enabled', 'physics_mode', 'current_frame', 'begin_frame', 'end_frame',
                 'trailing_bytes')

    def __init__(self):
        self.output_width = 0
        self.output_height = 0
        self.timeline_width = 0
        self.camera_fov = 30.0
        self.models = []
        self.camera = None
        self.camera_keys = []
        self.light = None
        self.light_keys = []
        self.accessories = []
        self.audio_path = ''
        self.audio_enabled = False
        self.background_video_path = ''
        self.background_video_enabled = False
        self.background_image_path = ''
        self.background_image_enabled = False
        self.physics_mode = 0
        self.current_frame = 0
        self.begin_frame = 0
        self.end_frame = 0
        self.trailing_bytes = 0

    @property
    def physics_on(self):
        return self.physics_mode != 0

    @property
    def camera_aspect(self):
        if self.output_width > 0 and self.output_height > 0:
            return self.output_width / self.output_height
        return None


class _Reader:
    __slots__ = ('data', 'at')

    def __init__(self, data):
        self.data = data
        self.at = 0

    def take(self, count, what):
        end = self.at + count
        if end > len(self.data):
            raise PmmError('the file ends inside %s (offset %d, %d bytes needed, %d left)'
                           % (what, self.at, count, len(self.data) - self.at))
        chunk = self.data[self.at:end]
        self.at = end
        return chunk

    def u8(self, what):
        return self.take(1, what)[0]

    def i32(self, what):
        return struct.unpack('<i', self.take(4, what))[0]

    def f32(self, what):
        return struct.unpack('<f', self.take(4, what))[0]

    def vec3(self, what):
        return struct.unpack('<3f', self.take(12, what))

    def vec4(self, what):
        return struct.unpack('<4f', self.take(16, what))

    def text(self, count, what):
        return _read(self.take(count, what))

    def variable_text(self, what):
        return self.text(self.u8(what + ' length'), what)

    def fixed_text(self, size, what):
        return _read(_fixed(self.take(size, what)))


def _code_pages():
    #   MMD writes a name out of a Shift-JIS buffer and a file path in the ANSI code page of the machine that saved
    #   the project, which is not this machine's: a project outlives the locale it was written under.
    ansi = _CODE_PAGE
    if sys.platform == 'win32':
        ansi = 'cp%d' % ctypes.windll.kernel32.GetACP()
    return tuple(dict.fromkeys((_CODE_PAGE, 'gb18030', ansi)))


_CODE_PAGES = _code_pages()


def _read(raw):
    readings = _readings(raw)
    for text in readings:
        if not _unmapped(text):
            return text
    return readings[0]


def _readings(raw):
    readings = []
    for code_page in _CODE_PAGES:
        try:
            text = raw.decode(code_page)
        except UnicodeDecodeError:
            continue
        if text not in readings:
            readings.append(text)
    return readings or [raw.decode(_CODE_PAGE, 'replace')]


def _unmapped(text):
    #   Windows' CP932 never fails: the bytes it has no character for land in the private use area or on the
    #   replacement character, which is how a code page that could not read them announces itself.
    return any(_PRIVATE_USE[0] <= ord(character) <= _PRIVATE_USE[1] or ord(character) == _REPLACEMENT
               for character in text)


def _fixed(raw):
    cut = raw.find(b'\x00')
    return raw if cut < 0 else raw[:cut]


def path_readings(path):
    #   How these bytes read under the other code pages MMD's locales write them in: the caller names a file with
    #   each reading and keeps the one the disk answers for, so a project made elsewhere still finds its models.
    readings = [path]
    for source in _CODE_PAGES:
        try:
            raw = path.encode(source)
        except UnicodeEncodeError:
            continue
        for text in _readings(raw):
            if text not in readings:
                readings.append(text)
    return readings


def _base_key(reader, key, include_index):
    if include_index:
        key.index = reader.i32('a keyframe index')
    key.frame = reader.i32('a keyframe frame')
    key.previous = reader.i32('a keyframe previous index')
    key.following = reader.i32('a keyframe next index')


def _interpolation(reader):
    return Curve(reader.u8('an interpolation byte'), reader.u8('an interpolation byte'),
                 reader.u8('an interpolation byte'), reader.u8('an interpolation byte'))


def _bone_key(reader, include_index):
    key = BoneKey()
    _base_key(reader, key, include_index)
    key.curves = (_interpolation(reader), _interpolation(reader), _interpolation(reader), _interpolation(reader))
    key.translation = reader.vec3('a bone keyframe translation')
    key.rotation = reader.vec4('a bone keyframe rotation')
    key.selected = reader.u8('a bone keyframe selected flag') != 0
    key.physics_disabled = reader.u8('a bone keyframe physics flag') != 0
    return key


def _morph_key(reader, include_index):
    key = MorphKey()
    _base_key(reader, key, include_index)
    key.weight = reader.f32('a morph keyframe weight')
    key.selected = reader.u8('a morph keyframe selected flag') != 0
    return key


def _model_key(reader, model, include_index):
    key = ModelKey()
    _base_key(reader, key, include_index)
    key.visible = reader.u8('a model keyframe visible flag') != 0
    key.constraints = tuple(reader.u8('a model keyframe constraint flag') != 0
                            for _ in model.constraint_bones)
    key.outside_parents = tuple((reader.i32('an outside parent model index'), reader.i32('an outside parent bone index'))
                                for _ in model.outside_parent_bones)
    key.selected = reader.u8('a model keyframe selected flag') != 0
    return key


def _camera_key(reader, include_index):
    key = CameraKey()
    _base_key(reader, key, include_index)
    key.distance = reader.f32('a camera keyframe distance')
    key.look_at = reader.vec3('a camera keyframe look-at point')
    key.angle = reader.vec3('a camera keyframe angle')
    key.parent_model = reader.i32('a camera keyframe parent model index')
    key.parent_bone = reader.i32('a camera keyframe parent bone index')
    key.curves = tuple(_interpolation(reader) for _ in range(6))
    key.perspective = reader.u8('a camera keyframe perspective flag') == 0
    key.fov = reader.i32('a camera keyframe field of view')
    key.selected = reader.u8('a camera keyframe selected flag') != 0
    return key


def _light_key(reader, include_index):
    key = LightKey()
    _base_key(reader, key, include_index)
    key.color = reader.vec3('a light keyframe color')
    key.direction = reader.vec3('a light keyframe direction')
    key.selected = reader.u8('a light keyframe selected flag') != 0
    return key


def _accessory_key(reader, include_index):
    key = AccessoryKey()
    _base_key(reader, key, include_index)
    packed = reader.u8('an accessory keyframe opacity and visible byte')
    key.opacity = (packed & 0x7F) / 100.0
    key.visible = (packed & 0x80) != 0
    key.parent_model = reader.i32('an accessory keyframe parent model index')
    key.parent_bone = reader.i32('an accessory keyframe parent bone index')
    key.translation = reader.vec3('an accessory keyframe translation')
    key.orientation = reader.vec3('an accessory keyframe orientation')
    key.scale = reader.f32('an accessory keyframe scale')
    key.shadow = reader.u8('an accessory keyframe shadow flag') != 0
    key.selected = reader.u8('an accessory keyframe selected flag') != 0
    return key


def _accessory(reader):
    accessory = Accessory()
    reader.u8('an accessory index')
    accessory.name = reader.fixed_text(_ACCESSORY_NAME, 'an accessory name')
    accessory.path = reader.fixed_text(_FIXED_PATH, 'an accessory path')
    accessory.draw_order = reader.u8('an accessory draw order')
    accessory.initial = _accessory_key(reader, False)
    accessory.keys = [_accessory_key(reader, True) for _ in range(reader.i32('an accessory keyframe count'))]
    packed = reader.u8('an accessory opacity and visible byte')
    accessory.opacity = (packed & 0x7F) / 100.0
    accessory.visible = (packed & 0x80) != 0
    accessory.parent_model = reader.i32('an accessory parent model index')
    accessory.parent_bone = reader.i32('an accessory parent bone index')
    accessory.translation = reader.vec3('an accessory translation')
    accessory.scale = reader.f32('an accessory scale')
    accessory.orientation = reader.vec3('an accessory orientation')
    accessory.shadow = reader.u8('an accessory shadow flag') != 0
    accessory.add_blend = reader.u8('an accessory add-blend flag') != 0
    return accessory


def _names(reader, count):
    return [reader.variable_text('a name') for _ in range(count)]


def _indices(reader, count):
    return [reader.i32('an index') for _ in range(count)]


def _model(reader):
    model = Model()
    reader.u8('a model index')
    model.name_ja = reader.variable_text('a model name')
    model.name_en = reader.variable_text('a model English name')
    model.path = reader.fixed_text(_FIXED_PATH, 'a model path')
    model.fixed_tracks = reader.u8('a model fixed track count')
    model.bone_names = _names(reader, reader.i32('a model bone count'))
    model.morph_names = _names(reader, reader.i32('a model morph count'))
    model.constraint_bones = _indices(reader, reader.i32('a model constraint bone count'))
    model.outside_parent_bones = _indices(reader, reader.i32('a model outside parent bone count'))
    model.draw_order = reader.u8('a model draw order')
    model.visible = reader.u8('a model visible flag') != 0
    model.selected_bone = reader.i32('a model selected bone index')
    model.selected_morphs = tuple(reader.i32('a model selected morph index') for _ in range(4))
    model.expansion_states = tuple(reader.u8('a model expansion state') for _ in range(
        reader.u8('a model expansion state count')))
    model.vertical_scroll = reader.i32('a model vertical scroll')
    model.last_frame = reader.i32('a model last frame')
    model.initial_bone_keys = [_bone_key(reader, False) for _ in range(len(model.bone_names))]
    model.bone_keys = [_bone_key(reader, True) for _ in range(reader.i32('a bone keyframe count'))]
    model.initial_morph_keys = [_morph_key(reader, False) for _ in range(len(model.morph_names))]
    model.morph_keys = [_morph_key(reader, True) for _ in range(reader.i32('a morph keyframe count'))]
    model.initial_model_key = _model_key(reader, model, False)
    model.model_keys = [_model_key(reader, model, True) for _ in range(reader.i32('a model keyframe count'))]
    model.bone_states = []
    for _ in range(len(model.bone_names)):
        state = BoneState()
        state.translation = reader.vec3('a bone state translation')
        state.rotation = reader.vec4('a bone state rotation')
        state.dirty = reader.u8('a bone state dirty flag') != 0
        state.physics_disabled = reader.u8('a bone state physics flag') != 0
        state.tracks_selected = reader.u8('a bone state selected track count')
        model.bone_states.append(state)
    model.morph_states = [reader.f32('a morph state weight') for _ in range(len(model.morph_names))]
    model.constraint_states = [reader.u8('a constraint state flag') != 0 for _ in model.constraint_bones]
    model.outside_parent_states = []
    for _ in model.outside_parent_bones:
        state = OutsideParentState()
        state.begin = reader.i32('an outside parent state begin frame')
        state.end = reader.i32('an outside parent state end frame')
        state.model = reader.i32('an outside parent state model index')
        state.bone = reader.i32('an outside parent state bone index')
        model.outside_parent_states.append(state)
    model.blend_enabled = reader.u8('a model blend flag') != 0
    model.edge_width = reader.f32('a model edge width')
    model.self_shadow_enabled = reader.u8('a model self shadow flag') != 0
    model.transform_order = reader.u8('a model transform order')
    return model


def _tail(project, reader):
    reader.u8('a selected accessory index')
    reader.i32('an accessory horizontal scroll')
    project.accessories = [_accessory(reader) for _ in range(reader.u8('an accessory count'))]
    project.current_frame = reader.i32('the current frame')
    reader.i32('a horizontal scroll')
    reader.i32('a horizontal scroll thumb')
    reader.i32('an editing mode')
    reader.u8('a camera look mode')
    reader.u8('a loop flag')
    reader.u8('a begin frame flag')
    reader.u8('an end frame flag')
    project.begin_frame = reader.i32('the begin frame')
    project.end_frame = reader.i32('the end frame')
    project.audio_enabled = reader.u8('an audio enabled flag') != 0
    project.audio_path = reader.fixed_text(_FIXED_PATH, 'an audio path')
    reader.i32('a background video offset x')
    reader.i32('a background video offset y')
    reader.f32('a background video scale')
    project.background_video_path = reader.fixed_text(_FIXED_PATH, 'a background video path')
    project.background_video_enabled = reader.i32('a background video enabled flag') != 0
    reader.i32('a background image offset x')
    reader.i32('a background image offset y')
    reader.f32('a background image scale')
    project.background_image_path = reader.fixed_text(_FIXED_PATH, 'a background image path')
    project.background_image_enabled = reader.u8('a background image enabled flag') != 0
    reader.u8('an information shown flag')
    reader.u8('a grid and axis shown flag')
    reader.u8('a ground shadow shown flag')
    reader.f32('a preferred fps')
    reader.i32('a screen capture mode')
    reader.i32('an accessory index after models')
    reader.f32('a ground shadow brightness')
    reader.u8('a translucent ground shadow flag')
    project.physics_mode = reader.u8('a physics simulation mode')


def parse(data):
    reader = _Reader(data)
    if not reader.take(30, 'the signature').startswith(SIGNATURE):
        raise PmmError('not a Polygon Movie maker 0002 project: the first %d bytes are not that signature'
                       % len(SIGNATURE))
    project = Project()
    project.output_width = reader.i32('the output width')
    project.output_height = reader.i32('the output height')
    project.timeline_width = reader.i32('the timeline width')
    project.camera_fov = reader.f32('the camera field of view')
    for what in ('the editing CLA flag', 'the camera panel flag', 'the light panel flag', 'the accessory panel flag',
                 'the bone panel flag', 'the morph panel flag', 'the self shadow panel flag'):
        reader.u8(what)
    reader.u8('a selected model index')
    project.models = [_model(reader) for _ in range(reader.u8('a model count'))]
    project.camera = _camera_key(reader, False)
    project.camera_keys = [_camera_key(reader, True) for _ in range(reader.i32('a camera keyframe count'))]
    reader.vec3('a camera look-at point')
    reader.vec3('a camera position')
    reader.vec3('a camera angle')
    reader.u8('a camera perspective flag')
    project.light = _light_key(reader, False)
    project.light_keys = [_light_key(reader, True) for _ in range(reader.i32('a light keyframe count'))]
    reader.vec3('a light color')
    reader.vec3('a light direction')
    _tail(project, reader)
    project.trailing_bytes = len(data) - reader.at
    return project


def load(path):
    with open(path, 'rb') as handle:
        return parse(handle.read())
