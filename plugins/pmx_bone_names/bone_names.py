import re

CP932 = 'cp932'
VMD_NAME_BYTES = 15

_TAIL = re.compile(r'(?:_[0-9]+)+$')


def byte_length(name):
    try:
        return len(name.encode(CP932))
    except UnicodeEncodeError:
        return None


def problems(name, limit=VMD_NAME_BYTES):
    if not name:
        return ('empty',)
    found = []
    length = byte_length(name)
    if length is None:
        found.append('not-cp932')
    elif length > limit:
        found.append('too-long')
    if any(ord(character) < 0x20 for character in name):
        found.append('control')
    return tuple(found)


def tail_of(name):
    match = _TAIL.search(name)
    return match.group(0) if match else ''


def stem_of(name):
    match = _TAIL.search(name)
    return name[:match.start()] if match else name


def chosen_problems(name, limit=VMD_NAME_BYTES):
    if not name:
        return ('empty',)
    found = []
    if not all(0x20 < ord(character) < 0x7f for character in name):
        found.append('not-ascii')
    if len(name) > limit:
        found.append('too-long')
    return tuple(found)


class Glossary:
    __slots__ = ('sides', 'words')

    def __init__(self, sides=(), words=()):
        self.sides = tuple(sorted(sides, key=lambda pair: -len(pair[0])))
        self.words = tuple(sorted(words, key=lambda pair: -len(pair[0])))


def read_glossary(path):
    sides = []
    words = []
    with open(path, encoding='utf-8') as handle:
        for line in handle.read().splitlines():
            if not line or line.startswith('#'):
                continue
            fields = line.split('\t')
            if len(fields) != 3:
                continue
            kind, source, translated = fields
            if not source or not translated:
                continue
            if kind == 'side':
                sides.append((source, translated))
            elif kind == 'word':
                words.append((source, translated))
    return Glossary(sides, words)


def _side(glossary, stem):
    for source, translated in glossary.sides:
        if stem.startswith(source):
            return translated, stem[len(source):]
    return '', stem


def _visible(text):
    return ''.join(character for character in text
                   if character.isascii() and (character.isalnum() or character == '_'))


def _words(glossary, text):
    pieces = []
    while text:
        for source, translated in glossary.words:
            if text.startswith(source):
                pieces.append(translated)
                text = text[len(source):]
                break
        else:
            pieces.append(_visible(text))
            break
    return ''.join(pieces)


def suggestion(glossary, stem, tail_length, limit=VMD_NAME_BYTES):
    side, rest = _side(glossary, stem)
    body = _words(glossary, rest)
    room = limit - tail_length - len(side)
    if not body or room < 1:
        return None
    if len(body) > room:
        body = body[len(body) - room:].lstrip('_')
    return side + body if body else None


def fallback_stem(index):
    return 'b%d' % index
