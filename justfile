set shell := ["bash", "-lc"]

default:
  @just --list

scan DIR:
  ./find_dupe_images.py "{{DIR}}"

trash DIR:
  ./find_dupe_images.py "{{DIR}}" --delete --trash-dir "{{DIR}}/.dupe_trash" --prefer-birthtime

delete DIR:
  ./find_dupe_images.py "{{DIR}}" --delete
