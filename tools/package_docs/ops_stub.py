#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内 mmdm/ops.pyi 的渲染与判据。

模块那一面由 C++ 在初始化时按注册表造出来；编辑器与类型检查器读的这一面是同一份 --api-json 的另一张纸，
所以两边的名字只有一个来源。stub 只列可见的那些：可见性就是承诺面。一条答复声明的键在这里长成 TypedDict
类，嵌套的键再长一个，注解写的每个字都来自那份导出。

用法：

    text = ops_stub_text(payload)
    problems = ops_stub_problems(payload, text)
    problems = ops_stub_shape_problems(payload, text)
"""

import ast
import keyword
import os
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from tools.package_docs import api_doc
from tools.runtime import python_embed

#: 包内 mmdm 库的旁边：那个包是 python_scripts/ 下的一个目录，不是生成的 .py。
OPS_STUB_PACKAGE = "mmdm"
OPS_STUB_NAME = "ops.pyi"
OPS_STUB_PATH = "%s/%s/%s" % (python_embed.SCRIPTS_DIR_NAME, OPS_STUB_PACKAGE, OPS_STUB_NAME)

GENERATED_OPS_STUB = "ops-stub"

#: 这份 stub 为什么进包：打包时它连同这句话进清单。
STUB_WHY = ("the editor's and type checker's view of mmdm.ops: one signature per visible operator, rendered from the"
            " same --api-json that rendered the documents beside it, so a script can be completed and read while the"
            " program is not running -- the module itself is built by the program when it initialises, this file is"
            " only ever read")

#: 一条参数声明里的类型名到它的 Python 注解：值就是它声明的那个类型，没有第二张对照表。
PARAM_ANNOTATIONS = {
    "text": "str",
    "texts": "list[str]",
    "groups": "list[list[str]]",
    "integer": "int",
    "number": "float",
    "switch": "bool",
    "integers": "list[int]",
    "numbers": "list[float]",
    "curves": "dict[str, list[float]]",
    "poses": "list[dict[str, list[float]]]",
}

#: 取值表里的取值就是 Python 那边写的那串文本的只有 text：switch 的 true/false 是布尔的两种拼法，
#: curves 那几个名字是那个字典的键，都不是这个参数本身该写成什么。
PARAM_VALUES_AS_TEXT = PARAM_ANNOTATIONS["text"]

#: 答复那棵树里带嵌套的两种 kind；其余的 kind 是标量，注解的字来自 api_doc 那张，这里不另抄一份。
ANSWER_OBJECT = "object"
ANSWER_LIST = "list"

#: 一条答复没有可声明的键时写的那个注解：api_doc 对同一格写的就是它。
ANSWER_OPEN_KEYS = api_doc.API_DOC_ANSWER_TYPES[ANSWER_OBJECT]

ANSWER_CLASS_PREFIX = "_"
ANSWER_CLASS_SUFFIX = "Answer"
CLASS_PREFIX = "class "
CLASS_BASE = "TypedDict"
CLASS_HEAD = "class %s(TypedDict):"
CLASS_KEY = "    %s: %s"
FUNCTIONAL_HEAD = "%s = TypedDict(%s, {"
FUNCTIONAL_KEY = "    %s: %s,"
FUNCTIONAL_CLOSE = "})"
NOT_REQUIRED = "NotRequired[%s]"
LITERAL = "Literal[%s]"
OPTIONAL = "%s | None"
LIST_OF = "list[%s]"
VALUE_SEPARATOR = ", "

DEF_PREFIX = "def "
DEFAULT = " = ..."

ANNOTATION_NAME = "name"
ANNOTATION_LIST = "list"
ANNOTATION_NOT_REQUIRED = "NotRequired"

STUB_HEAD = ('"""mmdm.ops: one function per operator this build registers, generated from its operator table."""',
             "",
             "from typing import Literal, NotRequired, TypedDict")

BLOCK_SEPARATOR = "\n\n\n"


def _param_order(entry):
    """必填在前、可选在后：与模块那份签名同一顺序（Python 的默认值只能跟在必填之后）。"""
    params = list(entry.get("params") or [])
    return ([param for param in params if param.get("required")] +
            [param for param in params if not param.get("required")])


def _camel(text):
    """一个声明的名字 -> 连着写的大驼峰：答案类的名字由它拼出来。"""
    return "".join(piece[:1].upper() + piece[1:] for piece in str(text).split("_") if piece)


def answer_class_name(operator_name, path=()):
    """一条答复的类名：根是 _XxxAnswer，path 每多一个键就再拼一段。"""
    return (ANSWER_CLASS_PREFIX + _camel(operator_name) + ANSWER_CLASS_SUFFIX +
            "".join(_camel(key) for key in path))


def _declared_fields(entry):
    """一条答复声明的那些键；shapeless 或者一格键都没有时是空。-> [field]"""
    cell = (entry or {}).get(api_doc.API_DOC_ANSWER_KEY) or {}
    if str(cell.get("shapeless") or ""):
        return []
    return list(cell.get("fields") or [])


def return_annotation(entry):
    """一条答复的返回注解：有可声明的键就是它的类，否则是没有可声明键的那个注解。"""
    name = str(entry.get("name") or "")
    return answer_class_name(name) if _declared_fields(entry) else ANSWER_OPEN_KEYS


def declared_annotation(param):
    """一个参数的注解：取值是文本的那个参数收成 Literal，可选的在后面接 None。"""
    annotation = api_doc.param_annotation(param)
    values = api_doc.declared_values(param)
    if values and annotation == PARAM_VALUES_AS_TEXT:
        annotation = LITERAL % VALUE_SEPARATOR.join(repr(value) for value in values)
    return annotation if param.get("required") else OPTIONAL % annotation


def _answer_field(operator_name, path, field, blocks):
    """一个键的注解：嵌套的键在这里先长出一个类，没有嵌套的按标量读那张表。"""
    kind = str(field.get("type") or "")
    inner = field.get("fields") or []
    if inner and kind in (ANSWER_OBJECT, ANSWER_LIST):
        nested = _answer_class(operator_name, path, inner, blocks)
        return nested if kind == ANSWER_OBJECT else LIST_OF % nested
    written = api_doc.API_DOC_ANSWER_TYPES.get(kind)
    if written is None:
        raise ValueError("the export reports the answer type %r of the key %s of %s and this renderer has no"
                         " Python annotation for it (it knows: %s)"
                         % (kind, path[-1], operator_name,
                            ", ".join(sorted(api_doc.API_DOC_ANSWER_TYPES))))
    return written


def _body_key(key):
    """类体里写得下的键：Python 的关键字与不是标识符的名字写不下，那个类改用 TypedDict 的函数写法。"""
    return str(key).isidentifier() and not keyword.iskeyword(str(key))


def _answer_class(operator_name, path, fields, blocks):
    """一棵字段树 -> 一个 TypedDict，里面的那些先写。-> 类名"""
    keys = []
    for field in fields:
        key = str(field.get("name") or "")
        annotation = _answer_field(operator_name, path + (key,), field, blocks)
        if field.get("optional"):
            annotation = NOT_REQUIRED % annotation
        keys.append((key, annotation))
    name = answer_class_name(operator_name, path)
    if all(_body_key(key) for key, _text in keys):
        blocks.append([CLASS_HEAD % name] + [CLASS_KEY % pair for pair in keys])
    else:
        blocks.append([FUNCTIONAL_HEAD % (name, repr(name))] +
                      [FUNCTIONAL_KEY % (repr(key), annotation) for key, annotation in keys] +
                      [FUNCTIONAL_CLOSE])
    return name


def answer_blocks(entry):
    """一条算子的答复要声明的那些类，先内后外：用它那一行在它们后面。-> [[行]]"""
    fields = _declared_fields(entry)
    if not fields:
        return []
    blocks = []
    _answer_class(str(entry.get("name") or ""), (), fields, blocks)
    return blocks


def operator_declaration(entry):
    """一条算子在 stub 里那一行：名字、按声明顺序的参数与它们的 Python 类型、答复那个类。"""
    parts = []
    for param in _param_order(entry):
        parts.append("%s: %s%s" % (str(param.get("name") or ""), declared_annotation(param),
                                   "" if param.get("required") else DEFAULT))
    return "%s%s(%s) -> %s: ..." % (DEF_PREFIX, str(entry.get("name") or ""), ", ".join(parts),
                                    return_annotation(entry))


def visible_names(payload):
    return sorted(str(entry.get("name") or "") for entry in api_doc.visible_operators(payload))


def ops_stub_text(payload):
    blocks = [list(STUB_HEAD)]
    for entry in api_doc.visible_operators(payload):
        blocks += answer_blocks(entry)
        blocks.append([operator_declaration(entry)])
    return BLOCK_SEPARATOR.join("\n".join(block) for block in blocks) + "\n"


def stub_names(text):
    """stub 声明的每个函数名，按出现顺序。-> [名字]"""
    names = []
    for line in str(text).splitlines():
        if not line.startswith(DEF_PREFIX):
            continue
        names.append(line[len(DEF_PREFIX):].split("(", 1)[0].strip())
    return names


def ops_stub_problems(payload, text):
    """stub 的名字集合与导出的可见名对账，逐行核对签名。-> [问题]"""
    problems = []
    wanted = visible_names(payload)
    got = stub_names(text)
    for name in sorted(set(wanted) - set(got)):
        problems.append("%s declares no function for %s, which the export reports visible"
                        % (OPS_STUB_PATH, name))
    for name in sorted(set(got) - set(wanted)):
        problems.append("%s declares %s and the export does not report it visible" % (OPS_STUB_PATH, name))
    if problems:
        return problems
    by_name = {str(entry.get("name") or ""): entry for entry in api_doc.visible_operators(payload)}
    for line in str(text).splitlines():
        if not line.startswith(DEF_PREFIX):
            continue
        name = line[len(DEF_PREFIX):].split("(", 1)[0].strip()
        expected = operator_declaration(by_name[name])
        if line != expected:
            problems.append("%s declares %r and the same declaration renders as %r"
                            % (OPS_STUB_PATH, line, expected))
    return problems


def _annotation(node):
    """一条注解 -> (kind, 里层) 或 ("name", 名字)；别的形状是 None。None 那个关键字是个常量节点。"""
    if isinstance(node, ast.Name):
        return (ANNOTATION_NAME, node.id)
    if isinstance(node, ast.Constant) and node.value is None:
        return (ANNOTATION_NAME, "None")
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
        inner = _annotation(node.slice)
        return None if inner is None else (node.value.id, inner)
    return None


def _annotation_text(node):
    if node is None:
        return "(not a type)"
    if node[0] == ANNOTATION_NAME:
        return node[1]
    return "%s[%s]" % (node[0], _annotation_text(node[1]))


def stub_classes(tree):
    """那棵语法树里声明的 TypedDict -> {类名: {键: 注解}}；类体与函数两种写法都认。"""
    classes = {}
    for node in tree.body:
        found = _declared_class(node)
        if found is not None:
            classes[found[0]] = found[1]
    return classes


def _is_typed_dict_class(node):
    return any(isinstance(base, ast.Name) and base.id == CLASS_BASE for base in node.bases)


def _is_typed_dict_call(node):
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == CLASS_BASE
            and len(node.args) == 2 and isinstance(node.args[0], ast.Constant))


def _declared_class(node):
    """一条语句声明的一个 TypedDict -> (类名, {键: 注解})；不是就是 None。"""
    if isinstance(node, ast.ClassDef) and _is_typed_dict_class(node):
        keys = {}
        for item in node.body:
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                keys[item.target.id] = _annotation(item.annotation)
        return (node.name, keys)
    if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
            and _is_typed_dict_call(node.value) and isinstance(node.value.args[1], ast.Dict)):
        keys = {}
        for key, value in zip(node.value.args[1].keys, node.value.args[1].values):
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                keys[key.value] = _annotation(value)
        return (node.targets[0].id, keys)
    return None


def answer_class_names(text):
    """stub 声明的每个 TypedDict 类名，按文件顺序。-> [名字]"""
    try:
        return list(stub_classes(ast.parse(str(text))))
    except SyntaxError:
        return []


def stub_returns(tree):
    """那棵语法树里每个函数的返回注解 -> {函数名: 注解}。"""
    returns = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.returns is not None:
            returns[node.name] = _annotation(node.returns)
    return returns


def _key_problems(class_name, fields, classes, seen):
    """一个类对上导出的一棵字段树：键一个不多一个不少，每个键的类型也跟上。-> [问题]"""
    seen.add(class_name)
    keys = classes[class_name]
    wanted = [str(field.get("name") or "") for field in fields]
    problems = ["%s declares the key %s of %s and the export declares no such key in that answer"
                % (OPS_STUB_PATH, key, class_name) for key in sorted(keys) if key not in wanted]
    problems += ["%s %s declares no key %s, and the export declares one"
                 % (OPS_STUB_PATH, class_name, key) for key in wanted if key not in keys]
    for field in fields:
        key = str(field.get("name") or "")
        if key in keys:
            problems += _type_problems("%s.%s" % (class_name, key), field, keys[key], classes, seen)
    return problems


def _type_problems(where, field, node, classes, seen):
    """一个键的注解对上导出那一格：可选的那层包着它，嵌套的跟进去。-> [问题]"""
    kind = str(field.get("type") or "")
    inner = field.get("fields") or []
    optional = bool(field.get("optional"))
    if node is None:
        return ["%s annotates %s with something that is not a type" % (OPS_STUB_PATH, where)]
    wrapped = node[0] == ANNOTATION_NOT_REQUIRED
    if wrapped != optional:
        return ["%s spells %s as %s and the export calls that key %s"
                % (OPS_STUB_PATH, where, "an optional key" if wrapped else "a required key",
                   "optional" if optional else "required")]
    if wrapped:
        node = node[1]
    nested = None
    if inner and kind == ANSWER_OBJECT:
        nested = node[1] if node[0] == ANNOTATION_NAME else None
    elif inner and kind == ANSWER_LIST:
        element = node[1] if node[0] == ANNOTATION_LIST else None
        nested = element[1] if element is not None and element[0] == ANNOTATION_NAME else None
    if nested is not None or (inner and kind in (ANSWER_OBJECT, ANSWER_LIST)):
        if nested not in classes:
            return ["%s annotates %s as %s and the export declares keys inside it: that has to be one of the"
                    " TypedDict classes this file declares"
                    % (OPS_STUB_PATH, where, _annotation_text(node))]
        return _key_problems(nested, inner, classes, seen)
    written = api_doc.API_DOC_ANSWER_TYPES.get(kind)
    if written is None:
        return ["%s: the export reports the answer type %r of %s and this criterion has no annotation for it"
                % (OPS_STUB_PATH, kind, where)]
    if node != (ANNOTATION_NAME, written):
        return ["%s annotates %s as %s and the export says %s"
                % (OPS_STUB_PATH, where, _annotation_text(node), written)]
    return []


def ops_stub_shape_problems(payload, text):
    """stub 的每条返回注解都是本文件里的一个 TypedDict，键与导出那棵答复树逐个对上。-> [问题]"""
    try:
        tree = ast.parse(str(text))
    except SyntaxError as exc:
        return ["%s does not parse as Python: %s" % (OPS_STUB_PATH, exc)]
    classes = stub_classes(tree)
    returns = stub_returns(tree)
    problems = []
    seen = set()
    for entry in api_doc.visible_operators(payload):
        name = str(entry.get("name") or "")
        fields = _declared_fields(entry)
        if not fields:
            continue
        node = returns.get(name)
        answer = node[1] if node is not None and node[0] == ANNOTATION_NAME else None
        if answer not in classes:
            problems.append("%s returns %s from %s, which is not one of the TypedDict classes this file declares,"
                            " and the export declares %d key(s) for that answer"
                            % (OPS_STUB_PATH, _annotation_text(node), name, len(fields)))
            continue
        problems += _key_problems(answer, fields, classes, seen)
    for name in sorted(set(classes) - seen):
        problems.append("%s declares the TypedDict class %s and no visible answer is that shape"
                        % (OPS_STUB_PATH, name))
    return problems
