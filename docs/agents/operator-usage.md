# 算子用法

## Python

Python 侧怎么调由算子自己说：`help(mmdm.ops.<名字>)` 给签名、每条参数一句、写什么，以及 `Returns:`——答案形状的平铺 Python 类型表达式。普通命令成功时答 `None`，读数直接答标量、列表或带键对象，被拒绝仍抛异常。对象带固定键集合，缺值为 `null`（Python `None`）；空集合 `[]` 与 `null` 不混用；多项共同有无的对象整体可空。

## C++

算子调用要经过 `MMDM_CALL` 中的 `invoke`，返回值用自定义的 `DataSink` 接收。不需要返回值时，使用 `NullSink`。
