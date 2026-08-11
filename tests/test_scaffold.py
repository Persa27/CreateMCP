from guard_core import __version__ as core_version
from monitor_guard import __version__ as monitor_version


def test_workspace_packages_are_importable() -> None:
    assert (core_version, monitor_version) == ("0.1.0", "0.1.0")
