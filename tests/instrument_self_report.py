#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""器械自报行的唯一读者：把器械 stdout 解析成结构（行、模块表、声明、算子、参数）。

行形是固定的，一行一件事实：

    INSTRUMENT version=<n> lines=<这一次一共打了几行> cells=2
    PROBLEM <一句话>
    MODULE name=<模块> declarations=<这一份清单有几条声明> cells=2
    DECLARATION name=<算子> module=<模块> cells=2
    OPERATOR name=<算子> visibility=<visible|internal>
             readonly=<0|1> params=<n> cells=4
    PARAM name=<参数> operator=<算子> required=<0|1> type=<参数类型> cells=4
    SESSIONCHECK name=<这一条自检> ok=<0|1> cells=2
    SESSIONCELL name=<会话状态那一格的格名> when=<Always|...> cells=2
    SESSIONDECL name=<会话动作> kind=<Action|NamedReading|Count>
             face=<算子名|-> visibility=<visible|internal>
             params=<n> impl=<n> cells=6
    BEAT name=<这一段的名字> advanced=<0|1> fk=<n> write_backs=<n> after_physics=<n> same_frame=<0|1>
         edit_unchanged=<0|1> on_cursor=<0|1> pose=<摘要> cells=9
    KEEP name=<测点> frames=<n> beats=<n> runtime_builds=<n> sampler_builds=<n> fk=<n>
         fk_per_model=<逐模型逗号表> write_backs=<n>
         after_physics=<n> pose_serial=<n> skin_count=<n> skinned_vertices=<n> skin_containers=<n>
         bone_matrix_rows=<n> bone_matrix_bytes=<n> morph_weight_bytes=<n> streams=<n> batch=<摘要> cells=18
    RERUN name=<这一段的名字> reason=<世界重建的理由> rewinds=<n> beats=<n> world_frame=<n>
          host_bodies=<n> cells=6
    DOOR scene=<场景> listener=<第几个监听者> calls=<n> deepest=<n> ran=<n> refused=<n> unknown=<n>
         scope_closed=<n> scope_calls=<n> scope_wrote=<0|1> implementations=<n> status=<判词>
         refusal_agrees=<0|1> depth_after=<n> recovered=<0|1>
         generation_before=<n> generation_after=<n> cells=18
    PICTURE scenario=<这一段的名字> step=<第几步> assemblies=<这一次调用装了几次>
         site_width=<这次调用带进来的那一对像素的宽> site_height=<高>
         width=<交出去的那一张的宽> height=<高> ok=<0|1> file=<产品写下的那个文件名|->
         cells=9
    READERS scenario=<这一段的名字> assemblies=<整个调用装了几次>
         site_width=<宽> site_height=<高> width=<第一个读者拿到的那一张的宽> height=<高>
         same=<两个读者拿到的是不是同一张> cells=7
    PROJECT name=<这一段的名字> generation_before=<门在调用两头读到的代次> generation_after=<同一个号>
            session_before=<器械在调用前后直接读到的代次> session_after=<同一个号>
            project_after=<调用之后项目那一格|-> status=<判词> cells=7
    VIEW name=<测点> frame=<游标> cache=<这一帧答不答得了|hit/miss/off/-> view=<视图身份>
         frame_key=<视图那把帧键> picture=<画面键> hits=<命中> misses=<失准> invalidations=<失效> cells=9

