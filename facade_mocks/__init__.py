"""Facade Mocks: unit-test Omarchy shell plugins without a VM."""
from .harness import Harness, HarnessError
from .host import ProcessCall, Response

__all__ = ["Harness", "HarnessError", "Response", "ProcessCall"]
__version__ = "0.1.0"
