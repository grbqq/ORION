"""ORION core: pure domain types and shared safety/configuration helpers.

This package intentionally has no dependency on FastAPI, SQLAlchemy, HTTPX, or any
other application package. The dependency direction is enforced by a contract test.
"""

__version__ = "0.1.0"
APP_NAME = "ORION"
