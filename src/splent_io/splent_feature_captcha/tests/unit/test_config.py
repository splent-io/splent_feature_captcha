"""CAPTCHA_PROTECTED_FORMS reaches app.config in a form the code can trust.

A typo in a .env must not stop the app starting, and a list that would
protect nothing is replaced by the default.
"""

import logging

import pytest
from flask import Flask

from splent_io.splent_feature_captcha.config import inject_config, parse_forms
from splent_io.splent_feature_captcha.services import DEFAULT_FORMS, KNOWN_FORMS

SETTING = "CAPTCHA_PROTECTED_FORMS"


def _configured(monkeypatch, value):
    monkeypatch.delenv(SETTING, raising=False)
    if value is not None:
        monkeypatch.setenv(SETTING, value)
    app = Flask(__name__)
    inject_config(app)
    return app.config[SETTING]


def test_only_the_sign_up_is_checked_by_default(monkeypatch):
    forms = _configured(monkeypatch, None)

    assert forms == list(DEFAULT_FORMS) == ["signup"]


def test_the_forms_it_knows():
    assert KNOWN_FORMS == ("signup", "login", "reset", "contact", "comment", "careers")


@pytest.mark.parametrize(
    "value, forms",
    [
        ("signup", ["signup"]),
        ("signup, Reset", ["signup", "reset"]),
        # How product:env writes a list from [tool.splent.config].
        ("contact,comment", ["contact", "comment"]),
        # A list typed into a .env as it is written in pyproject.toml.
        ('["signup", "careers"]', ["signup", "careers"]),
        ("login,login", ["login"]),
    ],
)
def test_a_list_of_forms_is_taken(monkeypatch, value, forms):
    assert _configured(monkeypatch, value) == forms


@pytest.mark.parametrize("value", ["", "   ", ",", "[]"])
def test_a_blank_list_is_the_default(monkeypatch, value):
    """A captcha installed to protect nothing is more likely a typo."""
    assert _configured(monkeypatch, value) == list(DEFAULT_FORMS)


def test_a_form_captcha_does_not_know_is_kept_and_logged(monkeypatch, caplog):
    with caplog.at_level(logging.WARNING):
        forms = _configured(monkeypatch, "signup,comments")

    assert forms == ["signup", "comments"]
    assert "CAPTCHA_PROTECTED_FORMS names comments" in caplog.text
    assert "comment, careers" in caplog.text


def test_a_list_already_in_the_config_is_kept(monkeypatch):
    """The product's config.py, or a provider handing over the list it had
    before captcha existed, may have loaded first."""
    monkeypatch.setenv(SETTING, "signup")
    app = Flask(__name__)
    app.config[SETTING] = ["contact"]

    inject_config(app)

    assert app.config[SETTING] == ["contact"]


def test_a_python_list_is_parsed_like_its_text():
    assert parse_forms(["Signup", "reset"]) == ["signup", "reset"]


def test_the_warning_names_the_setting_it_came_from(caplog):
    with caplog.at_level(logging.WARNING):
        parse_forms("nope", setting="CAPTCHA_IMAGE_FORMS")

    assert "CAPTCHA_IMAGE_FORMS names nope" in caplog.text
