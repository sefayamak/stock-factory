from io import BytesIO
import random

from PIL import Image

from stock_factory import config, pipeline
from stock_factory.processing import convert_jpeg


def test_encoder_retries_once_without_optimization(monkeypatch):
    raw = BytesIO()
    Image.new("RGB", (32, 32)).save(raw, "PNG")
    original = Image.Image.save
    attempts = []

    def save(image, *args, **kwargs):
        attempts.append(kwargs["optimize"])
        if kwargs["optimize"]:
            raise OSError("synthetic optimized encoder failure")
        return original(image, *args, **kwargs)

    monkeypatch.setattr(Image.Image, "save", save)
    with Image.open(BytesIO(convert_jpeg(raw.getvalue()))) as result:
        assert result.format == "JPEG"
        result.verify()
    assert attempts == [True, False]


def test_failed_encoding_is_reported_and_retains_original(tmp_path, monkeypatch):
    for name, path in {"INBOX_DIR": "inbox", "OUT_DIR": "output", "STATE_DIR": "state",
                       "TREND_SNAPSHOT_DIR": "trends"}.items():
        monkeypatch.setattr(config, name, tmp_path / path)
    monkeypatch.setattr(config, "ENABLED_ADAPTERS", ["manual_inbox"])
    config.INBOX_DIR.mkdir()
    image = Image.frombytes("L", (2048, 2048), random.Random(7).randbytes(2048 ** 2))
    image.save(config.INBOX_DIR / "candidate.png")
    original = (config.INBOX_DIR / "candidate.png").read_bytes()

    def fail(_raw):
        raise OSError("synthetic encode failure")

    monkeypatch.setattr(pipeline, "convert_jpeg", fail)
    summary = pipeline.run("2026-12-04", target=1, dry_run=False)
    assert summary["rejections"] == [{"file": "candidate.png", "reason": "jpeg_encode_failed", "stage": "qc"}]
    assert summary["counts"]["qc_passed"] == 0
    assert (config.INBOX_DIR / "_claimed" / "candidate.png").read_bytes() == original
    assert (config.STATE_DIR / "seen_hashes.json").read_text() == "[]"
