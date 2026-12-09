"""Web boundary contract for the next test-first cycle."""
from flask import Flask, jsonify


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(config or {})

    @app.route("/api/<path:path>", methods=["GET", "POST", "PUT", "DELETE"])
    def pending(path):
        return jsonify(error="not_implemented"), 501

    return app
