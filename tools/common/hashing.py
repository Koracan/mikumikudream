#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对字节或文件内容取 sha256，不做任何归一化。

sha256_file 按盘上的字节算，行尾是什么就算什么；sha256_bytes 直接吃给定的字节。
比内容还是比字节由调用方自己写清楚。
"""
import hashlib

__all__ = ["sha256_bytes", "sha256_file"]

CHUNK = 1 << 20


def sha256_bytes(data):
    """给定字节的 sha256（十六进制小写）。"""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    """盘上那些字节的 sha256（十六进制小写），行尾是什么就算什么。"""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()
