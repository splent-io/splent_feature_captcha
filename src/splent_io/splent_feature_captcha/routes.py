from flask import render_template
from splent_io.splent_feature_captcha import captcha_bp


@captcha_bp.route("/captcha", methods=["GET"])
def index():
    return render_template("captcha/index.html")
