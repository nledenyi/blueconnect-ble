"""Make the decoder importable without a Home Assistant install.

The integration package's __init__ imports Home Assistant, but the decoder
itself is pure Python. Pre-registering the parser module under its dotted name
lets the tests import it without executing the package __init__.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_NAME = "custom_components.blueconnect_ble.parser"
_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "blueconnect_ble"
    / "parser.py"
)

if _NAME not in sys.modules:
    spec = importlib.util.spec_from_file_location(_NAME, _PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Register before exec: the dataclass machinery resolves the module by name.
    sys.modules[_NAME] = module
    spec.loader.exec_module(module)
