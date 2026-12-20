# review/: the rendered knowledge review

A read-only web copy of the knowledge base (all incident and check cards) for the user's light domain review at each
milestone (brief decision 7). It is published as the artifact "ranRCA knowledge review". Nothing in the engine reads
this folder.

| File | What it does | Its purpose in ranRCA |
|---|---|---|
| `index.html` | Self-contained page that loads the two JSON files and renders every card with search and filters | The review page itself |
| `cards.json` | Every incident and check card: front matter fields plus the Markdown body. Generated | The data the page shows |
| `meta.json` | Counts and provenance (commit, date, dictionary sizes). Generated | Tells the reviewer which version of the knowledge they are reading |

To refresh: `python3 tools/build_review.py`, then republish the folder. Do not edit the JSON files by hand.
