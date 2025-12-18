# dupe_images

Small CLI to find (and optionally remove) **duplicate image files by content hash** (byte-for-byte identical).

## What it considers a “duplicate”

Files are grouped by a **content hash**:

- `--hash-algo`: choose algorithm (default `blake2b`, `sha256` also works)

Within each group, the tool keeps one file and marks the rest as duplicates:

- **Default timestamp**: filesystem `mtime`
- **With `--prefer-birthtime` (macOS)**: uses `st_birthtime` when available, falling back to `mtime`
 
**Current behavior**: it keeps the **oldest** file in each group and treats the newer ones as duplicates (to trash/delete).

This is filename-independent: different names like `IMG_51copy.jpeg` and `IMG_0551.jpeg` will still match if the bytes match.

## Install / requirements

- Python 3.9+ (uses only the standard library)
- Optional: [`just`](https://github.com/casey/just) to run the `justfile` recipes

## Usage

### Scan (safe, no changes)

```bash
./find_dupe_images.py "/path/to/images"
```

Or with `just`:

```bash
just scan "/path/to/images"
```

### Trash (recommended “delete” mode)

Moves duplicates into a trash folder (defaults to `DIR/.dupe_trash` in the provided `justfile`).

```bash
just trash "/path/to/images"
```

### Delete (destructive)

Permanently removes duplicates (no trash folder).

```bash
just delete "/path/to/images"
```

## Useful flags

- `--trash-dir DIR`: move duplicates into `DIR` (instead of deleting)
- `--delete`: perform deletion/move (otherwise it only prints what it would do)
- `--dry-run`: force dry-run even if `--delete` is set
- `--prefer-birthtime`: prefer macOS birthtime when available
- `--hash-algo`: hash algorithm (default `blake2b`)
- `--exclude-dir NAME`: exclude any directory with this name (repeatable)
- `--ext .svg`: include additional extension(s) beyond the built-in image list (repeatable)

## Notes / tips

- **Always run a scan first** to sanity-check grouping before deleting.
- If you want to keep the highest-resolution copy, consider adding a size-based rule; this tool currently keeps the newest by timestamp.


