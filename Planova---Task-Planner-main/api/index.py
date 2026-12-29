import os
import sys

# Ensure repository root is on sys.path for Vercel Python serverless runtime
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from backend import create_app  # noqa: E402

app = create_app()
