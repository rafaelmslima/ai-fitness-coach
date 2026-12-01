"""LiveSession com detector falso: estados, séries, limites e cadência."""

from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from src.live.engine import LiveAnalysis
from src.live.rest_detector import RestConfig
from src.live.session import MAX_MESSAGE_BYTES, LiveSession

FPS = 20
STEP = 1000 / FPS
SQUAT = LiveAnalysis("squats", 3, 5, None)
JOINTS = {11: (.4, .3), 12: (.6, .3), 23: (.4, .6), 24: (.6, .6), 25: (.4, .75), 26: (.6, .75),
          27: (.4, .9), 28: (.6, .9), 13: (.3, .3), 14: (.7, .3), 15: (.3, .5), 16: (.7, .5)}


def standing(ts, moving):
    """Pessoa de pé; em movimento oscila 15% da altura a 1 Hz (muito acima do limiar provisório)."""
    lm = np.full((33, 5), .5)
    lm[:, 2] = 0
    lm[:, 3:] = .99
    for joint, point in JOINTS.items():
        lm[joint, :2] = point
    if moving:
        lm[:, 1] += .15 * np.sin(2 * np.pi * ts / 1000)
    return lm


def to_result(lm):
    if lm is None:
        return SimpleNamespace(pose_landmarks=[], pose_world_landmarks=[])
    marks = [SimpleNamespace(**dict(zip(("x", "y", "z", "visibility", "presence"), row))) for row in lm]
    return SimpleNamespace(pose_landmarks=[marks], pose_world_landmarks=[marks])


class Harness:
    """Alimenta a sessão com um roteiro (ts em ms -> 'move' | 'still' | 'none')."""

    def __init__(self, analyze=lambda *args: SQUAT, jpeg_size=(64, 48)):
        self.now = 0.0
        self.script = lambda ts: "still"
        self.session = LiveSession(self.detect, None, RestConfig(), clock=lambda: self.now, analyze=analyze)
        self.messages = []
        ok, buf = cv2.imencode(".jpg", np.full((jpeg_size[1], jpeg_size[0], 3), 90, np.uint8))
        self.jpeg = buf.tobytes()

    def detect(self, rgb, ts):
        kind = self.script(ts)
        return to_result(None if kind == "none" else standing(ts, kind == "move"))

    def run(self, start_s, end_s, script, t0=5000.0):
        self.script = script
        t = start_s * 1000
        while t < end_s * 1000:
            self.now = t / 1000
            self.messages += self.session.on_frame(t0 + t, self.jpeg)
            t += STEP

    def states(self):
        return [m for m in self.messages if m["type"] == "state"]


def test_states_waiting_active_rest():
    h = Harness()
    h.run(0, 3, lambda ts: "move")
    assert h.states()[0]["state"] == "waiting"
    assert h.states()[-1]["state"] == "active"
    assert h.states()[-1]["current_set"]["index"] == 1
    assert h.states()[-1]["exercise"] == "squats" and h.states()[-1]["repetitions"] == 3
    h.run(3, 6, lambda ts: "still")
    last = h.states()[-1]
    assert last["state"] == "rest"
    assert len(last["sets"]) == 1 and last["sets"][0]["exercise"] == "squats"
    assert last["rest_elapsed_s"] is not None and last["current_set"] is None


def test_no_person_is_not_rest():
    h = Harness()
    h.run(0, 3, lambda ts: "move")
    h.run(3, 4.5, lambda ts: "none")
    last = h.states()[-1]
    assert last["state"] == "no_person"
    assert last["rest_elapsed_s"] is None and last["current_set"] is None
    assert last["tip"] == "TIP_STEP_BACK"
    assert len(last["sets"]) == 1  # série fechada com o que foi feito até ali


def test_short_set_discarded():
    h = Harness()
    h.run(0, 3, lambda ts: "still")
    h.run(3, 4.5, lambda ts: "move")
    h.run(4.5, 9, lambda ts: "still")
    assert h.states()[-1]["state"] == "rest"
    assert h.states()[-1]["sets"] == []


