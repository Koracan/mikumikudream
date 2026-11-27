from pmx_bone_names import bone_names


class Row:
    __slots__ = ('position', 'stem', 'members', 'rigid', 'tail_length', 'chosen', 'invented')

    def __init__(self, position, stem, members, rigid, tail_length, chosen, invented):
        self.position = position
        self.stem = stem
        self.members = members
        self.rigid = rigid
        self.tail_length = tail_length
        self.chosen = chosen
        self.invented = invented

    def wanted_names(self):
        return tuple((index, self.chosen + bone_names.tail_of(name)) for index, name in self.members)


_COUNTERS = range(1, 100)


def _numbered(stem, tail_length, counter, limit):
    ending = '' if counter == 1 else str(counter)
    room = limit - tail_length - len(ending)
    if room < 1:
        return None
    return stem[:room] + ending


def _numbered_apart(rows, model, limit):
    #   Two groups may suggest the same stem, or suggest one another bone already carries; this is where a suggested
    #   name is moved apart from them, so that the names a person is offered are the ones that can be written.
    kept = set()
    renamed = set()
    for row in rows:
        renamed.update(index for index, _ in row.members)
    for index, name in enumerate(model.bone_names):
        if index not in renamed:
            kept.add(name)
    for row in rows:
        for counter in _COUNTERS:
            candidate = _numbered(row.chosen, row.tail_length, counter, limit)
            if candidate is None:
                break
            names = [candidate + bone_names.tail_of(name) for _, name in row.members]
            if len(set(names)) == len(names) and not kept.intersection(names):
                row.chosen = candidate
                kept.update(names)
                break


def survey(document, glossary, limit=bone_names.VMD_NAME_BYTES):
    model = document.model
    groups = {}
    order = []
    for index, name in enumerate(model.bone_names):
        if not bone_names.problems(name, limit):
            continue
        stem = bone_names.stem_of(name)
        if stem not in groups:
            groups[stem] = []
            order.append(stem)
        groups[stem].append((index, name))
    rows = []
    for stem in order:
        members = tuple(groups[stem])
        tail_length = max(len(bone_names.tail_of(name)) for _, name in members)
        chosen = bone_names.suggestion(glossary, stem, tail_length, limit)
        invented = chosen is None
        if invented:
            chosen = bone_names.fallback_stem(members[0][0])
        rigid = sum(1 for index, _ in members if index in model.rigid_bones)
        rows.append(Row(len(rows), stem, members, rigid, tail_length, chosen, invented))
    _numbered_apart(rows, model, limit)
    rows.sort(key=lambda row: (-len(row.members), row.stem))
    for position, row in enumerate(rows):
        row.position = position
    return tuple(rows)


def review(model, rows, limit=bone_names.VMD_NAME_BYTES):
    changes = {}
    for row in rows:
        for index, name in row.wanted_names():
            if name != model.bone_names[index]:
                changes[index] = name
    final = [changes.get(index, name) for index, name in enumerate(model.bone_names)]
    carriers = {}
    for index, name in enumerate(final):
        carriers.setdefault(name, []).append(index)
    problems = []
    for row in rows:
        found = set()
        if not row.chosen:
            found.add('empty')
        for _, name in row.wanted_names():
            found.update(bone_names.chosen_problems(name, limit))
            if len(carriers[name]) > 1:
                found.add('duplicate')
        if found:
            problems.append((row.position, tuple(sorted(found))))
    return changes, tuple(problems)


def still_unsafe(model, changes, limit=bone_names.VMD_NAME_BYTES):
    return tuple(index for index, name in enumerate(model.bone_names)
                 if bone_names.problems(changes.get(index, name), limit))