每一行以 cells= 收尾，数的是它前面的格；PROBLEM 是唯一没有格的行，它那件事实就是一整句。
一条行要么整份认得、要么整份拒绝：版本不是本读者读的那一版、格数与格对不上、多一格少一格，
都当场抛 AssertionError 并点名那一行（期望什么 / 拿到什么）。判据只 import 这一份，不另写正则。
"""
import os
import subprocess
import tempfile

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
TAG_DOOR = "DOOR"
TAG_PICTURE = "PICTURE"
TAG_READERS = "READERS"
TAG_PROJECT = "PROJECT"
TAG_VIEW = "VIEW"
TAG_VECTOR = "VECTOR"
TAG_KEYMAP = "KEYMAP"
TAG_KEYNEAR = "KEYNEAR"
TAG_KEYWALK = "KEYWALK"
TAG_BONEKEY = "BONEKEY"
TAG_KEYEDGE = "KEYEDGE"
TAG_VALUEDOOR = "VALUEDOOR"
TAG_CTRLDROP = "CTRLDROP"

VISIBILITY_TOKENS = ("visible", "internal")
WHEN_TOKENS = ("Always", "WhenEvidenceIsNamed", "WhenAppearanceIsNamed",
              "WhenDigestIsNamed", "WhenTheDigestIsAboutAFrame", "WhenTheIkGraphIsNamed",
              "WhenTheControllerValueIsNamed", "WhenTheCurrentModelIsNamed",
              "WhenModelUsageIsNamed")
KIND_TOKENS = ("Action", "NamedReading", "Count")
COUNT_CELLS = ("version", "lines", "declarations", "params", "impl", "fk", "write_backs",
               "after_physics", "frames", "beats", "runtime_builds", "sampler_builds", "pose_serial",
               "skin_count", "skinned_vertices", "skin_containers", "streams",
               "bone_matrix_rows", "bone_matrix_bytes", "morph_weight_bytes",
               "rewinds", "world_frame", "host_bodies",
               "listener", "calls", "deepest", "ran", "refused", "unknown", "scope_closed", "scope_calls",
               "implementations", "depth_after", "generation_before", "generation_after", "gestures",
               "step", "assemblies", "site_width", "site_height", "width", "height",
               "hits", "misses", "invalidations",
               "session_before", "session_after",
               "size", "mismatches", "rehashed", "old_mismatches",
               "keys", "hashed", "copied", "made", "removed", "probes", "order_mismatches", "near_mismatches",
              "tracks", "at_records", "bone_tracks", "had_track", "has_track", "keys_before")
FLAG_CELLS = ("readonly", "required", "ok",
              "advanced", "same_frame", "edit_unchanged", "on_cursor",
              "watch_is_the_picture", "scope_wrote", "scope_one_call", "scope_writing_half", "refusal_agrees",
              "recovered", "same", "unchanged")
ONE_OF_CELLS = {"visibility": VISIBILITY_TOKENS, "when": WHEN_TOKENS, "kind": KIND_TOKENS}
ROW_CELLS = {
    TAG_INSTRUMENT: ("version", "lines"),
    TAG_MODULE: ("name", "declarations"),
    TAG_DECLARATION: ("name", "module"),
    TAG_OPERATOR: ("name", "visibility", "readonly", "params"),
    TAG_PARAM: ("name", "operator", "required", "type"),
    TAG_SESSIONCHECK: ("name", "ok"),
    TAG_SESSIONCELL: ("name", "when"),
    TAG_SESSIONDECL: ("name", "kind", "face", "visibility", "params", "impl"),
    TAG_BEAT: ("name", "advanced", "fk", "write_backs", "after_physics", "same_frame",
              "edit_unchanged", "on_cursor", "pose"),
    TAG_KEEP: ("name", "frames", "beats", "runtime_builds", "sampler_builds", "fk", "fk_per_model", "write_backs",
               "after_physics", "pose_serial", "skin_count", "skinned_vertices", "skin_containers",
               "bone_matrix_rows", "bone_matrix_bytes", "morph_weight_bytes", "streams", "batch",
               "drag_root_channel_x", "watch_channel_x", "watch_picture_x", "watch_is_the_picture",
               "watch_from_root"),
    TAG_RERUN: ("name", "reason", "rewinds", "beats", "world_frame", "host_bodies"),
    TAG_DOOR: ("scene", "listener", "calls", "deepest", "ran", "refused", "unknown", "scope_closed",
               "scope_calls", "scope_wrote", "scope_one_call", "scope_writing_half", "implementations",
               "status", "refusal_agrees", "depth_after", "recovered", "generation_before",
               "generation_after", "gestures"),
    TAG_PICTURE: ("scenario", "step", "assemblies", "site_width", "site_height", "width", "height", "ok", "file"),
    TAG_READERS: ("scenario", "assemblies", "site_width", "site_height", "width", "height", "same"),
    TAG_PROJECT: ("name", "generation_before", "generation_after", "session_before", "session_after",
                  "project_after", "status"),
    TAG_VIEW: ("name", "frame", "cache", "view", "frame_key", "picture", "hits", "misses", "invalidations"),
    TAG_VECTOR: ("case", "size", "identity", "mismatches", "rehashed", "old_identity", "old_mismatches",
                 "other_identity"),
    TAG_KEYMAP: ("case", "keys", "identity", "hashed", "copied", "made", "mismatches", "removed",
                 "other_identity"),
    TAG_KEYNEAR: ("case", "frame", "before", "after", "first", "before_value", "after_value", "first_value",
                  "mismatches"),
    TAG_KEYWALK: ("case", "keys", "order_mismatches", "probes", "near_mismatches"),
    TAG_BONEKEY: ("case", "identity", "old_identity", "again_identity", "unchanged", "removed", "tracks", "keys",
                  "at_records", "key_frames", "problem"),
    TAG_KEYEDGE: ("case", "first", "last", "mismatches"),
    TAG_VALUEDOOR: ("case", "mismatches", "identity", "again_identity"),
    TAG_CTRLDROP: ("case", "identity", "old_identity", "again_identity", "unchanged", "tracks", "bone_tracks",
                   "names", "had_track", "has_track", "keys_before", "problem"),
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


def cell_value(line, key, tag, text):
    if key in COUNT_CELLS:
        return _counted(line, tag, text)
    if key in FLAG_CELLS:
        return _flagged(line, tag, text)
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
    #   先数一数到了几行，再逐行认标签：少了一截的读数要说"它少了一截"，不许说成"有一行标签不认识"
    if len(lines) - 1 != head["lines"]:
        raise AssertionError("this run's reading came up short: the %s line says lines=%d and %d line(s)"
                             " followed it" % (TAG_INSTRUMENT, head["lines"], len(lines) - 1))
    body = [row_of(line) for line in lines[1:]]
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

    def doors(self):
        return self.rows(TAG_DOOR)

    def pictures(self):
        return self.rows(TAG_PICTURE)

    def readers(self):
        return self.rows(TAG_READERS)

    def projects(self):
        return self.rows(TAG_PROJECT)

    def views(self):
        return self.rows(TAG_VIEW)

    def vectors(self):
        return self.rows(TAG_VECTOR)

    def keymaps(self):
        return self.rows(TAG_KEYMAP)

    def keynears(self):
        return self.rows(TAG_KEYNEAR)

    def keywalks(self):
        return self.rows(TAG_KEYWALK)

    def bonekeys(self):
        return self.rows(TAG_BONEKEY)

    def keyedges(self):
        return self.rows(TAG_KEYEDGE)

    def valuedoors(self):
        return self.rows(TAG_VALUEDOOR)

    def ctrldrops(self):
        return self.rows(TAG_CTRLDROP)

    def params(self, operator=None):
        rows = self.rows(TAG_PARAM)
        if operator is None:
            return rows
        return [row for row in rows if row["operator"] == operator]


def capture(argv, cwd=None, env=None):
    """跑一次程序，把两路输出收进临时文件再读回来 -> (returncode, stdout, stderr)。

    不接管道：机器忙的时候管道的一次写可能只落一半而进程照样以 0 退出，读回来的那份自报就少一截
    （少到一个标签只剩前九个字符）。文件收得下整份，于是读到的就是它写下的那一份。
    """
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.run(argv, stdout=out, stderr=err, cwd=cwd, env=env)
        out.seek(0)
        err.seek(0)
        return (proc.returncode,
                out.read().decode("utf-8", "replace"),
                err.read().decode("utf-8", "replace"))


def read(exe, cwd=None, args=(), env=None, hint=""):
    """跑一次器械，把它的 stdout 解析成 Reading（器械没建出来就是红：没有读数可判）。

    args 是给那几个要参数才有读数的器械的；env 是给链接了 Qt 的器械用的（它们要 <Qt>/bin 在 PATH 上）；
    hint 是"怎么把它建出来"那一句。
    """
    if not os.path.isfile(exe):
        raise AssertionError("%s was not built: there is no instrument to read%s"
                             % (exe, (" (" + hint + ")") if hint else ""))
    returncode, stdout, stderr = capture([exe] + list(args), cwd=cwd, env=env)
    reading = parse(stdout)
    reading.returncode = returncode
    reading.stderr = stderr
    return reading
