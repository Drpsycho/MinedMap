#!/usr/bin/env -S python3 -u
"""
Extract block information and textures from Minecraft mod JAR files.
Generates blocks.json and colors.json for MinedMap integration.
"""

import argparse
import json
import os
import sys
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

try:
    from PIL import Image
except ImportError:
    print("Error: Pillow library is required. Install with: pip install Pillow")
    sys.exit(1)

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        print("Warning: tomllib/tomli not available. TOML parsing will be limited.")
        tomllib = None


class ModExtractor:
    def __init__(self, jar_path: str, output_dir: str, verbose: bool = False):
        self.jar_path = jar_path
        self.output_dir = Path(output_dir)
        self.verbose = verbose
        self.mod_id = None
        self.blocks = {}
        self.textures = {}
        self.colors = {}

    def log(self, message: str):
        if self.verbose:
            print(f"  {message}")

    def get_mod_id(self) -> Optional[str]:
        """Extract mod ID from JAR metadata."""
        try:
            with zipfile.ZipFile(self.jar_path, 'r') as z:
                namelist = z.namelist()

                # Try to find mod ID from assets directory first (most reliable)
                assets_dirs = [name for name in namelist if name.startswith('assets/') and name.count('/') == 1]
                if assets_dirs:
                    # Get unique mod IDs from assets
                    mod_ids = set()
                    for asset_dir in assets_dirs:
                        mod_id = asset_dir.split('/')[1]
                        if mod_id and mod_id != 'minecraft':
                            mod_ids.add(mod_id)

                    if mod_ids:
                        # Check which mod ID has blockstates
                        for mod_id in sorted(mod_ids):
                            blockstate_dir = f'assets/{mod_id}/blockstates/'
                            if any(name.startswith(blockstate_dir) for name in namelist):
                                return mod_id
                        # If no blockstates, return first mod ID
                        return sorted(mod_ids)[0]

                # Try Fabric
                if 'fabric.mod.json' in namelist:
                    try:
                        content = z.read('fabric.mod.json').decode('utf-8')
                        # Try to extract just the ID field with regex as fallback
                        import re
                        match = re.search(r'"id"\s*:\s*"([^"]+)"', content)
                        if match:
                            return match.group(1)
                        data = json.loads(content)
                        return data.get('id')
                    except Exception as e:
                        self.log(f"Failed to parse fabric.mod.json: {e}")

                # Try Forge/NeoForge
                if 'META-INF/mods.toml' in namelist:
                    if tomllib:
                        try:
                            data = tomllib.loads(z.read('META-INF/mods.toml').decode('utf-8'))
                            if 'mods' in data and len(data['mods']) > 0:
                                return data['mods'][0].get('modId')
                        except Exception as e:
                            self.log(f"Failed to parse mods.toml: {e}")

                # Try older Forge format
                if 'mcmod.info' in namelist:
                    try:
                        data = json.loads(z.read('mcmod.info'))
                        if isinstance(data, list) and len(data) > 0:
                            return data[0].get('modid')
                        elif isinstance(data, dict):
                            return data.get('modid')
                    except Exception as e:
                        self.log(f"Failed to parse mcmod.info: {e}")

        except Exception as e:
            self.log(f"Error reading JAR: {e}")

        # Fallback: use filename
        return Path(self.jar_path).stem.lower().replace('-', '_').replace(' ', '_')

    def get_model_from_blockstate(self, blockstate: dict) -> Optional[str]:
        """Extract model path from blockstate definition."""
        try:
            if 'variants' in blockstate:
                variants = blockstate['variants']
                # Get first variant
                first_key = next(iter(variants))
                variant = variants[first_key]

                # Handle list of variants
                if isinstance(variant, list):
                    variant = variant[0]

                return variant.get('model')

            elif 'multipart' in blockstate:
                # Get first part
                multipart = blockstate['multipart']
                if len(multipart) > 0:
                    apply_data = multipart[0].get('apply', {})
                    if isinstance(apply_data, list):
                        apply_data = apply_data[0]
                    return apply_data.get('model')
        except Exception as e:
            self.log(f"Error parsing blockstate: {e}")

        return None

    def collect_model_textures(
        self,
        jar: zipfile.ZipFile,
        model_path: str,
        visited: Optional[Set[str]] = None
    ) -> Dict[str, str]:
        """Collect all textures from model and its parents."""
        if visited is None:
            visited = set()

        if not model_path or model_path in visited:
            return {}

        visited.add(model_path)

        # Parse namespace
        if ':' in model_path:
            namespace, path = model_path.split(':', 1)
        else:
            namespace = 'minecraft'
            path = model_path

        # Construct model file path
        model_file = f'assets/{namespace}/models/{path}.json'

        if model_file not in jar.namelist():
            return {}

        try:
            model = json.loads(jar.read(model_file))
        except Exception as e:
            self.log(f"Failed to parse model {model_file}: {e}")
            return {}

        # Collect textures from parent first (so child can override)
        textures = {}
        if 'parent' in model:
            parent_textures = self.collect_model_textures(jar, model['parent'], visited)
            textures.update(parent_textures)

        # Update with current model textures
        if 'textures' in model:
            textures.update(model['textures'])

        return textures

    def resolve_texture_variable(self, textures: Dict[str, str], texture_path: str, depth: int = 0) -> Optional[str]:
        """Resolve texture variable references like #cross or #particle."""
        if depth > 10:  # Prevent infinite loops
            return None

        if not texture_path:
            return None

        # If texture starts with #, it's a variable reference
        if texture_path.startswith('#'):
            var_name = texture_path[1:]  # Remove the #
            if var_name in textures:
                # Recursively resolve in case the variable points to another variable
                return self.resolve_texture_variable(textures, textures[var_name], depth + 1)
            return None

        # It's a real texture path
        return texture_path

    def extract_texture_from_model(
        self,
        jar: zipfile.ZipFile,
        model_path: str,
        visited: Optional[Set[str]] = None
    ) -> Optional[str]:
        """Extract texture path from model, resolving parent models and texture variables."""
        # Collect all textures from model hierarchy
        textures = self.collect_model_textures(jar, model_path, visited)

        if not textures:
            return None

        # Priority order for top-down view
        for key in ['top', 'up', 'all', 'north', 'side', 'texture', 'particle', 'cross']:
            if key in textures:
                resolved = self.resolve_texture_variable(textures, textures[key])
                if resolved:
                    # Remove namespace if present
                    if ':' in resolved:
                        return resolved.split(':', 1)[1]
                    return resolved

        # Try to resolve any texture
        for texture_path in textures.values():
            resolved = self.resolve_texture_variable(textures, texture_path)
            if resolved and not resolved.startswith('#'):
                if ':' in resolved:
                    return resolved.split(':', 1)[1]
                return resolved

        return None

    def calculate_average_color(self, png_data: bytes) -> Optional[Dict[str, int]]:
        """Calculate average color of PNG image, considering alpha."""
        try:
            im = Image.open(BytesIO(png_data))

            # Check for animation metadata
            png_meta_path = None  # We'll handle this if needed

            # Handle animated textures by taking first frame
            if im.height > im.width:
                # Likely animated (vertical strip)
                im = im.crop((0, 0, im.width, im.width))

            data = list(im.convert('RGBA').getdata())

            a_sum = sum(a for r, g, b, a in data)
            if a_sum == 0:
                return None

            r = sum(r * a for r, g, b, a in data) / a_sum
            g = sum(g * a for r, g, b, a in data) / a_sum
            b = sum(b * a for r, g, b, a in data) / a_sum

            return {'r': int(r), 'g': int(g), 'b': int(b)}
        except Exception as e:
            self.log(f"Failed to calculate color: {e}")
            return None

    def extract_blockstates(self) -> Dict[str, dict]:
        """Extract all blockstates and their textures from the JAR."""
        blocks = {}

        try:
            with zipfile.ZipFile(self.jar_path, 'r') as z:
                blockstate_prefix = f'assets/{self.mod_id}/blockstates/'

                for file_path in z.namelist():
                    if file_path.startswith(blockstate_prefix) and file_path.endswith('.json'):
                        block_name = Path(file_path).stem
                        block_id = f"{self.mod_id}:{block_name}"

                        try:
                            blockstate = json.loads(z.read(file_path))
                            model_path = self.get_model_from_blockstate(blockstate)

                            if model_path:
                                texture_path = self.extract_texture_from_model(z, model_path)

                                if texture_path:
                                    blocks[block_id] = {
                                        'texture': texture_path,
                                        'blockstate_file': file_path
                                    }
                        except Exception as e:
                            self.log(f"Error processing blockstate {file_path}: {e}")

        except Exception as e:
            print(f"Error reading JAR {self.jar_path}: {e}")

        return blocks

    def extract_textures_and_colors(self) -> Tuple[Dict, Dict]:
        """Extract PNG textures and calculate colors."""
        extracted_textures = {}
        colors = {}

        try:
            with zipfile.ZipFile(self.jar_path, 'r') as z:
                for block_id, info in self.blocks.items():
                    texture_path = info.get('texture')
                    if not texture_path:
                        continue

                    # Construct PNG path
                    png_path = f'assets/{self.mod_id}/textures/{texture_path}.png'

                    if png_path not in z.namelist():
                        self.log(f"Texture not found: {png_path}")
                        continue

                    try:
                        png_data = z.read(png_path)

                        # Save texture to output
                        out_path = self.output_dir / 'textures' / self.mod_id / f'{texture_path}.png'
                        out_path.parent.mkdir(parents=True, exist_ok=True)
                        out_path.write_bytes(png_data)

                        # Calculate color
                        color = self.calculate_average_color(png_data)
                        if color:
                            colors[block_id] = color
                            extracted_textures[block_id] = f'{self.mod_id}/{texture_path}'

                    except Exception as e:
                        self.log(f"Error extracting texture {png_path}: {e}")

        except Exception as e:
            print(f"Error processing textures: {e}")

        return extracted_textures, colors

    def generate_blocks_json(self) -> Dict:
        """Generate blocks.json format for mod blocks."""
        result = {}

        for block_id, info in self.blocks.items():
            texture = info.get('texture')
            if texture:
                result[block_id] = {
                    'texture': f'{self.mod_id}/{texture}'
                }
            else:
                result[block_id] = {}

        return result

    def extract(self) -> bool:
        """Main extraction process."""
        print(f"Processing {Path(self.jar_path).name}...")

        # Get mod ID
        self.mod_id = self.get_mod_id()
        if not self.mod_id:
            print(f"  Failed to determine mod ID for {self.jar_path}")
            return False

        print(f"  Mod ID: {self.mod_id}")

        # Extract blockstates
        self.blocks = self.extract_blockstates()
        print(f"  Found {len(self.blocks)} blocks")

        if not self.blocks:
            return False

        # Extract textures and calculate colors
        extracted_textures, self.colors = self.extract_textures_and_colors()
        print(f"  Extracted {len(extracted_textures)} textures")

        # Generate blocks.json for this mod
        blocks_json = self.generate_blocks_json()

        # Save individual mod data
        mod_dir = self.output_dir / 'mods'
        mod_dir.mkdir(parents=True, exist_ok=True)

        with open(mod_dir / f'{self.mod_id}.json', 'w') as f:
            json.dump(blocks_json, f, indent=2)

        # Save colors separately
        if self.colors:
            with open(mod_dir / f'{self.mod_id}_colors.json', 'w') as f:
                json.dump(self.colors, f, indent=2, sort_keys=True)

        return True


