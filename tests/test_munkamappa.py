"""Az asztali program munkakönyvtárának átvitele (asztali/munkamappa.js), Node-dal futtatva."""
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(__file__)


@pytest.mark.skipif(not shutil.which("node") or not os.path.isfile(os.path.join(HERE, "..", "asztali", "munkamappa.js")), reason="nincs Node vagy asztali mappa")
def test_atvitel():
    r = subprocess.run(["node", os.path.join(HERE, "munkamappa.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
