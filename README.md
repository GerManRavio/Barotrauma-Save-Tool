# Barotrauma Save Tool (`baro_save.py`)

![Python](https://shields.io)
![Dependencies](https://shields.io)

A zero-dependency CLI utility to unpack and repack **Barotrauma** `.save` campaign archives with 1:1 binary and compression fidelity.

Tested on Barotrauma `v1.15.40.0 (ReleaseLinux, branch release/dlc-hotfix-2, revision dc101808c1)`

## Quick Start

```bash
chmod +x baro_save.py

# Unpack a save file (including editable .sub.xml files)
./baro_save.py unpack "Campaign.save" ./unpacked --subs

# Repack after editing
./baro_save.py pack ./unpacked "Campaign_edited.save" --subs
```

## How It Works

Barotrauma `.save` files are GZip-compressed binary containers bundling `gamesession.xml` alongside one or more `.sub` submarine files (each individually GZipped).

`baro_save.py` extracts every entry into a working folder, saves their exact sequence in `_manifest.json`, and rebuilds the archive using Barotrauma's exact UTF-16LE framing and `zlib` level-6 compression.

## Commands

### `unpack`
Extracts all entries from a `.save` archive into a directory.

```bash
./baro_save.py unpack <save_file> <out_dir> [--subs]
```

| Argument / Flag | Description |
| :--- | :--- |
| `save_file` | Path to the input `.save` file |
| `out_dir` | Destination directory for extracted files |
| `--subs` | Also decompress `.sub` files into plain `.sub.xml` files |

### `pack`
Rebuilds a `.save` archive from an unpacked directory.

```bash
./baro_save.py pack <in_dir> <save_file> [--subs]
```

| Argument / Flag | Description |
| :--- | :--- |
| `in_dir` | Directory containing `gamesession.xml`, `.sub` files, and `_manifest.json` |
| `save_file` | Path for the output `.save` file |
| `--subs` | Recompress edited `.sub.xml` files back into their `.sub` entries |

## Binary Container Layout

Decompressing the outer GZip stream produces concatenated entries until EOF:

| Offset / Order | Field | Type | Size | Description |
| :--- | :--- | :--- | :--- | :--- |
| 1 | **Filename Length** | `Int32` (LE) | `4 B` | Character count (`N`) of the filename |
| 2 | **Filename** | `UTF-16LE` | `N * 2 B` | Entry name (`gamesession.xml`, `Dugong.sub`, etc.) |
| 3 | **Payload Length** | `Int32` (LE) | `4 B` | Byte size (`M`) of the embedded file |
| 4 | **Payload** | `byte[M]` | `M B` | UTF-8 XML (`gamesession.xml`) or GZipped XML (`.sub`) |

> [!CAUTION]
> **Back up your saves before editing.** Always copy both `<SaveName>.save` and `<SaveName>_CharacterData.xml` before overwriting anything, and remove temporary folders from Barotrauma's save directory before launching the game.