def test_out_of_order_and_oversize_frames_dropped():
    h = Harness()
    assert [m["type"] for m in h.session.on_frame(1000.0, h.jpeg)] == ["pose", "state"]
    assert h.session.on_frame(1000.0, h.jpeg) == []
    assert h.session.on_frame(900.0, h.jpeg) == []
    out = h.session.on_frame(1100.0, b"\xff" * MAX_MESSAGE_BYTES)
    assert out[0]["type"] == "error" and out[0]["code"] == "FRAME_TOO_LARGE"
    assert out[0]["message"].startswith("O quadro")
    assert h.session.finished and h.session.on_frame(1200.0, h.jpeg) == []


def test_state_throttled_to_1hz():
    h = Harness()
    h.run(0, 2, lambda ts: "still")
    assert len([m for m in h.messages if m["type"] == "pose"]) == 40
    assert len(h.states()) <= 3


def test_set_capped_at_120s():
    h = Harness()
    h.run(0, 125, lambda ts: "move")
    last = h.states()[-1]
    assert last["state"] == "active"
    assert len(last["sets"]) == 1 and last["sets"][0]["duration_s"] <= 120.5
    assert last["current_set"]["index"] == 2 and last["current_set"]["elapsed_s"] < 10
    assert h.session.stop()["sets"][1]["index"] == 2


def test_stop_closes_current_set_and_reports_closed():
    h = Harness()
    h.run(0, 4, lambda ts: "move")
    closed = h.session.stop()
    assert closed["type"] == "closed" and len(closed["sets"]) == 1


def test_unknown_exercise_discards_set():
    h = Harness(analyze=lambda *args: LiveAnalysis(None, None, 0, None))
    h.run(0, 3, lambda ts: "move")
    h.run(3, 6, lambda ts: "still")
    assert h.states()[-1]["sets"] == []


def test_frame_size_change_closes_set_without_mixing_geometry():
    h = Harness()
    h.run(0, 4, lambda ts: "move")
    ok, buf = cv2.imencode(".jpg", np.full((96, 128, 3), 90, np.uint8))
    h.session.on_frame(5000.0 + 4100, buf.tobytes())
    assert len(h.session.stop()["sets"]) == 1


def test_async_reanalysis_updates_current_set_without_blocking_frames():
    import time
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as executor:
        h = Harness()
        h.session.executor = executor
        h.run(0, 3, lambda ts: "move")
        time.sleep(0.3)
        h.run(3, 5, lambda ts: "move")
        last = h.states()[-1]
        assert last["state"] == "active" and last["exercise"] == "squats" and last["repetitions"] == 3
        h.run(5, 9, lambda ts: "still")
        assert h.states()[-1]["state"] == "rest" and len(h.states()[-1]["sets"]) == 1


def test_display_hidden_but_closed_set_keeps_strict_majority_exercise():
    h = Harness(analyze=lambda *args: LiveAnalysis("squats", 3, 1, None, None))
    h.run(0, 4, lambda ts: "move")
    active = [s for s in h.states() if s["state"] == "active"]
    assert active and all(s["exercise"] is None for s in active)
    closed = h.session.stop()
    assert [s["exercise"] for s in closed["sets"]] == ["squats"]


def test_display_follows_analysis_when_decided():
    h = Harness(analyze=lambda *args: LiveAnalysis("squats", 3, 3, None, "squats"))
    h.run(0, 4, lambda ts: "move")
    assert [s["exercise"] for s in h.states() if s["state"] == "active"][-1] == "squats"


class FixedGate:
    """Filtro falso: aceita quando a 1ª coluna das features é positiva (como o ExerciseGate)."""

    def __init__(self):
        self.seen = []

    def accepts(self, features):
        self.seen.append(features)
        return features is not None and len(features) > 0 and float(features[0][0]) > 0


def _gated_harness(sign):
    features = np.full((4, 36), sign, dtype=float)
    h = Harness(analyze=lambda *args: LiveAnalysis("bicep_curls", 2, 4, None, features=features))
    gate = FixedGate()
    h.session.gate = gate
    return h, gate


