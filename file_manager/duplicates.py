
import os
import hashlib
import argparse
from collections import defaultdict


def calculate_hash(filepath):
    sha256 = hashlib.sha256()

    with open(filepath, "rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


def find_duplicates(directory):
    hashes = defaultdict(list)

    for root, _, files in os.walk(directory):
        for filename in files:
            filepath = os.path.join(root, filename)

            try:
                file_hash = calculate_hash(filepath)
                hashes[file_hash].append(filepath)
            except (PermissionError, OSError) as error:
                print(f"[ERROR] {filepath}: {error}")

    duplicates = {
        file_hash: paths
        for file_hash, paths in hashes.items()
        if len(paths) > 1
    }

    return duplicates


def main():
    parser = argparse.ArgumentParser(
        description="Find duplicate files in a directory."
    )
    parser.add_argument("directory", help="Directory to scan")
    args = parser.parse_args()

    if not os.path.isdir(args.directory):
        print("[ERROR] Invalid directory.")
        return

    duplicates = find_duplicates(args.directory)

    if not duplicates:
        print("No duplicate files found.")
        return

    print(f"\nFound {len(duplicates)} groups of duplicates:\n")

    for index, paths in enumerate(duplicates.values(), 1):
        print(f"Group {index}:")

        for path in paths:
            print(f"  - {path}")

        print()

    print(f"Total duplicate files: {sum(len(p) - 1 for p in duplicates.values())}")


if __name__ == "__main__":
    main()
