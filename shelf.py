#!/usr/bin/env python3
"""shelf.py - full-text search over your own folder of books and notes, offline.

One file, Python 3.9 or newer, standard library only (SQLite with FTS5, which
comes with almost every Python). Nothing is sent anywhere; your books are only read.

  shelf.py add FOLDER                    read all .txt .md .html files into the shelf
  shelf.py find "words" [--n 5] [--json] the best passages, with the book they come from
  shelf.py books                         what is on the shelf

Run add again after you change something: only new and changed books are read,
and books that are gone from the folder are taken off the shelf.
The shelf is one file, ./shelf.db (or put --db FILE before the command). It finds words, not meanings:
"car" does not find "automobile".
"""
import argparse, html, json, os, re, sqlite3, sys

KINDS = (".txt", ".md", ".html", ".htm")
STOP = set("a an and are as at be by can do does for from how i in is it me my of on or that the this to was what when where which who why will with you your".split())
SCHEMA = """
CREATE TABLE IF NOT EXISTS books(id INTEGER PRIMARY KEY, folder TEXT, path TEXT UNIQUE, title TEXT, mtime REAL, size INTEGER);
CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(body, book UNINDEXED, part UNINDEXED, tokenize='porter unicode61');
"""


def open_shelf(path, make=False):
    if not make and not os.path.isfile(path):
        raise SystemExit("There is no shelf yet (%s). Start with: shelf.py add FOLDER" % path)
    c = sqlite3.connect(path, timeout=10)
    try:
        c.executescript(SCHEMA)
    except sqlite3.OperationalError as e:
        raise SystemExit("This Python has no full-text search (%s). Try another Python 3." % e)
    return c


def plain(text, path):
    if path.lower().endswith((".html", ".htm")):
        text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
        text = re.sub(r"(?i)</?(p|div|h[1-6]|li|br|tr)\b[^>]*>", "\n\n", text)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return text.replace("\r\n", "\n")


def title_of(raw, text, path):
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw) if path.lower().endswith((".html", ".htm")) else re.search(r"(?m)^#\s+(.+)$", text)
    name = " ".join(html.unescape(m.group(1)).split()) if m else ""
    return name[:150] or os.path.splitext(os.path.basename(path))[0].replace("_", " ").replace("-", " ")


def split(text, target=700, hard=1100):
    """Whole paragraphs together up to about target letters; a longer paragraph is cut at the end of a sentence."""
    out, cur = [], ""
    for p in (" ".join(x.split()) for x in re.split(r"\n\s*\n", text)):
        while len(p) > hard:
            cut = p.rfind(". ", target // 2, hard)
            cut = cut + 1 if cut > 0 else p.rfind(" ", target // 2, hard)
            cut = cut if cut > 0 else hard
            if cur:
                out.append(cur)
                cur = ""
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if not p:
            continue
        if cur and len(cur) + len(p) > target:
            out.append(cur)
            cur = p
        else:
            cur = (cur + "\n" + p).strip()
    return out + ([cur] if cur else [])


def add(db, folder):
    folder = os.path.realpath(folder)
    if not os.path.isdir(folder):
        raise SystemExit("There is no folder %s" % folder)
    c = open_shelf(db, make=True)
    known = {p: (i, m, s) for i, p, m, s in c.execute("SELECT id, path, mtime, size FROM books WHERE folder=?", (folder,))}
    seen, new, same, bad = set(), 0, 0, 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            path = os.path.join(root, name)
            if name.startswith(".") or not name.lower().endswith(KINDS) or os.path.islink(path):
                continue
            try:
                st = os.stat(path)
                if path in known and known[path][1:] == (st.st_mtime, st.st_size):
                    seen.add(path)
                    same += 1
                    continue
                with open(path, encoding="utf-8", errors="replace") as f:
                    raw = f.read()
            except OSError as e:
                print("could not read %s (%s)" % (path, e.strerror))
                seen.add(path)               # keep what we knew about it
                bad += 1
                continue
            seen.add(path)
            text = plain(raw, path)
            with c:                              # one book at a time: all of it or nothing
                old = c.execute("SELECT id FROM books WHERE path=?", (path,)).fetchone()
                if old:
                    c.execute("DELETE FROM passages WHERE book=?", old)
                    c.execute("DELETE FROM books WHERE id=?", old)
                book = c.execute("INSERT INTO books(folder, path, title, mtime, size) VALUES(?,?,?,?,?)",
                                 (folder, path, title_of(raw, text, path), st.st_mtime, st.st_size)).lastrowid
                c.executemany("INSERT INTO passages(body, book, part) VALUES(?,?,?)", ((b, book, n) for n, b in enumerate(split(text), 1)))
            new += 1
    gone = [v[0] for p, v in known.items() if p not in seen]
    with c:
        for i in gone:
            c.execute("DELETE FROM passages WHERE book=?", (i,))
            c.execute("DELETE FROM books WHERE id=?", (i,))
    c.close()
    return {"read": new, "unchanged": same, "gone": len(gone), "failed": bad}


def find(db, question, n=5):
    """Best passages first. Each: title, path, part, text, all_words (True when every word of the question is in it)."""
    words = [w for w in re.findall(r"\w+", question.lower()) if w not in STOP] or re.findall(r"\w+", question.lower())
    words = list(dict.fromkeys(words))[:16]
    if not words:
        return []
    c = open_shelf(db)
    out, used = [], set()
    try:
        for joiner in (" AND ", " OR "):         # passages with all the words first, then the ones with some of them
            q = joiner.join('"%s"' % w for w in words)
            for rid, body, part, title, path in c.execute(
                    "SELECT p.rowid, p.body, p.part, b.title, b.path FROM passages p JOIN books b ON b.id = p.book "
                    "WHERE passages MATCH ? ORDER BY bm25(passages) LIMIT ?", (q, n)):
                if rid not in used and len(out) < n:
                    used.add(rid)
                    out.append({"title": title, "path": path, "part": part, "text": body, "all_words": joiner == " AND "})
    finally:
        c.close()
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="shelf.py", description="Search your own books and notes, offline.")
    p.add_argument("--db", default="shelf.db")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("add", help="read a folder").add_argument("folder")
    f = sub.add_parser("find", help="search")
    f.add_argument("words")
    f.add_argument("--n", type=int, default=5)
    f.add_argument("--json", action="store_true")
    sub.add_parser("books", help="list the books")
    a = p.parse_args(argv)
    if a.cmd == "add":
        r = add(a.db, a.folder)
        print("%(read)d read, %(unchanged)d unchanged, %(gone)d gone, %(failed)d failed" % r)
        return 1 if r["failed"] else 0
    if a.cmd == "books":
        c = open_shelf(a.db)
        for title, path, n in c.execute("SELECT title, path, (SELECT count(*) FROM passages WHERE book = books.id) FROM books ORDER BY title"):
            print("%s  (%d passage%s)  %s" % (title, n, "" if n == 1 else "s", path))
        c.close()
        return 0
    hits = find(a.db, a.words, max(1, a.n))
    if a.json:
        print(json.dumps(hits, ensure_ascii=False, indent=1))
    elif not hits:
        print("Nothing on the shelf about that.")
    else:
        for i, h in enumerate(hits, 1):
            print("%d. %s, passage %d%s\n%s\n" % (i, h["title"], h["part"], "" if h["all_words"] else "  (only some of the words)", h["text"]))
    return 0 if hits else 1


if __name__ == "__main__":
    sys.exit(main())
