"""那一批要上传的字节的**两格**（身份 / 内容摘要）的解析 —— 唯一一份。

探针每一条 op 打两行：`[STEP]` 行的 `upload=` 是那批字节的**身份**，`[VIEWPORT]` 行的
`conclusion_batch_sha256` 是探针**点名**算出来的**内容摘要**。身份答的是"现在窗口里这一批就是刚装出来的
那一批吗"（帧、起始帧、预览、编辑版本与三个计数，里面没有摘要、也没有计数器），"这几个字节变没变"只能读
内容摘要。

为什么单独一个模块：`tools/portable_common.py` 在**导入时**读 `i18n/catalog.tsv`（一棵只有
`tests/` 与 `tools/*.py` 的干净克隆里没有那棵树 ⇒ 导入当场抛），而判据模块要能在那种克隆里被导入。
"""
import re

#: 那批字节的身份那一格的形状（一处拼写：src/operators_next/viewport_scene.cpp 的 text()）。
#: 六格：帧、起始帧、预览、编辑版本与两个计数。它回答"现在窗口里这一批就是刚装出来的那一批吗"，
#: 不是"这些字节是什么"——后者的名字是这一批自己的摘要，读数里各自有格，所以这里一个摘要也没有。
IDENTITY_RE = re.compile(r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/edit:[0-9a-f]{64}"
                         r"/instances:\d+/vertices:\d+/indices:\d+$")
#: 探针那条 [VIEWPORT] 行里这一票要读的那几格（一处拼写：src/gui/main.cpp 那一行）。
VIEWPORT_RE = re.compile(r"^\[VIEWPORT\] window op (?P<index>\d+) .*?"
                         r"conclusion_frame=(?P<conclusion_frame>-?\d+) "
                         r"conclusion_upload=(?P<conclusion_upload>\S+) "
                         r"conclusion_batch_sha256=(?P<conclusion_batch_sha256>\S+) ")


def parse_batches(blob):
    """探针的 [VIEWPORT] 行 -> {op 序号: 那几格}（每一条 op 一行）。"""
    rows = {}
    for line in (blob or "").splitlines():
        match = VIEWPORT_RE.match(line.strip())
        if match:
            rows[int(match.group("index"))] = match.groupdict()
    return rows


def digest_of(blob, index):
    """那个 op 那一批字节的**内容摘要**；读不到就是 "-"（红还是绿由调用方判）。"""
    return (parse_batches(blob).get(index) or {}).get("conclusion_batch_sha256") or "-"
