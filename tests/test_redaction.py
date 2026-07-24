from __future__ import annotations

from ward.redaction import excerpt, redact


def test_redacts_email() -> None:
    assert "kid@example.com" not in redact("reach me at kid@example.com please")


def test_redacts_phone() -> None:
    out = redact("call me on 07700 900123 later")
    assert "900123" not in out
    assert "[phone]" in out


def test_redacts_long_digit_run() -> None:
    assert "123456" not in redact("my student id is 123456")


def test_excerpt_truncates() -> None:
    long_text = "a" * 500
    out = excerpt(long_text, limit=160)
    assert len(out) <= 160
    assert out.endswith("…")


def test_excerpt_preserves_short_text() -> None:
    assert excerpt("my dad hit me") == "my dad hit me"
