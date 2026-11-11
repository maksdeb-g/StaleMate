import time

_STORE = {}

def cache_get(key, ttl=300):
    entry = _STORE.get(key)
    if entry and time.time() - entry[1] < ttl:
        return entry[0]
    return None
