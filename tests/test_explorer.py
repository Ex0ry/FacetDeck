"""Reproduce an Explorer cold start with simultaneous file association requests."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4


def worker():
    from facetdeck import tabs, viewer

    folder = Path(sys.argv[1]).parent
    viewer.SETTINGS = viewer.QSettings(
        str(folder / f"{os.getpid()}.ini"), viewer.QSettings.IniFormat
    )
    viewer.SETTINGS.setValue("updates/automatic", False)
    show = viewer.Window.show

    def observe(window):
        show(window)
        print("window", flush=True)

        def finish():
            if window.reader or window.external_timer.isActive():
                return
            if len(window.items) != 12:
                return
            timer.stop()
            print("loaded", sum("model" in v for v in window.items.values()), flush=True)
            window.close()

        timer = viewer.QTimer(window)
        timer.timeout.connect(finish)
        timer.start(50)
        viewer.QTimer.singleShot(15000, lambda: os._exit(5))

    def choose(parent, count):
        print("choose", count, flush=True)
        return "tabs"

    # Let all child processes finish importing Qt before they contend for the lock.
    (folder / f"{os.getpid()}.ready").touch()
    deadline = time.monotonic() + 30
    while not (folder / "start").exists():
        assert time.monotonic() < deadline
        time.sleep(0.01)
    with (
        patch.object(viewer.Window, "show", observe),
        patch.object(tabs, "choose_layout", choose),
    ):
        viewer.main()


def main():
    import trimesh

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        env = dict(os.environ, USERNAME="FacetDeck-test-" + uuid4().hex)
        models = [folder / f"{i:02} Teil Ä.stl" for i in range(12)]
        for model in models:
            trimesh.creation.box().export(model)
        jobs = []
        try:
            for model in models:
                jobs.append(
                    subprocess.Popen(
                        [sys.executable, "-m", "tests.test_explorer", str(model)],
                        env=env,
                        stdout=subprocess.PIPE,
                        text=True,
                    )
                )
            deadline = time.monotonic() + 30
            while len(list(folder.glob("*.ready"))) < len(jobs):
                assert time.monotonic() < deadline and all(j.poll() is None for j in jobs)
                time.sleep(0.02)
            (folder / "start").touch()
            outputs = [j.communicate(timeout=25)[0] for j in jobs]
            assert all(j.returncode == 0 for j in jobs), outputs
            assert "".join(outputs).splitlines() == ["window", "choose 12", "loaded 12"], (
                outputs
            )
        finally:
            for job in jobs:
                if job.poll() is None:
                    job.kill()
                job.wait()
    print("Twelve concurrent opens produced one viewer, one prompt and twelve loaded models.")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        worker()
    else:
        main()