def test_gate_discards_set_that_is_not_a_product_exercise():
    h, gate = _gated_harness(-1.0)
    h.run(0, 3, lambda ts: "move")
    h.run(3, 6, lambda ts: "still")
    assert gate.seen, "o filtro deve ser consultado ao fechar a série"
    assert h.states()[-1]["sets"] == []
    assert h.session.stats["gate_rejected"] == 1


def test_gate_keeps_real_set():
    h, _ = _gated_harness(1.0)
    h.run(0, 3, lambda ts: "move")
    h.run(3, 6, lambda ts: "still")
    sets = h.states()[-1]["sets"]
    assert len(sets) == 1 and sets[0]["exercise"] == "bicep_curls"
    assert h.session.stats["gate_rejected"] == 0


def test_without_gate_behaviour_is_unchanged():
    h = Harness(analyze=lambda *args: LiveAnalysis("bicep_curls", 2, 4, None, features=np.full((4, 36), -1.0)))
    assert h.session.gate is None
    h.run(0, 3, lambda ts: "move")
    h.run(3, 6, lambda ts: "still")
    assert len(h.states()[-1]["sets"]) == 1


class ProbGate:
    """Filtro falso para o segmentador: probabilidade = 1ª coluna da janela; aceita tudo ao fechar."""

    def probability(self, row):
        return 0.0 if row is None else float(row[0])

    def accepts(self, features):
        return True


def _segmented_harness(kind_to_prob):
    from src.live.exercise_gate import SegmenterParams

    h = Harness()
    h.session.gate = ProbGate()
    h.session.segmenter = SegmenterParams()
    # a probabilidade da janela depende do roteiro no instante final da janela
    import src.live.session as live_session

    def fake_window(times, poses, w, hgt, predictor):
        return np.full(36, kind_to_prob(times[-1]))

    h._patch = pytest.MonkeyPatch()
    h._patch.setattr(live_session, "window_features", fake_window)
    return h


def test_segmenter_walking_is_rest_not_a_set():
    h = _segmented_harness(lambda t: 0.1)  # se mexendo, mas não é exercício (andar)
    h.run(0, 10, lambda ts: "move")
    h._patch.undo()
    assert all(s["state"] != "active" for s in h.states())
    assert h.session.stop()["sets"] == []


def test_segmenter_exercise_then_walking_closes_set_without_stopping():
    t0 = 5000.0
    h = _segmented_harness(lambda t: 0.95 if t - t0 < 6000 else 0.05)
    h.run(0, 12, lambda ts: "move")  # exercício 6 s e depois anda, sem nunca ficar parado
    h._patch.undo()
    states = h.states()
    assert any(s["state"] == "active" for s in states)
    last = states[-1]
    assert last["state"] == "rest" and len(last["sets"]) == 1
    assert 4.0 <= last["sets"][0]["duration_s"] <= 7.0


def test_segmenter_two_sets_separated_by_walking_are_not_merged():
    t0 = 5000.0

    def prob(t):
        x = t - t0
        return 0.95 if x < 5000 or 9000 <= x < 14000 else 0.05

    h = _segmented_harness(prob)
    h.run(0, 18, lambda ts: "move")
    h._patch.undo()
    assert len(h.session.stop()["sets"]) == 2


def test_segmenter_still_closes_set_immediately():
    t0 = 5000.0
    h = _segmented_harness(lambda t: 0.95)
    h.run(0, 5, lambda ts: "move")
    h.run(5, 7, lambda ts: "still")
    h._patch.undo()
    last = h.states()[-1]
    assert last["state"] == "rest" and len(last["sets"]) == 1


def test_segmenter_requires_gate():
    from src.live.exercise_gate import SegmenterParams

    session = LiveSession(lambda *a: None, None, RestConfig(), segmenter=SegmenterParams())
    assert session.segmenter is None


