#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""包内 README 与**那个二进制自己**报的菜单逐字一致（逐一种语言）。

那一节的显示文本是打包时从包内那个程序自己报的 app_actions() 渲染出来的，这里再与**同一份**报告
双向对账（少一条 / 多一条 / 顺序不对 / 哪一条没人话，都红并点名）；顺带判"逐语言的范围"：每一句
都必须来自包内那份目录里**那一种**语言的列。

为什么单独一份：这一族读的是**包里的文本**与同一个二进制自报的清单，不跑窗口、不看会话读数，与
"真的跑一遍"的那几族是两种判法。

这一份里的名字由 tools/check_portable.py（**唯一入口**）转发出去：判据与打包入口读的是
`check_portable` 这个名字下面的名字，不是文件 —— 所以「随包判据只有一份入口」这条性质在。
"""
import io
import os

import portable_common as common

from check_portable_window import (WINDOW_PATH_TIMEOUT, packaged_actions)


def package_catalog(root):
    """包内那份界面文案目录的路径：README 的标题与每一句都从**包里这一份**取（窗口读的是同一个文件）。"""
    return os.path.join(os.path.abspath(root), common.I18N_CATALOG_REL.replace("/", os.sep))


def catalog_row(root, key, language):
    """包内那份目录里的一句。-> (那一句 或 None, [失败行])

    目录不在 / 读不成形 ⇒ 红并点名（默认参数 path=None 指的是仓库那一份，包内这一份必须显式点名）。
    """
    try:
        return common.catalog_text(key, language, package_catalog(root)), []
    except ValueError as exc:
        return None, ["[FAIL] %s" % exc]


def check_readme_walkthrough(root, language, actions=None, timeout=WINDOW_PATH_TIMEOUT):
    """包内 README 的"怎么用"那一节 vs 菜单（**同一份来源**），**逐一种语言**判。

    那一节的**显示文本**是打包时从**包内那个二进制自己**用**点名的那种语言**报的 app_actions()
    渲染出来的（见 tools/pack_portable.py 的 assemble），这里再把它与**同一个**报告**双向**对账：
    少一条、多一条、顺序不对、哪一条没人话，都红并点名是哪一项（手抄两份的话，第一条和第二条永远
    对不上而没人发现）。

    票 02 起那一节的标题是按语言从目录取的一句，所以判据也从**包内那份目录**取同一个标题来定位
    （那一节本身没有变：判的还是"文档里印的名字 == 菜单里印的名字"）。

    actions=None ⇒ 自己用这一种语言跑一次探针把那张表拿回来（**反证**与独立调用走这条路）。
    -> (rc, [行])
    """
    lines = []
    readme_name = common.readme_name(language)
    readme = os.path.join(os.path.abspath(root), readme_name)
    if not os.path.isfile(readme):
        return 2, ["[FAIL] the package has no %s (the one for language %s) -- it is the copy **aimed at users**"
                   "(how to install a model and a motion after a double click)" % (readme_name, language)]
    try:
        with io.open(readme, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError as exc:
        return 2, ["[FAIL] %s is unreadable: %s" % (readme, exc)]
    heading, problems = catalog_row(root, common.WALKTHROUGH_HEADING_KEY, language)
    lines += problems
    if problems:
        return 2, lines
    if heading is None:
        return 2, lines + ["[FAIL] the catalog inside the package has no %s row for %s: that copy of the README was rendered "
                           "from a catalog that cannot say what that section is called"
                           % (common.WALKTHROUGH_HEADING_KEY, language)]
    if actions is None:
        actions, more = packaged_actions(root, language, timeout=timeout)
        lines += more
        if not actions:
            return 2, lines
    bullets = common.readme_walkthrough(text, heading)
    if bullets is None:
        return 2, lines + ["[FAIL] %s has no such section (heading: %s) -- how to install a model and a motion after a double click "
                           "lives in it, and without it the user can only guess"
                           % (readme_name, heading)]
    got = [label for label, _note in bullets]
    want = [action["label"] for action in actions]
    for label in want:
        if label not in got:
            lines.append("[FAIL] that README section does not have this entry: %s (the menu has it -- the user can click it, the document does not say it)"
                         % label)
    for label in got:
        if label not in want:
            lines.append("[FAIL] that README section lists this entry: %s, yet the menu does **not** have it (the document says it, "
                         "the user cannot click it)" % label)
    for index, (left, right) in enumerate(zip(want, got)):
        if left != right:
            lines.append("[FAIL] the order of that README section disagrees with the menu: README entry %d is %r, "
                         "in the menu it is %r" % (index + 1, right, left))
            break
    for label, note in bullets:
        if not note:
            lines.append("[FAIL] the entry %r in that README section has not a single line of explanation (only a name, no how to use it)"
                         % label)
    if lines:
        return 2, lines
    lines.append("[OK] the section of %s (language %s) is **verbatim identical** to the menu: %d entries (the order matches too; both sides come from the"
                 "binary app_actions() reported by the binary itself in that language)" % (readme_name, language, len(want)))
    return 0, lines


#: 包根上那些「README 的语言版本」长什么样（判语言集合两向时按它认）。
README_PREFIX = "README"
README_SUFFIX = ".txt"

def check_readmes(root, languages=None, timeout=WINDOW_PATH_TIMEOUT):
    """包里**每一种语言**的 README：语言集合两向 + 每一份与菜单逐字一致。-> (rc, [行])

    语言那份名单的唯一来源是包内那份语言目录（common.package_languages()）：包里多一种语言而没渲染，
    或者渲染了一种语言而目录里没有，两边都红并点名是哪一种。
    """
    languages = tuple(languages or common.package_languages())
    if not languages:
        return 2, ["[FAIL] unknown which languages the package holds (the language catalog is unreadable, and every byte of it read has to go into the package)"]
    wanted = dict(zip(languages, common.readme_versions(languages)))
    found = set(name for name in common.walk_files(root)
                   if name.startswith(README_PREFIX)
                   and name.endswith(README_SUFFIX))
    lines = []
    for language in languages:
        name = wanted[language]
        if name not in found:
            lines.append("[FAIL] the README for language %s is not in the package (it should be %s)" % (language, name))
    for name in sorted(found - set(wanted.values())):
        lines.append("[FAIL] the package has %s but it corresponds to no language (the language catalog does not list it)" % name)
    if lines:
        return 2, lines
    for language in languages:
        rc, more = check_readme_walkthrough(root, language, timeout=timeout)
        lines += more
        if rc != 0:
            return rc, lines
    lines.append("[OK] one README per language in the package: %s"
                 % ", ".join("%s -> %s" % (language, wanted[language])
                           for language in languages))
    return 0, lines

def check_readme_language_scope(root, languages=None, timeout=WINDOW_PATH_TIMEOUT):
    """README 的**按语言范围**：整份都按语言（票 02 把票 15 那条二选一从 (b) 改成了 (a)）。

    票 15 那一条钉的是 (b) —— "只有菜单那一节按语言，散文逐字节相同"。票 02 把散文也翻了
    （README 的每一句都从包内那份界面文案目录的**这一种语言**那一列取，见 tools/pack_portable.py 的
    readme_text），所以那一条必须连同文档一起改成 (a) —— 它的注释里当时就写着这句话。判的**还是同一件事**：
    每一种语言的那一份，读起来就是那一种语言；换的是锚（从"只有菜单那一节不同"改成"每一句都是那一列的话"）。

    判两向：
      ① 这一份 README 里，目录中每一条 readme.* 的话都要在**这一种语言**下出现 —— 少一节、少一句 ⇒ 红；
      ② 反过来，这一份里**不许**出现另一种语言的那一句（那一列与这一列文本不同时才算：品牌名这类两列
         相同的句子不算）—— 「两份 README 长得一样」正是这一条要挡住的病，而它现在是**机器读数**。
    菜单那一节仍然由 check_readmes / check_readme_walkthrough 与**那个二进制自己**报的菜单逐字对账
    （那里的牙齿一个字都没松）。判据读的是**包里那份目录**，不是仓库里那份。
    -> (rc, [行])
    """
    root = os.path.abspath(root)
    languages = tuple(languages or common.package_languages())
    lines = []
    if not languages:
        return 2, ["[FAIL] unknown which languages the package holds (the language catalog is unreadable)"]
    if not os.path.isfile(package_catalog(root)):
        return 2, ["[FAIL] the package has no %s: the prose of the README is rendered out of it, so without it nobody can "
                   "say which language a copy is in" % common.I18N_CATALOG_REL]
    try:
        table = common.catalog_rows(package_catalog(root))
    except ValueError as exc:
        return 2, ["[FAIL] %s" % exc]
    keys = sorted(key for key, _language in table if key.startswith(common.README_KEY_PREFIX))
    if not keys:
        return 2, ["[FAIL] the catalog inside the package declares not a single %s key: this criterion would then judge an "
                   "empty thing" % common.README_KEY_PREFIX]
    texts = {}
    for key in keys:
        for language in languages:
            row = common.catalog_text(key, language, package_catalog(root))
            if row is None:
                lines.append("[FAIL] the catalog inside the package has no %s row for %s: that copy of the README cannot be in "
                             "that language" % (language, key))
                continue
            texts[(key, language)] = row
    if lines:
        return 2, lines
    for language in languages:
        name = common.readme_name(language, languages)
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            lines.append("[FAIL] the README for language %s is not in the package (it should be %s)" % (language, name))
            continue
        with io.open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        for key in keys:
            want = texts[(key, language)]
            if want not in text:
                lines.append("[FAIL] %s does not carry this sentence of the catalog (%s, language %s): the prose of that copy is "
                             "not the one that language reads: %r" % (name, key, language, want[:60]))
                continue
            for other in languages:
                if other == language:
                    continue
                other_text = texts[(key, other)]
                if other_text != want and other_text in text:
                    lines.append("[FAIL] %s still carries the sentence of language %s (%s, language %s): %r -- the prose is one "
                                 "shared copy under two names" % (name, other, key, other, other_text[:60]))
    if any(line.startswith("[FAIL]") for line in lines):
        return 2, lines
    lines.append("[OK] the per-language scope of the README is pinned: every sentence of the prose comes from the column of "
                 "**that** language in the catalog inside the package, and no copy carries another language's sentence "
                 "(conclusion (a) of ticket 15, decided by ticket 02: the prose is translated too, not only the menu section)")
    return 0, lines
