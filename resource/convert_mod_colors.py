#!/usr/bin/env python3
"""
Convert mod colors.json (simple r,g,b format) to the full format expected by generate.py
"""

import json
import sys


if len(sys.argv) != 3:
    sys.exit('Usage: convert_mod_colors.py <mod_colors.json> <output_colors.json>')


# Load mod colors (simple format with just r, g, b)
with open(sys.argv[1]) as f:
    mod_colors_raw = json.load(f)

# Convert to full format expected by generate.py
mod_colors = {}
for block_id, color in mod_colors_raw.items():
    mod_colors[block_id] = {
        'color': color,
        'opaque': True,  # Assume all mod blocks with colors are opaque
        'grass': False,
        'foliage': False,
        'birch': False,
        'spruce': False,
        'water': False,
        'wall_sign': False,
        'sign_material': None,
    }

# Save converted colors
with open(sys.argv[2], 'w') as f:
    json.dump(mod_colors, f, indent=2, sort_keys=True)

print(f"Converted {len(mod_colors)} mod blocks")
print(f"Saved to: {sys.argv[2]}")
