#include "host/py_json.h"

#include "core/text_builder.h"

#include <Python.h>

#include <cstdlib>
#include <cstring>
#include <string>

namespace mmdm {
namespace host {
namespace {

//   One text as the objects a caller reads. This front end wrote the text itself, so the grammar accepted here is the one
//   it writes: an object's members, an array's elements, a string with the escapes this layer emits, a number, and the
//   three literals. Nothing is built twice: no tree of values stands between the bytes and the objects.
struct Reader {
    const char *text;
    std::size_t size;
    std::size_t at = 0;
    std::string *err;
    int depth = 0;

    bool fail(const char *why) {
        if (err != nullptr)
            *err = TextBuilder().literal(why).literal(" at offset ").integer(static_cast<long long>(at)).take();
        return false;
    }

    bool whitespace() {
        while (at < size && (text[at] == ' ' || text[at] == '\t' || text[at] == '\n' || text[at] == '\r'))
            at += 1;
        return true;
    }

    bool append_utf8(std::string &out, unsigned code) const {
        if (code <= 0x7F) {
            out.push_back(static_cast<char>(code));
        } else if (code <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (code >> 6)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        } else if (code <= 0xFFFF) {
            out.push_back(static_cast<char>(0xE0 | (code >> 12)));
            out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xF0 | (code >> 18)));
            out.push_back(static_cast<char>(0x80 | ((code >> 12) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (code & 0x3F)));
        }
        return true;
    }

    bool hex4(unsigned *out) {
        if (at + 4 > size)
            return fail("a \\u escape was left short");
        unsigned value = 0;
        for (int i = 0; i < 4; i++) {
            const char c = text[at + static_cast<std::size_t>(i)];
            unsigned digit = 0;
            if (c >= '0' && c <= '9')
                digit = static_cast<unsigned>(c - '0');
            else if (c >= 'a' && c <= 'f')
                digit = static_cast<unsigned>(c - 'a') + 10U;
            else if (c >= 'A' && c <= 'F')
                digit = static_cast<unsigned>(c - 'A') + 10U;
            else
                return fail("a \\u escape carries a digit that is not hexadecimal");
            value = value * 16U + digit;
        }
        at += 4;
        *out = value;
        return true;
    }

    bool string_body(std::string &out) {
        at += 1;
        while (at < size) {
            const char c = text[at];
            if (c == '"') {
                at += 1;
                return true;
            }
            if (c != '\\') {
                out.push_back(c);
                at += 1;
                continue;
            }
            at += 1;
            if (at >= size)
                return fail("a string was left open");
            const char code = text[at];
            at += 1;
            switch (code) {
            case '"':
                out.push_back('"');
                break;
            case '\\':
                out.push_back('\\');
                break;
            case '/':
                out.push_back('/');
                break;
            case 'b':
                out.push_back('\b');
                break;
            case 'f':
                out.push_back('\f');
                break;
            case 'n':
                out.push_back('\n');
                break;
            case 'r':
                out.push_back('\r');
                break;
            case 't':
                out.push_back('\t');
                break;
            case 'u': {
                unsigned unit = 0;
                if (!hex4(&unit))
                    return false;
                if (unit >= 0xD800 && unit <= 0xDBFF && at + 1 < size && text[at] == '\\' && text[at + 1] == 'u') {
                    at += 2;
                    unsigned low = 0;
                    if (!hex4(&low))
                        return false;
                    const unsigned joined = 0x10000U + ((unit - 0xD800U) << 10) + (low - 0xDC00U);
                    append_utf8(out, joined);
                } else {
                    append_utf8(out, unit);
                }
                break;
            }
            default:
                return fail("a string carries an escape this layer never writes");
            }
        }
        return fail("a string was left open");
    }

    bool value(PyObject **out) {
        whitespace();
        if (at >= size)
            return fail("a value was expected");
        if (++depth > 64)
            return fail("nesting too deep");
        bool ok = false;
        const char c = text[at];
        if (c == '{')
            ok = object(out);
        else if (c == '[')
            ok = array(out);
        else if (c == '"')
            ok = quoted(out);
        else if (c == 't')
            ok = literal("true", Py_True, out);
        else if (c == 'f')
            ok = literal("false", Py_False, out);
        else if (c == 'n')
            ok = literal("null", Py_None, out);
        else
            ok = number(out);
        depth -= 1;
        return ok;
    }

    bool literal(const char *word, PyObject *value, PyObject **out) {
        const std::size_t length = std::strlen(word);
        if (at + length > size || std::memcmp(text + at, word, length) != 0)
            return fail("a literal was expected");
        at += length;
        *out = value;
        Py_INCREF(value);
        return true;
    }

