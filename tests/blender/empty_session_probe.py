#!/usr/bin/env python3
"""判据用的**空**脚本：入口的「照着自己声明的参数跑一遍」那一臂只需要一段能读的代码。

它不碰会话（那一族判据在 tests/test_91_console_and_executor.py 里），只证明 --script 指向的
文件真的被读进来、真的被那个执行器跑了。
"""
print('SCRIPT_RAN', 1 + 1)
