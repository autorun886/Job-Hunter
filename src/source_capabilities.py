"""Only verified keyword transports participate in automatic native searches."""
NATIVE_ADAPTERS={'bytedance','feishu','boss','tencent','didi','alibaba','meituan','netease','kuaishou','jd','ctrip','mihoyo','xiaomi','xiaohongshu','lenovo','google','workday','apple','huawei'}


def native_search_supported(source):
    return source.get('adapter') in NATIVE_ADAPTERS
