import vmd

#   MMD has no flag that names a model's centre: the bone it places a model by is the one with this name.
CENTRE = '\u30bb\u30f3\u30bf\u30fc'


def _quaternion(one, other):
    x1, y1, z1, w1 = one
    x2, y2, z2, w2 = other
    return (w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
            w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
            w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2)


def _conjugate(quaternion):
    return (-quaternion[0], -quaternion[1], -quaternion[2], quaternion[3])


def _track_of(everything, key, initial_count):
    #   A track is the chain of previous-key links back to one of the per-bone initial keys; the rule is the one the
    #   reference reader walks, including its answer for a chain that does not reach one.
    index = key.previous
    if index > 0:
        total = len(everything)
        last = 0
        while 0 < index < total and index != last:
            holder = everything[index]
            last = index
            index = holder.previous
        return last if last < initial_count else 0
    return key.index if 0 <= key.index < initial_count else 0


def bone_tracks(model):
    everything = model.initial_bone_keys + model.bone_keys
    tracks = [[model.initial_bone_keys[index], []] for index in range(len(model.bone_names))]
    for key in model.bone_keys:
        tracks[_track_of(everything, key, len(model.initial_bone_keys))][1].append(key)
    return tracks


def morph_tracks(model):
    everything = model.initial_morph_keys + model.morph_keys
    tracks = [[model.initial_morph_keys[index], []] for index in range(len(model.morph_names))]
    for key in model.morph_keys:
        tracks[_track_of(everything, key, len(model.initial_morph_keys))][1].append(key)
    return tracks


def placement(model):
    index = model.bone_index(CENTRE)
    if index < 0:
        return None
    key = model.initial_bone_keys[index]
    return index, key.translation, key.rotation


def bone_key_rows(model):
    placed = placement(model)
    centre = -1 if placed is None else placed[0]
    anchor_translation = (0.0, 0.0, 0.0) if placed is None else placed[1]
    anchor_rotation = (0.0, 0.0, 0.0, 1.0) if placed is None else placed[2]
    rows = []
    for index, (initial, regular) in enumerate(bone_tracks(model)):
        for key in [initial] + sorted(regular, key=lambda one: one.frame):
            translation = key.translation
            rotation = key.rotation
            if index == centre:
                if key is initial:
                    translation = (0.0, 0.0, 0.0)
                    rotation = (0.0, 0.0, 0.0, 1.0)
                else:
                    translation = tuple(value - anchor for value, anchor in zip(translation, anchor_translation))
                    rotation = _quaternion(_conjugate(anchor_rotation), rotation)
            rows.append((model.bone_names[index], key.frame, translation, rotation, key.curves))
    return rows


def morph_key_rows(model):
    rows = []
    for index, (initial, regular) in enumerate(morph_tracks(model)):
        for key in [initial] + sorted(regular, key=lambda one: one.frame):
            rows.append((model.morph_names[index], key.frame, key.weight))
    return rows


def ik_key_rows(model):
    rows = []
    for key in [model.initial_model_key] + model.model_keys:
        entries = []
        for position, enabled in enumerate(key.constraints):
            if position >= len(model.constraint_bones):
                break
            bone = model.constraint_bones[position]
            if 0 <= bone < len(model.bone_names):
                entries.append((model.bone_names[bone], enabled))
        if entries:
            rows.append((key.frame, key.visible, entries))
    return rows


def names_over(model):
    return vmd.names_over(model.bone_names, vmd.NAME_BYTES)
