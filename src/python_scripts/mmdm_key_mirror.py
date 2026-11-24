import mmdm_key_value

LEFT = '左'
RIGHT = '右'
AFFIXES = ('L', 'R')


def counterpart(name):
    for one, other in ((LEFT, RIGHT), (RIGHT, LEFT)):
        if one in name:
            return name.replace(one, other, 1)
    if name[-1:] in AFFIXES:
        return name[:-1] + ('R' if name[-1] == 'L' else 'L')
    return ''


def turned(key):
    value = dict(key['value'])
    translation = value['translation']
    value['translation'] = [-translation[0], translation[1], translation[2]]
    rotation = value['rotation']
    value['rotation'] = [rotation[0], -rotation[1], -rotation[2], rotation[3]]
    return value


def turned_onto(key, row, name):
    return mmdm_key_value.onto(mmdm_key_value.with_value(key, turned(key)), row, name)


def is_bone(key):
    return key['kind'] == mmdm_key_value.BONE
