import json

def parse_response(resp, strict=False):
    try:
        return json.loads(resp)
    except ValueError:
        if strict:
            raise
        return resp
