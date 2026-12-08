from jarvis.ui.avatar_geometry import CX, H, W, avatar_buckets, build_strokes, silhouette_path


def test_strokes_stay_on_canvas_and_are_symmetric_ish():
    strokes = build_strokes()
    assert len(strokes) > 150
    xs = [x for s in strokes for x, _ in s.points]
    ys = [y for s in strokes for _, y in s.points]
    assert 0 <= min(xs) and max(xs) <= W and 0 <= min(ys) and max(ys) <= H
    left = sum(1 for x in xs if x < CX)
    right = sum(1 for x in xs if x > CX)
    assert abs(left - right) / (left + right) < 0.05


def test_buckets_are_deterministic_and_bounded():
    a, b = avatar_buckets(), avatar_buckets()
    assert a is b  # cached: geometry is built once
    assert 5 <= len(a) <= 60  # a handful of static shapes for the GPU
    assert {k["kind"] for k in a} == {"outline", "hair", "face", "fiber"}
    assert all(k["d"].startswith("M ") for k in a)
    assert silhouette_path().endswith("Z")
