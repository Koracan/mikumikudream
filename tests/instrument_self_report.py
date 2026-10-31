#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""器械自报行的唯一读者：把器械 stdout 解析成结构（行、模块表、声明、算子、参数、入口表）。

行形是固定的，一行一件事实：

    INSTRUMENT version=<n> lines=<这一次一共打了几行> cells=2
    PROBLEM <一句话>
    MODULE name=<模块> declarations=<这一份清单有几条声明> cells=2
    DECLARATION name=<算子> module=<模块> ways=<execute[,invoke]|none> cells=3
    OPERATOR name=<算子> ways=<...> context=<n> visibility=<visible|internal>
             writes_edit_data=<0|1> answer_carries_data=<0|1> params=<n> cells=7
    PARAM name=<参数> operator=<算子> required=<0|1> type=<参数类型> cells=4
    SESSIONCHECK name=<这一条自检> ok=<0|1> cells=2
    SESSIONCELL name=<会话状态那一格的格名> when=<Always|...> cells=2
    SESSIONDECL name=<会话动作> kind=<Action|NamedReading|Count>
             context=<None|Session> creates=<0|1> face=<算子名|-> visibility=<visible|internal>
             params=<n> impl=<n> cells=8
    BEAT name=<这一段的名字> advanced=<0|1> fk=<n> write_backs=<n> after_physics=<n> same_frame=<0|1>
         edit_unchanged=<0|1> on_cursor=<0|1> pose=<摘要> cells=9
    KEEP name=<测点> frames=<n> beats=<n> runtime_builds=<n> sampler_builds=<n> fk=<n>
         fk_per_model=<逐模型逗号表> write_backs=<n>
         after_physics=<n> pose_serial=<n> skin_count=<n> skinned_vertices=<n> skin_containers=<n>
         bone_matrix_rows=<n> bone_matrix_bytes=<n> morph_weight_bytes=<n> streams=<n> batch=<摘要> cells=18
    RERUN name=<这一段的名字> reason=<世界重建的理由> rewinds=<n> beats=<n> world_frame=<n>
          host_bodies=<n> cells=6

