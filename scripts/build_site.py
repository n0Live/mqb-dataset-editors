#!/usr/bin/env python3
"""Собирает _site для GitHub Pages и проверяет его.

Что делает:
  1. Читает projects.json и проверяет, что у каждого проекта есть <path>/index.html.
  2. Копирует index.html и папки проектов в _site (ничего лишнего).
  3. Проверяет, что в _site нет датасетов, прошивок, логов и заметок.
  4. Проверяет относительные ссылки href/src во всех HTML (абсолютные и шаблонные пропускаются).
  5. Проверяет, что главная страница ссылается на каждый проект.

Только стандартная библиотека. Запуск: python3 scripts/build_site.py
"""
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"

# В публикуемых папках допустимы только эти расширения.
ALLOWED_EXT = {".html", ".svg", ".ico", ".png", ".css", ".js", ".json", ".webmanifest", ".txt"}
ALLOWED_NAMES = {".nojekyll"}
# Явный запрет: датасеты, прошивки, архивы, логи, заметки.
FORBIDDEN_EXT = {".xml", ".zip", ".frf", ".odx", ".bin", ".hex", ".7z", ".rar", ".log", ".md"}

errors = []


def fail(msg):
    errors.append(msg)


def main():
    cfg = json.loads((ROOT / "projects.json").read_text(encoding="utf-8"))
    projects = cfg["projects"]

    if (ROOT / "index.html").is_file() is False:
        fail("нет index.html (главная страница)")

    for p in projects:
        idx = ROOT / p["path"] / "index.html"
        if not idx.is_file():
            fail(f"проект {p['id']}: нет {p['path']}/index.html")

    if errors:
        return report()

    if SITE.exists():
        shutil.rmtree(SITE)
    SITE.mkdir()
    shutil.copy2(ROOT / "index.html", SITE / "index.html")
    (SITE / ".nojekyll").write_text("", encoding="utf-8")
    ver = ROOT / "versions.json"
    if ver.is_file():
        shutil.copy2(ver, SITE / "versions.json")
        try:
            data = json.loads(ver.read_text(encoding="utf-8-sig"))
            for p in projects:
                t = (data.get(p["id"]) or {}).get("updated", "")
                if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", t):
                    print(f"Предупреждение: в versions.json нет даты для {p['id']}")
        except ValueError as e:
            fail(f"versions.json не разобрать: {e}")
    else:
        print("Предупреждение: нет versions.json, даты обновления не будут показаны")
    for p in projects:
        shutil.copytree(ROOT / p["path"], SITE / p["path"])

    # Содержимое _site: только разрешённые типы файлов.
    for f in sorted(SITE.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(SITE)
        ext = f.suffix.lower()
        if f.name in ALLOWED_NAMES:
            continue
        if ext in FORBIDDEN_EXT:
            fail(f"запрещённый файл на сайте: {rel} (датасеты, прошивки, логи и заметки не публикуются)")
        elif ext not in ALLOWED_EXT:
            fail(f"неожиданный тип файла на сайте: {rel}")

    # Ссылки в HTML.
    attr = re.compile(r'\b(?:href|src)\s*=\s*"([^"]*)"', re.I)
    for html in sorted(SITE.rglob("*.html")):
        text = html.read_text(encoding="utf-8", errors="replace")
        for raw in attr.findall(text):
            ref = raw.strip()
            if (not ref or ref.startswith(("#", "data:", "mailto:", "javascript:", "http://", "https://", "//"))
                    or "$" in ref or "{" in ref or "+" in ref):
                continue
            path = unquote(urlsplit(ref).path)
            if not path:
                continue
            target = (SITE / path.lstrip("/")) if path.startswith("/") else (html.parent / path)
            target = target.resolve()
            if SITE.resolve() not in target.parents and target != SITE.resolve():
                fail(f"{html.relative_to(SITE)}: ссылка выходит за пределы сайта: {ref}")
                continue
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                fail(f"{html.relative_to(SITE)}: битая ссылка: {ref}")

    # Главная должна вести на каждый проект.
    home = (SITE / "index.html").read_text(encoding="utf-8")
    for p in projects:
        if not re.search(r'href="%s/(?:[#?][^"]*)?"' % re.escape(p["path"]), home):
            fail(f"index.html не ссылается на проект {p['id']} ({p['path']}/)")

    return report()


def report():
    if errors:
        print("Сборка не прошла:")
        for e in errors:
            print("  -", e)
        return 1
    total = 0
    for f in sorted(SITE.rglob("*")):
        if f.is_file():
            size = f.stat().st_size
            total += size
            print(f"  {f.relative_to(SITE)}  {size / 1024:.0f} КБ")
    print(f"Готово: {SITE.name}/, всего {total / 1024 / 1024:.1f} МБ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
