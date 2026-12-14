import os

_CATALOG_ENV = 'MMDM_I18N_CATALOG'
_LANGUAGE_ENV = 'MMDM_UI_LANG'
_FALLBACK = 'en'
_ASCII_LOWER = str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz')

_main_table = None
_added_tables = []


def _named(name):
    #   The window writes these after this interpreter started, so the copy os built at import is stale.
    os.reload_environ()
    return os.environ.get(name, '').strip()


def _base_language(code):
    code = code.translate(_ASCII_LOWER)
    for cut in ('-', '_'):
        code = code.split(cut, 1)[0]
    return code


def _key_taken(key):
    if not key:
        return False
    return all(character.isascii() and (character.isalnum() or character in '._-') for character in key)


def _code_taken(code):
    return 2 <= len(code) <= 5 and all('a' <= character <= 'z' for character in code)


def _table(path):
    with open(path, 'rb') as handle:
        text = handle.read().decode('utf-8', 'replace')
    table = {}
    for line in text.splitlines():
        if not line or line.startswith('#'):
            continue
        fields = line.split('\t')
        if len(fields) != 3:
            continue
        key, code, value = fields[0], fields[1].translate(_ASCII_LOWER), fields[2]
        if not _key_taken(key) or not _code_taken(code) or not value:
            continue
        if (key, code) not in table:
            table[(key, code)] = value
    return table


def _main():
    global _main_table
    if _main_table is None:
        path = _named(_CATALOG_ENV)
        try:
            _main_table = _table(path) if path else {}
        except OSError:
            _main_table = {}
    return _main_table


def _add_catalog(path):
    table = _table(path)
    if not table:
        raise ValueError("the catalog at %s has no usable row" % path)
    _added_tables.append(table)
    return table


def _drop_catalog(handle):
    for index, table in enumerate(_added_tables):
        if table is handle:
            del _added_tables[index]
            return


def tr(key):
    language = _base_language(_named(_LANGUAGE_ENV)) or _FALLBACK
    wanted = (language,) if language == _FALLBACK else (language, _FALLBACK)
    tables = [_main()] + _added_tables
    for one in wanted:
        for table in tables:
            text = table.get((key, one))
            if text is not None:
                return text
    return key
