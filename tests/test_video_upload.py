"""Protege as fronteiras do upload e a limpeza na integração síncrona."""

from pathlib import Path
import tempfile

import pytest

from app.video_upload import MAX_UPLOAD_BYTES, temporary_video, validate_video_upload


@pytest.mark.parametrize(
    ("filename", "size_bytes", "message"),
    [
        ("video.avi", 1, "extensão"),
        ("video.mp4.txt", 1, "extensão"),
        ("video.mp4", 0, "vazio"),
        ("video.mp4", MAX_UPLOAD_BYTES + 1, "excede"),
    ],
)
def test_recusa_upload_invalido(filename, size_bytes, message):
    with pytest.raises(ValueError, match=message):
        validate_video_upload(filename, size_bytes)


def test_aceita_o_limite_e_extensao_maiuscula():
    validate_video_upload("treino.MP4", MAX_UPLOAD_BYTES)


def test_bloqueia_materializacao_sem_video(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with pytest.raises(ValueError, match="vazio"), temporary_video("video.mp4", b""):
        pytest.fail("A análise não pode receber um arquivo vazio.")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("analysis_fails", [False, True])
def test_temporario_e_reaberto_e_removido_apos_analise(
    tmp_path, monkeypatch, analysis_fails
):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    def analyze(video_path):
        path = Path(video_path)
        assert path.parent.parent == tmp_path
        assert path.suffix == ".mp4"
        assert path.name != "usuario.mp4"
        assert path.read_bytes() == b"video"
        if analysis_fails:
            raise RuntimeError("falha na análise")

    def run():
        with temporary_video(r"..\..\usuario.mp4", b"video") as video_path:
            analyze(video_path)

    if analysis_fails:
        with pytest.raises(RuntimeError, match="falha na análise"):
            run()
    else:
        run()

    assert list(tmp_path.iterdir()) == []
