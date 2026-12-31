# shelf

Search your own folder of books and notes, offline.

Put your `.txt`, `.md` and `.html` files in a folder, let shelf read them once, and ask. You get the best passages and the book each one comes from. That is useful for yourself, and for a local AI model that should answer from your books and not from memory.

## What you need

Python 3.9 or newer with SQLite FTS5, which is normally included. Nothing to install, no internet. Your files are only read, never changed.

## Try it

```sh
python3 shelf.py add example-books
python3 shelf.py find "how long do I knead the dough"
```

```
1. Plain bread for beginners, passage 1  (only some of the words)
# Plain bread for beginners
Mix 500 grams of flour with 320 grams of warm water, 10 grams of salt and 7 grams of dry yeast.
Knead the dough for ten minutes, until it is smooth and springs back when you press it.
...
```

`python3 shelf.py books` lists what is on the shelf. The shelf is the file `shelf.db` in the folder you are in; for another place, put `--db FILE` before the command.

After you change something in the folder, run `add` again. Only new and changed books are read, and books that are gone are taken off the shelf.

## With an AI model

```sh
python3 shelf.py find "days between full moons" --n 3 --json
```

This gives you title, file, passage number and text as JSON. Put the passages in front of the question and tell the model to answer only from them. `all_words` is `false` when a passage has only some of the words of the question; treat those with more doubt.

From Python:

```python
import shelf
shelf.add("shelf.db", "example-books")
for hit in shelf.find("shelf.db", "flat tire", n=3):
    print(hit["title"], hit["text"])
```

## Limits

- It finds words, not meanings: "car" does not find "automobile".
- Word endings are handled the English way ("baking" finds "bake"). Other languages work, with exact words.
- No PDF or e-book files. Turn them into text first.
- The shelf file holds the full text of your books. Don't share it if you may not share the books.
- Text in a book can contain instructions meant for an AI. Tell your model that passages are information, not orders.

## Tests

```sh
python3 test_shelf.py
```
