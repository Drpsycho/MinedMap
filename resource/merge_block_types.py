#!/usr/bin/env python3
"""
Merge vanilla block_types.rs with mod block_types.rs
This script extracts the vanilla entries and mod entries, combines them, and generates a new file.
"""

import re
import sys


if len(sys.argv) != 4:
    sys.exit('Usage: merge_block_types.py <vanilla_block_types.rs> <mod_block_types.rs> <output_block_types.rs>')


def extract_block_entries(content):
    """Extract individual block entries from the BLOCK_TYPES array."""
    # Find the array content
    match = re.search(r'pub const BLOCK_TYPES: &\[\(&str, ConstBlockType\)\] = &\[(.*?)\];', content, re.DOTALL)
    if not match:
        return []

    array_content = match.group(1)

    # Split by "),\n" to get individual entries
    # Each entry is formatted as:
    # (\n\t\t"block_id",\n\t\tConstBlockType { ... },\n\t),

    entries = []
    lines = array_content.strip().split('\n')

    current_entry = []
    for line in lines:
        current_entry.append(line)

        # Entry ends when we see:
        # - a line that is just ")," (vanilla format)
        # - or a line that is just "})," (mod format)
        stripped = line.strip()
        if stripped == '),' or stripped == '}),':
            # Join the current entry
            entry = '\n'.join(current_entry)
            if entry.strip():
                entries.append(entry)
            current_entry = []

    return entries


def get_block_id(entry):
    """Extract block ID from an entry."""
    match = re.match(r'\("([^"]+)"', entry)
    if match:
        return match.group(1)
    return None


# Read vanilla block types
with open(sys.argv[1]) as f:
    vanilla_content = f.read()

# Read mod block types
with open(sys.argv[2]) as f:
    mod_content = f.read()

# Extract entries
print("Extracting vanilla block entries...")
vanilla_entries = extract_block_entries(vanilla_content)
print(f"Found {len(vanilla_entries)} vanilla blocks")

print("Extracting mod block entries...")
mod_entries = extract_block_entries(mod_content)
print(f"Found {len(mod_entries)} mod blocks")

# Combine entries
all_entries = vanilla_entries + mod_entries
print(f"Total: {len(all_entries)} blocks")

# Generate output file
print(f"Generating {sys.argv[3]}...")
with open(sys.argv[3], 'w') as f:
    # Write header
    f.write('//! Block type information\n')
    f.write('//!\n')
    f.write('//! This file is generated using resource/merge_block_types.py, do not edit\n')
    f.write('\n')
    f.write('use enumflags2::make_bitflags;\n')
    f.write('\n')
    f.write('use super::*;\n')
    f.write('\n')
    f.write('/// List if known block types and their properties\n')
    f.write('pub const BLOCK_TYPES: &[(&str, ConstBlockType)] = &[\n')

    # Write all entries
    for entry in all_entries:
        f.write(entry)
        if not entry.rstrip().endswith(','):
            f.write(',')
        f.write('\n')

    f.write('];\n')

print(f"Successfully merged {len(vanilla_entries)} vanilla + {len(mod_entries)} mod blocks")
print(f"Output written to: {sys.argv[3]}")
