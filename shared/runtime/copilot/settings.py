"""Show or persist per-user scheduling preferences without contacting Copilot."""
import argparse
import json
import math
import os
from pathlib import Path
import tempfile


DEFAULTS = dict(max_concurrency=6, launch_interval=10.0)


def config_path():
    return Path.home() / ".config/agent-skills/dispatch.json"


def concurrency(value):
    if value == "unlimited":
        return value
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        value = int(value)
    if type(value) is not int or value < 1:
        raise ValueError("max concurrency must be a positive integer or unlimited")
    return value


def add_options(parser):
    parser.add_argument("--max-concurrency", type=concurrency, metavar="N|unlimited")
    parser.add_argument("--launch-interval", type=float, metavar="SECONDS")


def resolve(max_concurrency=None, launch_interval=None):
    path = config_path()
    try:
        saved = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        saved = {}
    if not isinstance(saved, dict) or saved.keys() - DEFAULTS.keys():
        raise ValueError(f"invalid dispatch settings in {path}")
    settings = {**DEFAULTS, **saved}
    if max_concurrency is not None:
        settings["max_concurrency"] = max_concurrency
    if launch_interval is not None:
        settings["launch_interval"] = launch_interval
    settings["max_concurrency"] = concurrency(settings["max_concurrency"])
    seconds = settings["launch_interval"]
    if type(seconds) not in (float, int) or seconds < 0 or not math.isfinite(seconds):
        raise ValueError("launch interval must be a finite nonnegative number of seconds")
    return settings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_options(parser)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args(argv)
    update = args.max_concurrency is not None or args.launch_interval is not None
    path = config_path()
    try:
        if args.reset:
            if update:
                parser.error("--reset cannot be combined with scheduling options")
            path.unlink(missing_ok=True)
        settings = resolve(args.max_concurrency, args.launch_interval)
        if update:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                tmp = Path(f.name)
            try:
                tmp.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
        print(json.dumps(dict(path=str(path), **settings)))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
