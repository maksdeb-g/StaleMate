import json, pathlib

def load_config(path):
    with open(path) as f:
        return json.load(f)

CONFIG = load_config(pathlib.Path(__file__).parent.parent.parent / "config.json")
