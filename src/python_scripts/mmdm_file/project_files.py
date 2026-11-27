import os

BINARY_EXTENSION = '.mmdm'
TEXT_EXTENSION = '.json'

FILTERS = [('dialog.filter.project-binary', '*' + BINARY_EXTENSION),
           ('dialog.filter.project-text', '*' + TEXT_EXTENSION)]


def with_extension(path):
    return path if os.path.splitext(path)[1] else path + BINARY_EXTENSION


def encoding_of(path):
    return 'text' if os.path.splitext(path)[1].lower() == TEXT_EXTENSION else 'binary'
