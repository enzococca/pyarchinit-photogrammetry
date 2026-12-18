"""A stand-in for ``MetashapePro -r script.py args...``: runs the script with the fake ``Metashape`` module."""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__":
    args = sys.argv[1:]
    if os.environ.get("FAKE_METASHAPE_ENV"):  # what the program gave Metashape
        import json

        with open(os.environ["FAKE_METASHAPE_ENV"], "w") as fh:
            json.dump(dict(os.environ), fh)
    if os.environ.get("FAKE_METASHAPE_SLEEP"):
        import time

        time.sleep(float(os.environ["FAKE_METASHAPE_SLEEP"]))
    script = args[args.index("-r") + 1]
    sys.path.insert(0, HERE)
    sys.argv = [script] + args[args.index("-r") + 2:]
    runpy.run_path(script, run_name="__main__")
