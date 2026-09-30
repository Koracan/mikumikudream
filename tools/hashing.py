#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文件 / 字节的 sha256：**唯一一份实现**，**只算字节**。

三件事写在这里（照 ADR-0016 与 `.scratch/eol-policy/spec.md`）：

1. **它只算字节。** `sha256_file(path)` 读的是盘上的那些字节（行尾是什么就算什么），
   `sha256_bytes(data)` 直接吃调用方手里的字节。没有"按内容算"的第二个口径。

2. **它不提供归一化入口**（没有 `text=True`、没有 `normalize_eol`、没有 CRLF→LF 的包装）。
   为什么**不**提供（实测过的取舍，见 ADR-0016）：
     * 归一化会把"**身份**"降级成"**内容**" —— 本仓唯一一处既活又脆的文本 pin 是采集器的身份
       （`provenance.json` 的 `collector_sha256`："这份真值是哪一份采集器产生的"），它必须按字节；
     * "文本字节要稳定"这件事本仓的既有答案是 `.gitattributes` 的行尾政策（`text eol=lf` /
       `text eol=crlf` / `-text`）：把**字节**钉死，而不是把比较**模糊化**；
     * 没有调用点的归一化入口 = 死代码，而"没有会失败的路径"的检查与不存在的检查等价
       （`docs/agents/test-disciplines.md` §1）。
   ⇒ 一条"确定行尾"的规则才是那个缺失的前提；判字节的检查要落在**有规则**的路径上。

3. **判"内容"的检查请自己写清它判的是内容**（解析 JSON / 比结构 / 比数值），
   而不是偷偷把字节归一化之后再比 —— 后者会让"我判的是内容"这句话变成一句没人能反驳的声明。
   同样地，判"字节"的检查请**在名字与注释里明写**它判的是字节（本模块的调用点就是那些）。

★ 反分散 ★ 全仓 `tools/`、`tests/`、`scripts/` 里裸的 `hashlib.sha256(` 只允许出现在本模块与
`tools/check_sha256_implementations.py` 的**豁免表**里（每条都带理由与"允许几处"）；
那条守卫会红，也会对陈旧的豁免条目红。
"""
import hashlib

__all__ = ["sha256_bytes", "sha256_file"]

#: 读文件的块大小（与仓库里原来那三十余处实现取同一个量级）。
CHUNK = 1 << 20


def sha256_bytes(data):
    """**给出的字节**的 sha256（十六进制小写）。"""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    """**盘上那些字节**的 sha256（十六进制小写）—— 行尾是什么就算什么。"""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()
