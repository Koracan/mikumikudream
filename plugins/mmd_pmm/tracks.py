from mmd_pmm import vmd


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


def bone_key_rows(model):
    rows = []
    for index, (initial, regular) in enumerate(bone_tracks(model)):
        for key in [initial] + sorted(regular, key=lambda one: one.frame):
            rows.append((model.bone_names[index], key.frame, key.translation, key.rotation, key.curves))
    return rows


def morph_key_rows(model):
    rows = []
    for index, (initial, regular) in enumerate(morph_tracks(model)):
        for key in [initial] + sorted(regular, key=lambda one: one.frame):
            rows.append((model.morph_names[index], key.frame, key.weight))
    return rows


def camera_key_rows(project):
    #   A PMM counts its camera keyframes from 1: the one key read before the count is frame 0 of the track, so it is
    #   the key the track starts at and the counted ones come after it.
    return [(key.frame, key.distance, key.look_at, key.angle, key.curves, key.fov, key.perspective)
            for key in [project.camera] + sorted(project.camera_keys, key=lambda one: one.frame)]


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
