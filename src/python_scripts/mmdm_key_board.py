_sheet = None


def hold(keys, anchor, source):
    global _sheet
    _sheet = {'anchor': anchor, 'source': source, 'keys': list(keys)}
    return _sheet


def sheet():
    return _sheet


def drop():
    global _sheet
    _sheet = None