每一行以 cells= 收尾，数的是它前面的格；PROBLEM 是唯一没有格的行，它那件事实就是一整句。
一条行要么整份认得、要么整份拒绝：版本不是本读者读的那一版、格数与格对不上、多一格少一格，
都当场抛 AssertionError 并点名那一行（期望什么 / 拿到什么）。判据只 import 这一份，不另写正则。
"""
import os
import subprocess

LINE_VERSION = 1

TAG_INSTRUMENT = "INSTRUMENT"
TAG_PROBLEM = "PROBLEM"
TAG_MODULE = "MODULE"
TAG_DECLARATION = "DECLARATION"
TAG_OPERATOR = "OPERATOR"
TAG_PARAM = "PARAM"
TAG_SESSIONCHECK = "SESSIONCHECK"
TAG_SESSIONCELL = "SESSIONCELL"
TAG_SESSIONDECL = "SESSIONDECL"
TAG_BEAT = "BEAT"
TAG_KEEP = "KEEP"
TAG_RERUN = "RERUN"
TAG_ENTRY = "ENTRY"
TAG_ENTRY_PARAM = "ENTRY_PARAM"

WAY_TOKENS = ("execute", "invoke")
VISIBILITY_TOKENS = ("visible", "internal")
WHEN_TOKENS = ("Always", "WithTheSession", "WhenEvidenceIsNamed", "WhenAppearanceIsNamed",
              "WhenDigestIsNamed", "WhenTheDigestIsAboutAFrame", "WhenTheIkGraphIsNamed",
              "WhenTheControllerValueIsNamed", "WhenTheCurrentModelIsNamed",
              "WhenModelUsageIsNamed")
KIND_TOKENS = ("Action", "NamedReading", "Count")
CONTEXT_TOKENS = ("None", "Session")
COUNT_CELLS = ("version", "lines", "declarations", "context", "params", "impl", "fk", "write_backs",
               "after_physics", "frames", "beats", "runtime_builds", "sampler_builds", "pose_serial",
               "skin_count", "skinned_vertices", "skin_containers", "streams",
               "bone_matrix_rows", "bone_matrix_bytes", "morph_weight_bytes",
               "rewinds", "world_frame", "host_bodies")
FLAG_CELLS = ("writes_edit_data", "answer_carries_data", "required", "ok", "creates",
              "takes_value", "repeatable", "advanced", "same_frame", "edit_unchanged", "on_cursor",
              "watch_is_the_picture")
WAYS_CELLS = ("ways",)
ONE_OF_CELLS = {"visibility": VISIBILITY_TOKENS, "when": WHEN_TOKENS, "kind": KIND_TOKENS}
#  context 这一格在 OPERATOR 行上是数、在 SESSIONDECL 行上是闭集里的一个词：按行分开读
ONE_OF_BY_TAG = {(TAG_SESSIONDECL, "context"): CONTEXT_TOKENS}

ROW_CELLS = {
    TAG_INSTRUMENT: ("version", "lines"),
    TAG_MODULE: ("name", "declarations"),
    TAG_DECLARATION: ("name", "module", "ways"),
    TAG_OPERATOR: ("name", "ways", "context", "visibility", "writes_edit_data",
                   "answer_carries_data", "params"),
    TAG_PARAM: ("name", "operator", "required", "type"),
    TAG_SESSIONCHECK: ("name", "ok"),
    TAG_SESSIONCELL: ("name", "when"),
    TAG_SESSIONDECL: ("name", "kind", "context", "creates", "face", "visibility", "params", "impl"),
    TAG_BEAT: ("name", "advanced", "fk", "write_backs", "after_physics", "same_frame",
              "edit_unchanged", "on_cursor", "pose"),
    TAG_KEEP: ("name", "frames", "beats", "runtime_builds", "sampler_builds", "fk", "fk_per_model", "write_backs",
               "after_physics", "pose_serial", "skin_count", "skinned_vertices", "skin_containers",
               "bone_matrix_rows", "bone_matrix_bytes", "morph_weight_bytes", "streams", "batch",
               "drag_root_channel_x", "watch_channel_x", "watch_picture_x", "watch_is_the_picture",
               "watch_from_root"),
    TAG_RERUN: ("name", "reason", "rewinds", "beats", "world_frame", "host_bodies"),
    TAG_ENTRY: ("name", "visibility", "params"),
    TAG_ENTRY_PARAM: ("name", "entry", "required", "takes_value", "repeatable"),
}


def _counted(line, tag, value):
    if not value.isdigit():
        raise AssertionError("a %s line carries %r where this reader reads a whole number: %r"
                             % (tag, value, line))
    return int(value)


def _flagged(line, tag, value):
    if value not in ("0", "1"):
        raise AssertionError("a %s line carries %r where this reader reads 0 or 1: %r" % (tag, value, line))
    return int(value)


def _ways(line, tag, value):
    if value == "none":
        return frozenset()
    tokens = value.split(",")
    for token in tokens:
        if token not in WAY_TOKENS:
            raise AssertionError("a %s line carries the way %r, this reader reads %s (or none): %r"
                                 % (tag, token, "/".join(WAY_TOKENS), line))
    if tokens != [token for token in WAY_TOKENS if token in tokens]:
        raise AssertionError("a %s line carries the ways %r, the fixed order is %s: %r"
                             % (tag, tokens, " then ".join(WAY_TOKENS), line))
    return frozenset(tokens)


def cell_value(line, key, tag, text):
    if (tag, key) in ONE_OF_BY_TAG:
        allowed = ONE_OF_BY_TAG[(tag, key)]
        if text not in allowed:
            raise AssertionError("a %s line carries %r where this reader reads %s: %r"
                                 % (tag, text, "/".join(allowed), line))
        return text
    if key in COUNT_CELLS:
        return _counted(line, tag, text)
    if key in FLAG_CELLS:
        return _flagged(line, tag, text)
    if key in WAYS_CELLS:
        return _ways(line, tag, text)
    if key in ONE_OF_CELLS:
        if text not in ONE_OF_CELLS[key]:
            raise AssertionError("a %s line carries %r where this reader reads %s: %r"
                                 % (tag, text, "/".join(ONE_OF_CELLS[key]), line))
        return text
    return text


def row_of(line):
    """把一行拆成 {tag, <格>: 值}，顺手判它的形状（格数、顺序、每一格的取值形态）。"""
    tag, _, rest = line.strip().partition(" ")
    if tag == TAG_PROBLEM:
        text = rest.strip()
        if not text:
            raise AssertionError("a %s line carries no sentence at all: %r" % (tag, line))
        return {"tag": tag, "line": line, "text": text}
    if tag not in ROW_CELLS:
        raise AssertionError("this reader reads the tags %s and this line starts with %r: %r"
                             % (", ".join(sorted(ROW_CELLS) + [TAG_PROBLEM]), tag, line))
    wanted = ROW_CELLS[tag]
    pairs = []
    for token in rest.split():
        key, sep, value = token.partition("=")
        if not sep or not key or not value:
            raise AssertionError("a %s line carries the token %r, which is not key=value: %r"
                                 % (tag, token, line))
        pairs.append((key, value))
    if not pairs or pairs[-1][0] != "cells":
        raise AssertionError("a %s line does not end in cells=<n> (the last cell is %r): %r"
                             % (tag, pairs[-1][0] if pairs else None, line))
    counted = _counted(line, tag, pairs[-1][1])
    cells = pairs[:-1]
    if counted != len(cells):
        raise AssertionError("a %s line says cells=%d and carries %d cell(s) before it: %r"
                             % (tag, counted, len(cells), line))
    if tuple(key for key, _value in cells) != wanted:
        raise AssertionError("a %s line carries the cells %s, this reader reads %s: %r"
                             % (tag, [key for key, _value in cells], list(wanted), line))
    row = {"tag": tag, "line": line}
    for key, value in cells:
        row[key] = cell_value(line, key, tag, value)
    return row


def parse(text):
    """一份 stdout 进来，一份 Reading 出去；短了一截或换了版本都在这里红。"""
    lines = [line for line in (text or "").splitlines() if line.strip()]
    if not lines:
        raise AssertionError("the instrument printed nothing at all: this run has no reading to judge")
    head = row_of(lines[0])
    if head["tag"] != TAG_INSTRUMENT:
        raise AssertionError("the first line of the reading is not the %s line but %r: %r"
                             % (TAG_INSTRUMENT, head["tag"], lines[0]))
    if head["version"] != LINE_VERSION:
        raise AssertionError("this reader reads version %d of these lines and the instrument printed"
                             " version %r (%r)" % (LINE_VERSION, head["version"], lines[0]))
    body = [row_of(line) for line in lines[1:]]
    if len(body) != head["lines"]:
        raise AssertionError("this run's reading came up short: the %s line says lines=%d and %d line(s)"
                             " followed it" % (TAG_INSTRUMENT, head["lines"], len(body)))
    reading = Reading(text)
    reading.version = head["version"]
    reading.rows_all = body
    reading.problems = [row["text"] for row in reading.rows(TAG_PROBLEM)]
    return reading


class Reading(object):
    """一份器械读数：PROBLEM 行是它报的问题，其余按 tag 取。"""

    def __init__(self, text, returncode=0, stderr=""):
        self.text = text or ""
        self.stderr = stderr or ""
        self.returncode = returncode
        self.version = None
        self.rows_all = []
        self.problems = []

    @property
    def all_text(self):
        return self.text + self.stderr

    def rows(self, tag):
        return [row for row in self.rows_all if row["tag"] == tag]

    def modules(self):
        return self.rows(TAG_MODULE)

    def declarations(self):
        return self.rows(TAG_DECLARATION)

    def operators(self):
        return self.rows(TAG_OPERATOR)

    def session_checks(self):
        return self.rows(TAG_SESSIONCHECK)

    def session_cells(self):
        return self.rows(TAG_SESSIONCELL)

    def session_decls(self):
        return self.rows(TAG_SESSIONDECL)

    def beats(self):
        return self.rows(TAG_BEAT)

    def keeps(self):
        return self.rows(TAG_KEEP)

    def reruns(self):
        return self.rows(TAG_RERUN)

    def entries(self):
        return self.rows(TAG_ENTRY)

    def entry_params(self, entry=None):
        rows = self.rows(TAG_ENTRY_PARAM)
        if entry is None:
            return rows
        return [row for row in rows if row["entry"] == entry]

    def params(self, operator=None):
        rows = self.rows(TAG_PARAM)
        if operator is None:
            return rows
        return [row for row in rows if row["operator"] == operator]


def read(exe, cwd=None, args=(), env=None, hint=""):
    """跑一次器械，把它的 stdout 解析成 Reading（器械没建出来就是红：没有读数可判）。

    args 是给那几个要参数才有读数的器械的；env 是给链接了 Qt 的器械用的（它们要 <Qt>/bin 在 PATH 上）；
    hint 是"怎么把它建出来"那一句。
    """
    if not os.path.isfile(exe):
        raise AssertionError("%s was not built: there is no instrument to read%s"
                             % (exe, (" (" + hint + ")") if hint else ""))
    proc = subprocess.run([exe] + list(args), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd, env=env)
    reading = parse(proc.stdout)
    reading.returncode = proc.returncode
    reading.stderr = proc.stderr or ""
    return reading
