import numpy as np

from jarvis.making import eufyapp


def _shot(w=800, h=600):
    img = np.zeros((h, w, 4), dtype=np.uint8)
    img[..., :3] = 30
    return img


def test_finds_the_solid_green_print_button_not_the_thin_sliders():
    img = _shot()
    green = (100, 214, 92, 255)   # BGRA of eufyMake's Print button
    img[520:550, 560:720] = green                   # the button
    img[590:593, 0:800] = green                     # bottom layer slider (thin)
    img[0:600, 780:783] = green                     # right layer slider (thin)
    spot = eufyapp.find_button(800, 600, img.tobytes(), (0, 0, 800, 600))
    assert spot is not None and 630 <= spot[0] <= 650 and 530 <= spot[1] <= 540


def test_no_button_no_click():
    img = _shot()
    img[590:593, 0:800] = (100, 214, 92, 255)
    assert eufyapp.find_button(800, 600, img.tobytes(), (0, 0, 800, 600)) is None


def test_chat_picture_is_checked_and_shrunk():
    import base64
    import io

    import pytest
    from PIL import Image

    from jarvis.engine import _picture

    buf = io.BytesIO()
    Image.new("RGB", (3000, 2000), (200, 30, 40)).save(buf, "PNG")
    jpg = _picture(base64.b64encode(buf.getvalue()).decode())
    assert jpg is not None and jpg[:2] == b"\xff\xd8"
    assert max(Image.open(io.BytesIO(jpg)).size) < 3000
    assert _picture("") is None
    with pytest.raises(ValueError):
        _picture("not a picture!!")
    with pytest.raises(ValueError):
        _picture(base64.b64encode(b"hello").decode())
