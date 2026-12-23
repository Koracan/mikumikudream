class Lazy:
    __slots__ = ('_count', '_make')

    def __init__(self, count, make):
        self._count = count
        self._make = make

    def __len__(self):
        return self._count

    def make(self, row):
        return self._make(row)


class Node:
    __slots__ = ('_title', '_fields', '_children', '_cache', '_parent', '_row')

    def __init__(self, title, fields=(), children=None):
        self._title = title
        self._fields = fields
        self._children = children
        self._cache = {}
        self._parent = None
        self._row = -1

    def title(self):
        return self._title() if callable(self._title) else self._title

    def fields(self):
        return self._fields() if callable(self._fields) else self._fields

    def child_count(self):
        return 0 if self._children is None else len(self._children)

    def child(self, row):
        cached = self._cache.get(row)
        if cached is not None:
            return cached
        if isinstance(self._children, Lazy):
            node = self._children.make(row)
        else:
            node = self._children[row]
        node._parent = self
        node._row = row
        self._cache[row] = node
        return node

    def parent(self):
        return self._parent

    def row(self):
        return self._row
