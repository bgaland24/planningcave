from flask import Blueprint

bp = Blueprint("viti", __name__, url_prefix="/viti")

from . import routes  # noqa: E402, F401
