"""Run with python -m tests.window on a desktop or virtual display."""
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from app import App, TkinterDnD
from tests.fixtures import export


def wait(app):
    deadline = time.monotonic() + 60
    while app.busy:
        app.root.update()
        time.sleep(.01)
        assert time.monotonic() < deadline
    app.root.update()
    assert app.actions.winfo_ismapped()


def smoke(root):
    window = TkinterDnD.Tk()
    app = App(window)
    clip = os.environ.get('TEST_CLIP')
    files = export(root, clip=Path(clip).read_bytes() if clip else None)
    output = root / 'restored'
    with patch('app.messagebox.showerror') as error:
        bad = root / 'broken.zip'
        bad.write_bytes(b'bad')
        app.intake([bad])
        wait(app)
        assert 'damaged' in error.call_args.args[1]
        error.reset_mock()
        for i in range(2):
            app.intake(files)
            wait(app)
            assert app.plan and len(app.plan.items) == 512
            with patch('app.filedialog.askdirectory', return_value=str(output)), patch(
                    'app.messagebox.askokcancel', return_value=True):
                app.confirm()
            wait(app)
            error.assert_not_called()
            report = output / ('report-1.txt' if i else 'report.txt')
            print(report.read_text(encoding='utf8').splitlines()[:3])
        assert len(list(output.rglob('*.jpg'))) == 459
        assert len(list(output.rglob('*.mp4'))) == 51
    app.close()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        smoke(Path(tmp))
