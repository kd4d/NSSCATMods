# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# Copyright (c) 2026 Mark Bailey

"""NSSCATMods — N1MM (COM0COM) ↔ Elecraft K3 serial bridge.

Phase 1 (IMPLEMENTATION_PLAN.md §10): dual asyncio pipelines, exclusive COM opens
on Windows where supported, K3 semicolon framing, pass-through, message + optional
raw ``od``-style logging. Phase 2+ frequency substitution is not implemented here.
"""

__version__ = "0.1.0"
