"""Adds the text plugin to an RPG Maker MV or MZ game, or removes it again.

Usage: python install_text_plugin.py "D:/VN/some game" [--remove]
"""

import argparse
import shutil
import stat
import sys
from pathlib import Path

PLUGIN_NAME = "PortableVnText"
PLUGIN_SOURCE = Path(__file__).parent / "game_plugin" / f"{PLUGIN_NAME}.js"
PLUGIN_ENTRY = f'{{"name":"{PLUGIN_NAME}","status":true,"description":"","parameters":{{}}}}'
LIST_END = "\n];"


def find_script_dir(game_dir):
    for candidate in (game_dir / "www" / "js", game_dir / "js"):
        if (candidate / "plugins.js").exists():
            return candidate
    sys.exit(f"No RPG Maker MV or MZ game found in {game_dir}")


def add_entry(plugin_list):
    if PLUGIN_NAME in plugin_list:
        return plugin_list
    before, list_end, after = plugin_list.rpartition(LIST_END)
    if not list_end:
        sys.exit("plugins.js has an unexpected format, so nothing was changed.")
    separator = "\n" if before.rstrip().endswith("[") else ",\n"
    return f"{before}{separator}{PLUGIN_ENTRY}{list_end}{after}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_dir", type=Path)
    parser.add_argument("--remove", action="store_true")
    arguments = parser.parse_args()

    script_dir = find_script_dir(arguments.game_dir)
    plugin_list_path = script_dir / "plugins.js"
    backup_path = script_dir / "plugins.js.before-portable-vn"
    installed_path = script_dir / "plugins" / PLUGIN_SOURCE.name

    if arguments.remove:
        if not backup_path.exists():
            sys.exit("The plugin is not installed in this game.")
        backup_path.replace(plugin_list_path)
        installed_path.unlink(missing_ok=True)
        print("Removed. Restart the game.")
        return

    plugin_list = plugin_list_path.read_bytes().decode("utf-8")
    updated_list = add_entry(plugin_list)
    if not backup_path.exists():
        shutil.copyfile(plugin_list_path, backup_path)
    plugin_list_path.chmod(stat.S_IWRITE)
    plugin_list_path.write_bytes(updated_list.encode("utf-8"))
    shutil.copyfile(PLUGIN_SOURCE, installed_path)
    print("Installed. Restart the game.")


if __name__ == "__main__":
    main()
