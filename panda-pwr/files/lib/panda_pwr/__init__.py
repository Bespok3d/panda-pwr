# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Panda PWR plugin's service.

A small supervised service, standard library only, that reads a BIQU Panda PWR over the LAN and
shows it in the printer's web interface. Since 0.0.2 (milestone 1 of DESIGN.md) it recognizes the
firmware at the address it is given and shows the live readings of a V2 or a V1 on BIQU's firmware.
It only reads: nothing in it can switch anything.
"""
