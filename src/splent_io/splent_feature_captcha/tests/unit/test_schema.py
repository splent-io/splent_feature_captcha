"""[tool.splent.config_schema] says what config.py and services.py say.

The schema is what product:validate checks a product's value against and
what the framework resolves at boot, so its choices are the forms captcha
checks and its default the one config.py falls back to.
"""

import tomllib
from pathlib import Path

import pytest

from splent_io.splent_feature_captcha.config import parse_forms
from splent_io.splent_feature_captcha.services import DEFAULT_FORMS, KNOWN_FORMS

schema = pytest.importorskip("splent_framework.params.schema")

PYPROJECT = Path(__file__).resolve().parents[5] / "pyproject.toml"


@pytest.fixture
def declared():
    if not PYPROJECT.is_file():
        pytest.skip("an installed package ships no pyproject.toml")
    with open(PYPROJECT, "rb") as handle:
        return schema.read_pyproject("splent_feature_captcha", tomllib.load(handle))


def test_the_schema_can_be_used(declared):
    assert declared.errors == []
    assert set(declared.params) == {"CAPTCHA_PROTECTED_FORMS"}


def test_its_choices_are_the_forms_captcha_checks(declared):
    param = declared.params["CAPTCHA_PROTECTED_FORMS"]
    assert param.choices == KNOWN_FORMS
    assert param.default == list(DEFAULT_FORMS) == parse_forms(None)


def test_a_form_captcha_does_not_check_is_refused(declared):
    with pytest.raises(schema.ParamError, match="got 'newsletter'"):
        declared.params["CAPTCHA_PROTECTED_FORMS"].convert(["signup", "newsletter"])
