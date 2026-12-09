from app.mailer import build_alert, send_message


def issue(**kw):
    base = {"id": 7, "title": "Deep pothole", "description": "Near the school gate.", "lat": 23.43, "lon": 85.32, "has_photo": True}
    base.update(kw)
    return base


def test_message_contents():
    m = build_alert(issue(), "Kanke", "Pothole or broken road", "https://site.example/", "me@example.com", "bot@example.com")
    body = m.get_content()
    assert m["To"] == "me@example.com" and m["From"] == "bot@example.com"
    assert "Deep pothole" in m["Subject"] and "Kanke" in m["Subject"]
    assert "https://site.example/#issue-7" in body and "https://site.example/admin" in body
    assert "mlat=23.43" in body and "Near the school gate." in body and "Photo:     yes" in body


def test_newlines_in_title_cannot_inject_headers():
    evil = "Hello\r\nBcc: attacker@example.com"
    m = build_alert(issue(title=evil), "Kanke", "Pothole", "https://s.example", "me@example.com", "bot@example.com")
    assert "\n" not in m["Subject"] and "\r" not in m["Subject"]
    assert m["Bcc"] is None


def test_long_title_is_cut_for_subject_and_missing_description_is_handled():
    m = build_alert(issue(title="x" * 500, description=""), "Kanke", "Pothole", "https://s.example", "a@b.c", "d@e.f")
    assert len(m["Subject"]) <= 120 and "(no description)" in m.get_content()


def test_send_never_raises(monkeypatch):
    import smtplib

    def boom(*a, **k):
        raise OSError("network down")

    monkeypatch.setattr(smtplib, "SMTP", boom)
    m = build_alert(issue(), "Kanke", "Pothole", "https://s.example", "a@b.c", "d@e.f")
    send_message(m, "smtp.invalid", 587, "u", "p")  # must simply return


def test_resend_request_shape(monkeypatch):
    import json
    import urllib.request

    seen = {}

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"{}"

    def fake(req, timeout=0):
        seen["url"], seen["auth"], seen["body"] = req.full_url, req.get_header("Authorization"), json.loads(req.data)
        return Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake)
    from app.mailer import send_via_resend

    m = build_alert(issue(), "Kanke", "Pothole", "https://s.example", "me@example.com", "onboarding@resend.dev")
    send_via_resend(m, "re_test_key")
    assert seen["url"] == "https://api.resend.com/emails" and seen["auth"] == "Bearer re_test_key"
    assert seen["body"]["to"] == ["me@example.com"] and "Deep pothole" in seen["body"]["subject"] and "#issue-7" in seen["body"]["text"]


def test_resend_never_raises(monkeypatch):
    import urllib.request

    from app.mailer import send_via_resend

    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    m = build_alert(issue(), "Kanke", "Pothole", "https://s.example", "a@b.c", "d@e.f")
    send_via_resend(m, "k")
