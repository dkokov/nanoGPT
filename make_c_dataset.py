"""Събира чист C код от няколко проекта в input.txt за nanoGPT.

Пуска се от главната папка на nanoGPT:
    python make_c_dataset.py                 # пише data/c_mix/input.txt
    python make_c_dataset.py --out data/xyz  # друга папка

Проектите се свалят веднъж в ../sources и после се ползват наново.
"""
import argparse
import hashlib
import os
import random
import re
import shutil
import subprocess

REPOS = [
    # учебни програми
    ("TheAlgorithms-C", "https://github.com/TheAlgorithms/C"),
    ("k-and-r",         "https://github.com/KushalP/k-and-r"),
    ("knr",             "https://github.com/codybartfast/knr"),
    ("exercism-c",      "https://github.com/exercism/c"),
    # малки, изчистени библиотеки и програми
    ("c-algorithms",    "https://github.com/fragglet/c-algorithms"),
    ("cJSON",           "https://github.com/DaveGamble/cJSON"),
    ("genann",          "https://github.com/codeplea/genann"),
    ("kilo",            "https://github.com/antirez/kilo"),
    ("linenoise",       "https://github.com/antirez/linenoise"),
    ("chibicc",         "https://github.com/rui314/chibicc"),
    # малки библиотеки в стил C89, често по един файл
    ("vurtun-lib",      "https://github.com/vurtun/lib"),
    ("mattias-libs",    "https://github.com/mattiasgustavsson/libs"),
    ("c89str",          "https://github.com/mackron/c89str"),
    ("c89atomic",       "https://github.com/mackron/c89atomic"),
    ("arena",           "https://github.com/tsoding/arena"),
    ("parson",          "https://github.com/kgabis/parson"),
    ("inih",            "https://github.com/benhoyt/inih"),
    ("practice-in-c89", "https://github.com/lross2k/practice-in-c89"),
    # по-големи проекти в класически C
    ("miniz",           "https://github.com/richgel999/miniz"),
    ("zlib",            "https://github.com/madler/zlib"),
    ("lua",             "https://github.com/lua/lua"),
    # само една папка от проекта (трети елемент)
    ("sqlite",          "https://github.com/sqlite/sqlite",      "src"),
    ("expat",           "https://github.com/libexpat/libexpat",  "expat/lib"),
]

SOURCES_DIR = "../sources"
MAX_FILE_BYTES = 300 * 1024   # по-големите файлове се пропускат
MAX_HEX = 1000                # файл с повече 0x... числа е главно данни, не код
MIN_LINES = 15                # по-кратките също
SKIP_DIRS = {"unity", "test-framework", "vendor", "third_party", "thirdparty", "deps"}  # чужд, вграден код

LICENSE_WORDS = [
    "copyright", "permission is hereby granted", "redistribution and use",
    "general public license", "mit license", "apache license",
    "all rights reserved", "without warranty", "spdx-license",
]


def clone_repos():
    os.makedirs(SOURCES_DIR, exist_ok=True)
    for name, url, *_ in REPOS:
        target = os.path.join(SOURCES_DIR, name)
        if os.path.exists(target):
            print(f"  {name}: вече е свален")
            continue
        print(f"  {name}: свалям...")
        r = subprocess.run(["git", "clone", "--depth", "1", url, target],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(f"  {name}: ГРЕШКА\n{r.stderr.strip()}")


def has_license(text):
    low = text.lower()
    return any(w in low for w in LICENSE_WORDS)


def remove_license_header(code):
    """Маха коментара в началото на файла, но само ако е лиценз."""
    # /* ... */ в началото
    m = re.match(r"\s*/\*[\s\S]*?\*/\s*", code)
    if m and has_license(m.group(0)):
        return code[m.end():]
    # поредица от // редове в началото
    lines = code.split("\n")
    i = 0
    while i < len(lines) and (lines[i].strip().startswith("//") or lines[i].strip() == ""):
        i += 1
    if i > 0 and has_license("\n".join(lines[:i])):
        return "\n".join(lines[i:])
    return code


def clean(code):
    code = code.replace("\r\n", "\n")
    code = remove_license_header(code)
    code = code.encode("ascii", "ignore").decode()             # само ASCII
    code = "".join(c for c in code if c in "\t\n" or " " <= c <= "~")
    code = re.sub(r"[ \t]+\n", "\n", code)                     # интервали в края на реда
    code = re.sub(r"\n{3,}", "\n\n", code)                     # най-много 1 празен ред
    return code.strip() + "\n"


def collect():
    files, seen = [], set()
    stats = {}
    for name, _, *sub in REPOS:
        root_dir = os.path.join(SOURCES_DIR, name, *sub)
        if not os.path.isdir(root_dir):
            continue
        for root, dirs, names in os.walk(root_dir):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS]
            for fn in names:
                if not fn.endswith((".c", ".h")):
                    continue
                path = os.path.join(root, fn)
                if os.path.getsize(path) > MAX_FILE_BYTES:
                    continue
                with open(path, encoding="utf-8", errors="ignore") as f:
                    code = clean(f.read())
                if code.count("\n") < MIN_LINES:
                    continue
                if len(re.findall(r"0x[0-9A-Fa-f]+", code)) > MAX_HEX:   # таблици с данни
                    continue
                h = hashlib.md5(code.encode()).hexdigest()
                if h in seen:                                  # еднакъв файл вече е взет
                    continue
                seen.add(h)
                files.append(code)
                n, c = stats.get(name, (0, 0))
                stats[name] = (n + 1, c + len(code))
    return files, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/c_mix")
    args = ap.parse_args()

    print("1. Сваляне на проектите")
    clone_repos()

    print("\n2. Събиране и почистване")
    files, stats = collect()
    random.seed(1337)
    random.shuffle(files)          # иначе последните 10% (val) щяха да са от един проект

    os.makedirs(args.out, exist_ok=True)
    out_txt = os.path.join(args.out, "input.txt")
    with open(out_txt, "w") as f:
        f.write("\n".join(files))

    prep = os.path.join(args.out, "prepare.py")
    if not os.path.exists(prep) and os.path.exists("data/shakespeare_char/prepare.py"):
        shutil.copy("data/shakespeare_char/prepare.py", prep)

    total = sum(c for _, c in stats.values())
    print(f"\n{'проект':18} {'файлове':>8} {'символи':>12} {'дял':>6}")
    for name, (n, c) in sorted(stats.items(), key=lambda x: -x[1][1]):
        print(f"{name:18} {n:8} {c:12,} {c / total:6.1%}")
    print(f"{'ОБЩО':18} {len(files):8} {total:12,}")
    print(f"\nЗаписано в {out_txt}")
    print(f"Следва: python {prep}")


if __name__ == "__main__":
    main()