#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import argparse
import os
import shutil
import sys
import traceback

import generator
from driver import BacklightCmdsError, prepare_backlight_cmds, generate_driver
from dtsi import generate_panel_dtsi
from fdt2 import Fdt2
from lk import generate_lk_driver
from panel import Panel
from simple import generate_panel_simple


def generate(p: Panel, options: generator.Options) -> None:
	print(f"Generating: {p.id} ({p.name})")

	if p.backlight_cmds:
		prepare_backlight_cmds(p, options)

	if os.path.exists(p.id):
		shutil.rmtree(p.id)
	os.mkdir(p.id)

	if not args.backlight:
		p.backlight = None

	generate_panel_simple(p)
	generate_driver(p, options)
	generate_panel_dtsi(p, options)
	generate_lk_driver(p)


parser = argparse.ArgumentParser(
	description="Generate Linux DRM panel driver based on (downstream) MDSS DSI device tree")
parser.add_argument('dtb', nargs='+', type=argparse.FileType('rb'), help="Device tree blobs to parse")
parser.add_argument('-r', '--regulator', action='append', nargs='?', const='power', help="""
	Enable one or multiple regulators with the specified name in the generated panel driver.
	Some panels require additional power supplies to be enabled to work properly.
""")
parser.add_argument('--backlight-gpio', action='store_true', help="""
	Enable/disable backlight with an extra GPIO (works only for MIPI DCS backlight)
""")
parser.add_argument('--no-backlight', dest='backlight', action='store_false', default=True, help="""
	Do not generate any backlight/brightness related code.
""")
parser.add_argument('--backlight-fallback-dcs', action='store_true', help="""
	Generate code for both custom backlight and DCS backlight. DCS backlight
	is used if no 'backlight' is defined in the device tree.
""")
parser.add_argument('--backlight-cmds', metavar='PROPERTY', help="""
	Set the brightness with the vendor command sequence in the given property of the
	panel node (e.g. samsung,tft_pwm_tx_cmds_revA), instead of MIPI DCS brightness.
	The last real payload byte of the last command is replaced by the brightness level.
""")
parser.add_argument('--backlight-max', type=int, metavar='LEVEL', help="""
	Maximum brightness level for --backlight-cmds (default: qcom,mdss-dsi-bl-max-level,
	limited to 255).
""")
parser.add_argument('--backlight-default', type=int, metavar='LEVEL', help="""
	Initial brightness level for --backlight-cmds (default: the maximum level).
""")
parser.add_argument('--dcs-no-get-brightness', dest='dcs_get_brightness', action='store_false', default=True, help="""
	Do not generate get_brightness() function for DCS backlight/brightness code.
	Some panels do not implement the MIPI DCS Get Display Brightness command correctly.
""")
parser.add_argument('--ignore-wait', type=int, default=0, help="""
	Ignore wait in command sequences that is smaller that the specified value.
	Some device trees add a useless 1ms wait after each command, making the driver
	unnecessarily verbose.
""")
parser.add_argument('--dumb-dcs', dest='dumb_dcs', action='store_true', help="""
	Do not attempt to interpret DCS commands. Some panels use arbitrary DCS commands
	to write to registers, which conflict with commands specified in the MIPI DCS
	specification. This option stops interpretation of DCS commands, except for
	enter/exit_sleep_mode and set_display_on/off (which should be supported by
	any panel ideally).
""")
args = parser.parse_args(namespace=generator.Options())
if (args.backlight_max is not None or args.backlight_default is not None) and not args.backlight_cmds:
	parser.error("--backlight-max and --backlight-default require --backlight-cmds")
if args.backlight_max is not None and not 0 < args.backlight_max <= 255:
	parser.error("--backlight-max must be between 1 and 255")
if args.backlight_default is not None and not 0 <= args.backlight_default <= 255:
	parser.error("--backlight-default must be between 0 and 255")

for f in args.dtb:
	with f:
		print(f"Parsing: {f.name}")
		fdt = Fdt2(f.read())

		found = False
		for offset in Panel.find(fdt):
			try:
				panel = Panel.parse(fdt, offset, args.backlight_cmds if args.backlight else None)
				if panel:
					generate(panel, args)
					found = True
			except BacklightCmdsError as e:
				parser.error(str(e))
			except:
				traceback.print_exc(file=sys.stdout)

		if not found:
			print(f"{f.name} does not contain any usable panel specifications")
