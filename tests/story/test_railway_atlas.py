from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest

from scripts.story.railway_atlas import HEIGHT, RECORD, WIDTH, travel
from scripts.story.seal_railway import check


def test_reject_unreviewed_root(tmp_path: Path) -> None:
    (tmp_path / "samples").mkdir()
    with pytest.raises(ValueError, match="Unexpected root"):
        check(tmp_path)


def test_public_display_retains_mask_and_seconds(tmp_path: Path) -> None:
    a = np.zeros((HEIGHT, WIDTH), dtype=RECORD)
    a["state"][:] = 4
    a["state"][0, :6] = 0
    a["a_seconds"][0, :6] = [108000, 500, 1, 0, 12000, 0]
    path = tmp_path / "test.bin"
    a.tofile(path)
    raw = travel(path, sha256(path.read_bytes()).hexdigest())
    size = HEIGHT * WIDTH // 4
    assert len(raw) == size * 9
    assert raw[:size] == a["state"][::2, ::2].tobytes()
    d = np.frombuffer(raw[size : 5 * size], dtype="u1").reshape(4, -1).T.copy().view("<i4")
    assert np.array_equal(d.ravel().cumsum(), a["a_seconds"][::2, ::2].ravel())
    with pytest.raises(ValueError, match="changed input"):
        travel(path, "0" * 64)
    a["a_seconds"][2, 2] = 1
    a.tofile(path)
    with pytest.raises(ValueError, match="withheld"):
        travel(path, sha256(path.read_bytes()).hexdigest())
