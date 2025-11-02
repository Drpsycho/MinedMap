#!/usr/bin/env python3
"""
Merge vanilla colors.json with mod colors.json into a combined file for generate.py
"""

import json
import sys


if len(sys.argv) != 4:
    sys.exit('Usage: merge_colors.py <vanilla_colors.json> <mod_colors.json> <output_colors.json>')


# Load vanilla colors
with open(sys.argv[1]) as f:
    vanilla_colors = json.load(f)

# Load mod colors
with open(sys.argv[2]) as f:
    mod_colors_raw = json.load(f)

# Convert mod colors to the format expected by generate.py
# Mods only have 'r', 'g', 'b' - we need to add other fields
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

# Merge (vanilla first, then mods)
combined = {}
combined.update(vanilla_colors)
combined.update(mod_colors)

# Save combined colors
with open(sys.argv[3], 'w') as f:
    json.dump(combined, f, indent=2, sort_keys=True)

print(f"Merged {len(vanilla_colors)} vanilla blocks and {len(mod_colors)} mod blocks")
print(f"Total: {len(combined)} blocks")
print(f"Saved to: {sys.argv[3]}")
