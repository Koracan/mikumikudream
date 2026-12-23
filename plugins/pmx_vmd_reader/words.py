import math

from mmdm import i18n


_TYPE_FALLBACKS = {
    'string': 'String',
    'integer': 'Integer',
    'float': 'Float',
    'vector2': 'Vector 2',
    'vector3': 'Vector 3',
    'vector4': 'Vector 4',
    'quaternion': 'Quaternion',
    'index': 'Index',
    'enum': 'Enum',
    'boolean': 'Boolean',
    'flags': 'Flags',
    'curve': 'Curve',
    'bytes': 'Bytes',
    'hex': 'Hex',
}


def told(key, english, *values):
    template = i18n.tr(key)
    sentence = english if template == key else template
    return sentence % values if values else sentence


def type_name(kind):
    return told('plugin.pmx_vmd_reader.type.' + kind, _TYPE_FALLBACKS[kind])


def enum_name(group, value, table, fallback):
    entry = table.get(value)
    if entry is None:
        return str(value)
    suffix, english = entry
    return told('plugin.pmx_vmd_reader.enum.%s.%s' % (group, suffix), english)


def num(value):
    if math.isnan(value):
        return 'NaN'
    if math.isinf(value):
        return 'Infinity' if value > 0 else '-Infinity'
    return format(value, '.6g')


def vec(values):
    return '[' + ', '.join(num(value) for value in values) + ']'


def printable(text):
    out = []
    for character in str(text):
        if character == '\n':
            out.append('\\n')
        elif character == '\r':
            out.append('\\r')
        elif character == '\t':
            out.append('\\t')
        elif ord(character) < 0x20 or ord(character) == 0x7f:
            out.append('\\x%02x' % ord(character))
        else:
            out.append(character)
    return ''.join(out)


def index_name(index, names):
    if 0 <= index < len(names):
        name = printable(names[index])
        if name:
            return '%d (%s)' % (index, name)
    return str(index)


def hex_bytes(data, limit=None):
    if limit is not None and len(data) > limit:
        shown = data[:limit]
        return ' '.join('%02x' % byte for byte in shown) + ' ...'
    return ' '.join('%02x' % byte for byte in data)


def bool_text(value):
    if value:
        return told('plugin.pmx_vmd_reader.value.yes', 'Yes')
    return told('plugin.pmx_vmd_reader.value.no', 'No')


def curve_text(values):
    return '(' + ', '.join(str(value) for value in values) + ')'


def flagged(value, bits, prefix, width):
    labels = []
    for mask, suffix, english in bits:
        if value & mask:
            labels.append(told('plugin.pmx_vmd_reader.flag.%s.%s' % (prefix, suffix), english))
    text = ', '.join(labels)
    hex_text = ('0x%0*x' % (width, value))
    return '%s (%s)' % (text, hex_text) if text else hex_text


def field(name, kind, data):
    return (name, type_name(kind), data)
