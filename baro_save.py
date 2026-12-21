#!/usr/bin/env python3
"""
Barotrauma .save archive tool.

Binary layout of the outer GZip-decompressed stream:
  Repeated until EOF:
    [4 bytes]  Int32 little-endian: character count of the filename
    [N*2 bytes] UTF-16LE encoded filename (e.g., "gamesession.xml", "Dugong.sub")
    [4 bytes]  Int32 little-endian: byte size of the file payload
    [M bytes]  Raw file payload (UTF-8 XML for gamesession.xml, GZipped XML for .sub)
"""

import argparse
import gzip
import json
import os
import struct
import zlib

# Barotrauma uses .NET's Optimal compression level, which maps to zlib level 6.
# wbits=31 tells zlib to write a standard RFC 1952 GZip header and trailer.
ZLIB_LEVEL = 6
ZLIB_GZIP_WBITS = 31


def format_size(num_bytes: int) -> str:
    """Return a human-readable byte size string (e.g., '741,812 Bi (724.4 KiB)')."""
    if num_bytes < 1024:
        return f"{num_bytes:,} Bi"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes:,} Bi ({num_bytes / 1024:.1f} KiB)"
    return f"{num_bytes:,} Bi ({num_bytes / (1024 * 1024):.2f} MiB)"


def gzip_compress_bytes(data: bytes) -> bytes:
    """Compress raw bytes into a GZip stream matching .NET GZipStream output."""
    compressor = zlib.compressobj(ZLIB_LEVEL, zlib.DEFLATED, ZLIB_GZIP_WBITS)
    return bytes(compressor.compress(data) + compressor.flush())


def unpack(save_path: str, out_dir: str, unpack_subs: bool = False) -> None:
    """Decompress a .save file and extract all embedded entries into out_dir."""
    os.makedirs(out_dir, exist_ok=True)

    # 1. Decompress the outer GZip container into memory
    with gzip.open(save_path, "rb") as f:
        raw_stream = f.read()

    offset = 0
    stream_size = len(raw_stream)
    manifest: list[str] = []

    print(f"Unpacking '{save_path}' ({format_size(stream_size)} decompressed)...\n")

    # 2. Walk the length-prefixed entries sequentially until the end of the stream
    while offset < stream_size:
        # Read 4-byte character length of the UTF-16LE filename
        name_char_count = struct.unpack_from("<i", raw_stream, offset)[0]
        offset += 4

        # Read UTF-16LE filename (2 bytes per character)
        name_byte_length = name_char_count * 2
        entry_name = raw_stream[offset : offset + name_byte_length].decode("utf-16le")
        offset += name_byte_length

        # Read 4-byte payload length, then slice out the file's raw bytes
        payload_size = struct.unpack_from("<i", raw_stream, offset)[0]
        offset += 4

        payload = raw_stream[offset : offset + payload_size]
        offset += payload_size

        # Write the raw entry to disk
        out_path = os.path.join(out_dir, entry_name)
        with open(out_path, "wb") as out_file:
            out_file.write(payload)

        # Optionally decompress nested GZipped .sub files into plain XML for editing
        if unpack_subs and entry_name.lower().endswith(".sub"):
            xml_path = out_path + ".xml"
            with open(xml_path, "wb") as xml_file:
                xml_file.write(gzip.decompress(payload))

        manifest.append(entry_name)
        print(f"  [{len(manifest):02d}] {entry_name:<28} {format_size(payload_size)}")

    # 3. Save entry order so repacking reproduces the exact archive layout
    manifest_path = os.path.join(out_dir, "_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2)

    print(f"\nDone. Extracted {len(manifest)} files to '{out_dir}/'.")


def pack(in_dir: str, save_path: str, repack_subs: bool = False) -> None:
    """Repack extracted files from in_dir back into a valid Barotrauma .save file."""
    manifest_path = os.path.join(in_dir, "_manifest.json")

    # Load exact entry order from _manifest.json if present; otherwise scan directory
    if os.path.isfile(manifest_path):
        with open(manifest_path, "r", encoding="utf-8") as mf:
            entries = json.load(mf)
    else:
        entries = sorted(
            filename
            for filename in os.listdir(in_dir)
            if os.path.isfile(os.path.join(in_dir, filename))
            and not filename.startswith("_")
            and not filename.lower().endswith(".sub.xml")
        )

    compressor = zlib.compressobj(ZLIB_LEVEL, zlib.DEFLATED, ZLIB_GZIP_WBITS)
    compressed_archive = bytearray()

    print(f"Packing {len(entries)} entries from '{in_dir}/'...\n")

    for index, entry_name in enumerate(entries, start=1):
        entry_path = os.path.join(in_dir, entry_name)
        edited_sub_xml = entry_path + ".xml"

        # If --subs was passed and an edited .sub.xml exists, re-gzip it into the .sub payload
        if repack_subs and entry_name.lower().endswith(".sub") and os.path.isfile(edited_sub_xml):
            with open(edited_sub_xml, "rb") as xml_file:
                payload = gzip_compress_bytes(xml_file.read())
        else:
            with open(entry_path, "rb") as raw_file:
                payload = raw_file.read()

        # Build the binary frame: [char_len][UTF-16LE name][byte_len][payload]
        encoded_name = entry_name.encode("utf-16le")
        entry_frame = (
            struct.pack("<i", len(entry_name))
            + encoded_name
            + struct.pack("<i", len(payload))
            + payload
        )

        # Feed each entry frame into the GZip stream just like Barotrauma's writer
        compressed_archive += compressor.compress(entry_frame)
        print(f"  [{index:02d}] {entry_name:<28} {format_size(len(payload))}")

    compressed_archive += compressor.flush()

    with open(save_path, "wb") as out_file:
        out_file.write(compressed_archive)

    print(f"\nDone. Wrote '{save_path}' ({format_size(len(compressed_archive))}).")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Unpack and repack Barotrauma .save campaign files."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 'unpack' subcommand
    unpack_cmd = subparsers.add_parser("unpack", help="Extract a .save archive into a folder")
    unpack_cmd.add_argument("save_file", help="Path to the input .save file")
    unpack_cmd.add_argument("out_dir", help="Destination folder for extracted files")
    unpack_cmd.add_argument(
        "--subs",
        action="store_true",
        help="Also decompress .sub files into readable .sub.xml files",
    )

    # 'pack' subcommand
    pack_cmd = subparsers.add_parser("pack", help="Repack a folder back into a .save archive")
    pack_cmd.add_argument("in_dir", help="Folder containing the extracted save files")
    pack_cmd.add_argument("save_file", help="Path for the output .save file")
    pack_cmd.add_argument(
        "--subs",
        action="store_true",
        help="Recompress edited .sub.xml files back into their .sub entries",
    )

    args = parser.parse_args()
    if args.command == "unpack":
        unpack(args.save_file, args.out_dir, unpack_subs=args.subs)
    elif args.command == "pack":
        pack(args.in_dir, args.save_file, repack_subs=args.subs)


if __name__ == "__main__":
    main()
