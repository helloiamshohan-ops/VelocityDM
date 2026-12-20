#!/usr/bin/env python3
import sys

if "--qml" in sys.argv:
    from velocitydm.qml_app import main
else:
    from velocitydm.app import main
raise SystemExit(main())
