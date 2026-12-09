from app.security import admin_ok, client_ip, visitor_hash


def test_last_forwarded_entry_is_used():
    assert client_ip({"x-forwarded-for": "6.6.6.6, 10.0.0.1, 203.0.113.9"}, "127.0.0.1") == "203.0.113.9"


def test_falls_back_to_peer():
    assert client_ip({}, "127.0.0.1") == "127.0.0.1"
    assert client_ip({}, None) == "unknown"


def test_hash_is_stable_secret_dependent_and_hides_ip():
    a = visitor_hash("s1", "1.2.3.4")
    assert a == visitor_hash("s1", "1.2.3.4")
    assert a != visitor_hash("s2", "1.2.3.4") and a != visitor_hash("s1", "1.2.3.5")
    assert "1.2.3.4" not in a and len(a) == 32


def test_admin_token():
    assert admin_ok("secret", "secret")
    assert not admin_ok("secret", "wrong") and not admin_ok("secret", None)
    assert not admin_ok("", "") and not admin_ok("", "anything")
