"""Desktop JARVIS: placement, dragging vs clicking, prefs, the assistant bubble."""

from PySide6.QtCore import QPoint, QRect, Qt

from jarvis.ui import uiprefs
from jarvis.ui.desktop.pet import DesktopPet, place_on_screen


def make_pet(services, qtbot, **kw):
    path = services.settings.data_dir / "ui.json"
    prefs = uiprefs.load(path)
    for k, v in kw.items():
        setattr(prefs, k, v)
    opened: list[str] = []
    pet = DesktopPet(services, prefs, path, opened.append, lambda: None)
    qtbot.addWidget(pet)
    qtbot.addWidget(pet.bubble)
    return pet, path, opened


def test_place_on_screen_keeps_window_visible():
    screens = [QRect(0, 0, 1920, 1080), QRect(1920, 0, 1280, 1024)]
    assert place_on_screen(QRect(-300, 50, 150, 150), screens) == QPoint(0, 50)
    # hanging off the second monitor: pulled back onto it
    assert place_on_screen(QRect(3150, 990, 150, 150), screens) == QPoint(3049, 873)
    # monitor unplugged (nowhere on screen): falls back to the main screen
    assert place_on_screen(QRect(5000, 5000, 150, 150), screens) == QPoint(1769, 929)
    assert place_on_screen(QRect(10, 10, 50, 50), []) == QPoint(10, 10)


def test_pet_is_see_through_tool_window(services, qtbot):
    pet, _, _ = make_pet(services, qtbot)
    assert pet.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert pet.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert pet.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert pet.width() == 150


def test_click_opens_bubble_drag_moves_and_saves(services, qtbot):
    pet, path, _ = make_pet(services, qtbot, pet_x=200, pet_y=200)
    pet.show()
    qtbot.mouseClick(pet, Qt.MouseButton.LeftButton, pos=QPoint(75, 75))
    assert pet.bubble.isVisible()
    pet.bubble.hide()
    start = pet.pos()
    qtbot.mousePress(pet, Qt.MouseButton.LeftButton, pos=QPoint(75, 75))
    qtbot.mouseMove(pet, QPoint(140, 120))
    qtbot.mouseRelease(pet, Qt.MouseButton.LeftButton, pos=QPoint(140, 120))
    assert not pet.bubble.isVisible()
    assert pet.pos() != start
    saved = uiprefs.load(path)
    assert (saved.pet_x, saved.pet_y) == (pet.x(), pet.y())


def test_size_on_top_and_hide_are_saved(services, qtbot):
    pet, path, _ = make_pet(services, qtbot)
    seen: list[bool] = []
    pet.on_visibility = seen.append
    pet.set_size(200)
    assert pet.width() == 200 and uiprefs.load(path).pet_size == 200
    pet.set_on_top(False)
    assert not pet.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    pet.hide_pet()
    saved = uiprefs.load(path)
    assert not saved.pet_enabled and not saved.pet_on_top and seen == [False]
    assert uiprefs.load(path).volume == 60  # other settings untouched


def test_bubble_quick_buttons_open_the_app(services, qtbot):
    pet, _, opened = make_pet(services, qtbot)
    pet.show_bubble()
    from PySide6.QtWidgets import QPushButton

    chat = next(b for b in pet.bubble.findChildren(QPushButton) if b.text() == "Full chat")
    chat.click()
    assert opened == ["chat"]


async def test_bubble_asks_through_chat_service(services, qtbot, monkeypatch):
    from jarvis.models.ollama import ChatChunk

    pet, _, _ = make_pet(services, qtbot)
    sent: list[str] = []

    async def fake_send(cid, text):
        sent.append(text)
        for part in ("At your ", "service."):
            yield ChatChunk(content=part)

    monkeypatch.setattr(services.chat, "send", fake_send)
    pet.bubble.input.setText("  hello  ")
    await pet.bubble.ask()
    assert sent == ["hello"]
    assert pet.bubble.reply.text() == "At your service."
    assert pet.bubble.conversation_id is not None
