#!/usr/bin/env python3
"""NotJudged 只表示这一趟读数或证据不可信，不许拿它吃掉产品红；判据只 import 这一份，机器那半从这里 import 接住"""


class NotJudged(Exception):

    def __init__(self, reason):
        super().__init__(str(reason))
