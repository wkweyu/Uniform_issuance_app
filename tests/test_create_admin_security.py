import pytest

import create_admin


def test_prompt_admin_password_returns_matching_password_without_echoing(monkeypatch, capsys):
    responses = iter(("a-strong-admin-password", "a-strong-admin-password"))
    monkeypatch.setattr(create_admin.getpass, "getpass", lambda _prompt: next(responses))

    password = create_admin._prompt_admin_password()

    assert password == "a-strong-admin-password"
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    ("responses", "message"),
    [
        (("a-strong-admin-password", "different-password"), "do not match"),
        (("short", "short"), "at least 12 characters"),
    ],
)
def test_prompt_admin_password_rejects_mismatch_or_weak_password(monkeypatch, responses, message):
    values = iter(responses)
    monkeypatch.setattr(create_admin.getpass, "getpass", lambda _prompt: next(values))

    with pytest.raises(ValueError, match=message):
        create_admin._prompt_admin_password()