def test_segmenter_invalid_windows_before_set_do_not_reset_the_average():
    """Celular: janelas inválidas no meio do movimento não podem zerar a média antes da série começar."""
    from src.live.exercise_gate import SegmenterParams
    import src.live.session as live_session

    h = Harness()
    h.session.gate = ProbGate()
    h.session.segmenter = SegmenterParams()
    calls = {"n": 0}

    def flaky(times, poses, w, hgt, predictor):
        calls["n"] += 1
        return None if calls["n"] % 2 == 0 else np.full(36, 0.85)  # metade das janelas inválida

    patch = pytest.MonkeyPatch()
    patch.setattr(live_session, "window_features", flaky)
    h.run(0, 6, lambda ts: "move")
    patch.undo()
    assert any(s["state"] == "active" for s in h.states())


def test_segmenter_window_includes_margin_for_irregular_fps():
    """A janela pedida ao motor cobre mais de 1 s, para a grade ter 30 posições com FPS irregular."""
    from src.live.exercise_gate import SegmenterParams
    import src.live.session as live_session

    h = Harness()
    h.session.gate = ProbGate()
    h.session.segmenter = SegmenterParams()
    spans = []

    def record(times, poses, w, hgt, predictor):
        spans.append(times[-1] - times[0])
        return None

    patch = pytest.MonkeyPatch()
    patch.setattr(live_session, "window_features", record)
    h.run(0, 4, lambda ts: "move")
    patch.undo()
    assert len(spans) > 2 and min(spans[1:]) > 1000  # o 1º passo só tem 1 s de quadros (início da sessão)


def test_require_count_discards_set_without_repetitions():
    h = Harness(analyze=lambda *args: LiveAnalysis("bicep_curls", None, 5, None))
    h.session.require_count = True
    h.run(0, 3, lambda ts: "move")
    h.run(3, 6, lambda ts: "still")
    assert h.states()[-1]["sets"] == []
    assert h.session.stats["no_count_rejected"] == 1


def test_require_count_keeps_counted_set():
    h = Harness()
    h.session.require_count = True
    h.run(0, 3, lambda ts: "move")
    h.run(3, 6, lambda ts: "still")
    assert len(h.states()[-1]["sets"]) == 1


def test_unobserved_motion_for_3s_closes_set():
    """Pose sem articulações suficientes (corpo fora do quadro) não deixa a série presa em active."""
    h = Harness()
    h.run(0, 3, lambda ts: "move")
    import src.live.session as live_session

    patch = pytest.MonkeyPatch()
    patch.setattr(live_session, "motion_score", lambda *a, **k: None)
    h.run(3, 8, lambda ts: "move")
    patch.undo()
    last = h.states()[-1]
    assert last["state"] == "no_person" and len(last["sets"]) == 1


def test_on_set_kept_called_once_for_kept_set_with_analysis_and_shape():
    h = Harness()
    calls = []
    h.session.on_set_kept = lambda kept, final, shape: calls.append((kept, final, shape))
    h.run(0, 4, lambda ts: "move")
    assert calls == []  # nunca durante a série
    h.run(4, 8, lambda ts: "still")
    assert len(calls) == 1
    kept, final, shape = calls[0]
    assert kept == h.states()[-1]["sets"][0] and final is SQUAT and shape == (64, 48)


def test_on_set_kept_not_called_for_discarded_sets():
    h = Harness(analyze=lambda *args: LiveAnalysis(None, None, 0, None))
    calls = []
    h.session.on_set_kept = lambda *args: calls.append(args)
    h.run(0, 3, lambda ts: "move")
    h.run(3, 6, lambda ts: "still")
    short = Harness()
    short.session.on_set_kept = lambda *args: calls.append(args)
    short.run(0, 3, lambda ts: "still")
    short.run(3, 4.5, lambda ts: "move")
    short.run(4.5, 9, lambda ts: "still")
    assert calls == []


def test_on_set_kept_failure_does_not_break_session_and_stop_requests_nothing():
    h = Harness()

    def boom(*args):
        raise RuntimeError("falha")

    h.session.on_set_kept = boom
    h.run(0, 4, lambda ts: "move")
    h.run(4, 8, lambda ts: "still")
    assert len(h.states()[-1]["sets"]) == 1
    calls = []
    h2 = Harness()
    h2.session.on_set_kept = lambda *args: calls.append(args)
    h2.run(0, 4, lambda ts: "move")
    assert h2.session.stop()["sets"] and calls == []  # série fechada pelo stop não pede feedback
