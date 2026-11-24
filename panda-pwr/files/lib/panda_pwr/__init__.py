# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Panda PWR plugin's service.

A small supervised service, standard library only, that will read a BIQU Panda PWR over the LAN
and show it in the printer's web interface. In 0.0.1 it serves its page and a health check and
talks to nothing: that is milestone 0 of DESIGN.md, the plumbing proven on a printer before any
feature rests on it.
"""
