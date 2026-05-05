# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""NSSCATMods — N1MM (COM0COM) ↔ Elecraft K3 serial bridge.

Dual asyncio pipelines, exclusive COM opens on Windows where supported, K3 semicolon
framing, N1MM→K3 pass-through, optional message + raw ``od``-style logging, optional
K3→N1MM frequency substitution and physical reconnect (JSON ``version`` 2). See
``Docs/IMPLEMENTATION_PLAN.md`` and ``Docs/USERS_GUIDE.md``.
"""

__version__ = "0.1.0"
