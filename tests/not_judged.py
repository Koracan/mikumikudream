#!/usr/bin/env python3
"""NotJudged 只表示这一趟读数或证据不可信，不许拿它吃掉产品红。"""


class NotJudged(Exception):

    def __init__(self, reason):
        super().__init__(str(reason))
