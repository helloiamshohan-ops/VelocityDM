#!/usr/bin/env python3
import sys

if "--selftest" in sys.argv:
    # Packaged-executable smoke test: imports + version, no GUI.
    from velocitydm import __version__
    from velocitydm import engine, models, store, browser_api, native_host  # noqa: F401
    print(f"VelocityDM {__version__} selftest OK")
    raise SystemExit(0)
if "--qml" in sys.argv:
    from velocitydm.qml_app import main
else:
    from velocitydm.app import main
raise SystemExit(main())