    bool quoted(PyObject **out) {
        //  A string with nothing to unescape is the common case (a name, an identity, a path) and it is decoded where it
        //  stands: the copy and the escape walk would be the whole cost of reading it.
        std::size_t scan = at + 1;
        bool escaped = false;
        while (scan < size) {
            const char c = text[scan];
            if (c == '\\') {
                escaped = true;
                break;
            }
            if (c == '"')
                break;
            scan += 1;
        }
        if (!escaped && scan < size && text[scan] == '"') {
            *out = PyUnicode_FromStringAndSize(text + at + 1, static_cast<Py_ssize_t>(scan - at - 1));
            at = scan + 1;
            return *out != nullptr;
        }
        std::string body;
        if (!string_body(body))
            return false;
        *out = PyUnicode_DecodeUTF8(body.data(), static_cast<Py_ssize_t>(body.size()), "replace");
        return *out != nullptr;
    }

    bool number(PyObject **out) {
        const std::size_t began = at;
        bool integral = true;
        if (at < size && (text[at] == '-' || text[at] == '+'))
            at += 1;
        while (at < size) {
            const char c = text[at];
            if ((c >= '0' && c <= '9')) {
                at += 1;
                continue;
            }
            if (c == '.' || c == 'e' || c == 'E') {
                integral = false;
                at += 1;
                if (at < size && (text[at] == '+' || text[at] == '-'))
                    at += 1;
                continue;
            }
            break;
        }
        if (at == began)
            return fail("a value was expected");
        const std::string digits(text + began, at - began);
        if (integral) {
            *out = PyLong_FromString(const_cast<char *>(digits.c_str()), nullptr, 10);
        } else {
            *out = PyFloat_FromDouble(std::strtod(digits.c_str(), nullptr));
        }
        return *out != nullptr;
    }

    bool object(PyObject **out) {
        at += 1;
        PyObject *dict = PyDict_New();
        if (dict == nullptr)
            return false;
        whitespace();
        if (at < size && text[at] == '}') {
            at += 1;
            *out = dict;
            return true;
        }
        for (;;) {
            whitespace();
            if (at >= size || text[at] != '"') {
                Py_DECREF(dict);
                return fail("a member name was expected");
            }
            PyObject *py_key = nullptr;
            if (!quoted(&py_key)) {
                Py_DECREF(dict);
                return false;
            }
            whitespace();
            if (at >= size || text[at] != ':') {
                Py_DECREF(py_key);
                Py_DECREF(dict);
                return fail("':' was expected");
            }
            at += 1;
            PyObject *member = nullptr;
            if (!value(&member)) {
                Py_DECREF(py_key);
                Py_DECREF(dict);
                return false;
            }
            if (PyDict_SetItem(dict, py_key, member) != 0) {
                Py_XDECREF(py_key);
                Py_DECREF(member);
                Py_DECREF(dict);
                return false;
            }
            Py_DECREF(py_key);
            Py_DECREF(member);
            whitespace();
            if (at < size && text[at] == ',') {
                at += 1;
                continue;
            }
            if (at < size && text[at] == '}') {
                at += 1;
                *out = dict;
                return true;
            }
            Py_DECREF(dict);
            return fail("',' or '}' was expected");
        }
    }

    bool array(PyObject **out) {
        at += 1;
        PyObject *list = PyList_New(0);
        if (list == nullptr)
            return false;
        whitespace();
        if (at < size && text[at] == ']') {
            at += 1;
            *out = list;
            return true;
        }
        for (;;) {
            PyObject *item = nullptr;
            if (!value(&item)) {
                Py_DECREF(list);
                return false;
            }
            if (PyList_Append(list, item) != 0) {
                Py_DECREF(item);
                Py_DECREF(list);
                return false;
            }
            Py_DECREF(item);
            whitespace();
            if (at < size && text[at] == ',') {
                at += 1;
                continue;
            }
            if (at < size && text[at] == ']') {
                at += 1;
                *out = list;
                return true;
            }
            Py_DECREF(list);
            return fail("',' or ']' was expected");
        }
    }
};

}

PyObject *json_to_python(const char *text, std::size_t size, std::string *err) {
    Reader reader{text, size, 0, err, 0};
    PyObject *out = nullptr;
    if (!reader.value(&out))
        return nullptr;
    reader.whitespace();
    if (reader.at != reader.size) {
        Py_XDECREF(out);
        reader.fail("trailing characters after the value");
        return nullptr;
    }
    return out;
}

}
}
