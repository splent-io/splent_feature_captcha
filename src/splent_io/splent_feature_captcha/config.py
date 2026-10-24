"""
captcha feature configuration.

Reads this feature's environment variables into Flask app.config, which is
what templates and services see.

Every variable read here belongs under [tool.splent.config] in
pyproject.toml as well, with the same default. That block is how a product
learns the knob exists and what happens if it leaves it alone, and the two
disagreeing means behaviour depends on whether product:env --merge has run.

[tool.splent.config_schema] declares its type and the forms it may name.
A framework that reads it (1.22.0 and later) resolves the setting itself
right after inject_config, and a form captcha does not check stops the
start there instead of being logged. An older one leaves it to this module.

To regenerate from source code: splent feature:inject-config splent_feature_captcha
"""

import logging
import os

from splent_io.splent_feature_captcha.services import DEFAULT_FORMS, KNOWN_FORMS

logger = logging.getLogger(__name__)

SETTING = "CAPTCHA_PROTECTED_FORMS"


def inject_config(app):
    # The forms whose submissions are checked. A form left out goes through
    # without an answer, and its page draws no widget.
    #
    # A list already in app.config is kept. The product's config.py may
    # have put it there, or a provider that had a list of its own before
    # captcha existed (captcha_image's CAPTCHA_IMAGE_FORMS) and hands it
    # over while products move to this setting. Features load in the order
    # the product lists them, so that provider may run before this.
    if SETTING not in app.config:
        app.config[SETTING] = parse_forms(os.getenv("CAPTCHA_PROTECTED_FORMS"))


def parse_forms(value, setting: str = SETTING) -> list[str]:
    """The forms named in a comma separated list, in small letters.

    Unset or blank means the default (the sign-up alone), since a captcha
    installed to protect nothing is more likely a typo than a wish. The
    brackets and quotes of a list written as in pyproject.toml are dropped.
    A name captcha does not know is kept, and logged under ``setting``,
    because it most likely means a form the product expected to be checked
    is not.
    """
    if value is None:
        return list(DEFAULT_FORMS)
    if isinstance(value, (list, tuple)):
        value = ",".join(str(part) for part in value)
    names = []
    for part in str(value).split(","):
        name = part.strip().strip("[]\"' ").lower()
        if name and name not in names:
            names.append(name)
    if not names:
        return list(DEFAULT_FORMS)
    unknown = [name for name in names if name not in KNOWN_FORMS]
    if unknown:
        logger.warning(
            "%s names %s, which captcha does not check. The forms it checks are %s.",
            setting,
            ", ".join(unknown),
            ", ".join(KNOWN_FORMS),
        )
    return names