def merge_mod_data(output_dir: Path, mod_ids: List[str]):
    """Merge all mod data into combined blocks.json and colors.json."""
    all_blocks = {}
    all_colors = {}

    mod_dir = output_dir / 'mods'

    for mod_id in mod_ids:
        mod_file = mod_dir / f'{mod_id}.json'
        if mod_file.exists():
            with open(mod_file) as f:
                mod_blocks = json.load(f)
                all_blocks.update(mod_blocks)

        colors_file = mod_dir / f'{mod_id}_colors.json'
        if colors_file.exists():
            with open(colors_file) as f:
                mod_colors = json.load(f)
                all_colors.update(mod_colors)

    # Save combined blocks.json
    with open(output_dir / 'blocks.json', 'w') as f:
        json.dump(all_blocks, f, indent=2, sort_keys=True)

    # Save combined colors.json
    if all_colors:
        with open(output_dir / 'colors.json', 'w') as f:
            json.dump(all_colors, f, indent=2, sort_keys=True)

    print(f"\nGenerated {output_dir / 'blocks.json'} with {len(all_blocks)} blocks")
    print(f"Generated {output_dir / 'colors.json'} with {len(all_colors)} colors")


def main():
    parser = argparse.ArgumentParser(description='Extract blocks and textures from Minecraft mods')
    parser.add_argument('--mod', help='Single JAR file to process')
    parser.add_argument('--mods-dir', help='Directory containing mod JAR files')
    parser.add_argument('--output', required=True, help='Output directory')
    parser.add_argument('--merge', action='store_true', help='Merge all mods into combined files')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')
    parser.add_argument('--limit', type=int, help='Limit number of mods to process (for testing)')

    args = parser.parse_args()

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    jar_files = []

    if args.mod:
        jar_files = [args.mod]
    elif args.mods_dir:
        mods_dir = Path(args.mods_dir)
        jar_files = sorted(mods_dir.glob('*.jar'))
    else:
        print("Error: Either --mod or --mods-dir must be specified")
        sys.exit(1)

    if args.limit:
        jar_files = jar_files[:args.limit]

    print(f"Found {len(jar_files)} mod(s) to process\n")

    successful_mods = []

    for jar_file in jar_files:
        extractor = ModExtractor(str(jar_file), str(output_dir), args.verbose)
        if extractor.extract():
            successful_mods.append(extractor.mod_id)
        print()

    if args.merge and successful_mods:
        print("Merging mod data...")
        merge_mod_data(output_dir, successful_mods)

    print(f"\nSuccessfully processed {len(successful_mods)} mod(s)")
    print(f"Output written to: {output_dir}")


if __name__ == '__main__':
    main()
