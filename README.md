# CocoonWeight — complete Full-stack app command-line tool example app

Want to run your own command-line tool without paying for SaaS? **CocoonWeight** is a free, Apache-2.0-licensed Full-stack app project that you can clone and self-host today. CocoonWeight is a single-file, standard-library-only Python command-line tool that lets a silkworm rearer register rearing batches and their trays, log cocoon yield per tray, and record temperature and humidity notes…. Every CocoonWeight feature — every screen, every seed record — is here. [Open CocoonWeight on cenius.ai](https://cenius.ai/marketplace/p/cocoonweight?ref=gh&utm_campaign=cocoonweight-webapp) to modify it without writing code.


[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) ![Stack](https://img.shields.io/badge/Stack-Full--stack%20app-3b82f6) [![Built with cenius.ai](https://img.shields.io/badge/Built%20with-cenius.ai-8b5cf6)](https://cenius.ai)

[![Open in cenius.ai](https://img.shields.io/badge/▶%20Open%20%26%20edit%20in-cenius.ai-8b5cf6?style=for-the-badge)](https://cenius.ai/marketplace/p/cocoonweight?ref=gh&utm_campaign=cocoonweight-webapp)

> **▶ [Open & edit in cenius.ai](https://cenius.ai/marketplace/p/cocoonweight?ref=gh&utm_campaign=cocoonweight-webapp)** — one click to an editable workspace: describe changes in plain English, get an instant preview, one-click deploy and host. Modifications made on the platform come with full rebrand & relicense rights.

_Local clone? See [Quick start](#quick-start) below. cenius.ai is the zero-setup path._

## Demo

![CocoonWeight demo — command-line tool built with Full-stack app](.github/media/hero.gif)

▶ **[Full demo walkthrough](https://cenius.ai/marketplace/p/cocoonweight?ref=gh&utm_campaign=cocoonweight-webapp)** — watch it on the project page · [download MP4](.github/media/demo.mp4)

## Screenshots

<img src=".github/media/shot-1.png" width="32%" alt="CocoonWeight command-line tool screenshot 1"/> <img src=".github/media/shot-2.png" width="32%" alt="CocoonWeight command-line tool screenshot 2"/>

## Quick start

```bash
./install.sh   # installs dependencies + seeds demo data
```

See [`INSTALL.md`](INSTALL.md) for full setup and usage instructions.

## Features

- Batch and tray tracking
- Cocoon yield per tray
- Temperature and humidity notes

## Architecture

Everything runs out of the box: a Full-stack app codebase (26 files). Kick off `./install.sh` to pull packages and seed the database, then the app is up. Top-level layout: `examples/`, `tests/`. See [`INSTALL.md`](INSTALL.md) for complete setup instructions.

## Usage guide

Every example below is a real, copy-pasteable invocation. Hints printed by the tool
show the short form `cocoonweight ...`, which means `python3 cocoonweight.py ...`.

Throughout, `--data PATH` picks a store file for that invocation only; without it the
tool uses `./cocoonweight_data.json`.

---

### 1. Register a rearing batch

```console
$ python3 cocoonweight.py batch add --name Spring-A --start 2026-11-15
created batch "Spring-A" (start 2026-11-15)
next: cocoonweight tray add --batch "Spring-A" --label T1 --count 3
```

The name must be unique, and `--start` must be a real `YYYY-MM-DD` date. Both mistakes
print one line, exit 1 and write nothing:

```console
$ python3 cocoonweight.py batch add --name Spring-A --start 2026-11-20
error: batch "Spring-A" already exists - choose another name
$ echo $?
1

$ python3 cocoonweight.py batch add --name Spring-B --start 20/11/2026
error: start date must be YYYY-MM-DD (got "20/11/2026")
```

List what is registered, with the start date and how many trays each batch has:

```console
$ python3 cocoonweight.py batch list
batches (3)
BATCH     START       TRAYS
────────  ──────────  ─────
Spring-A  2026-11-15      5
Spring-B  2026-12-03      4
Summer-C  2026-12-11      0
```

---

### 2. Register trays

`--count` expands one label into individual trays, one row per physical tray:

```console
$ python3 cocoonweight.py tray add --batch Spring-A --label T1 --count 3
added 3 trays to batch "Spring-A": T1-1 T1-2 T1-3
next: cocoonweight yield add --batch "Spring-A" --tray T1-1 --weight 120
```

_Full guide: [`USAGE.md`](USAGE.md)_

## FAQ

### How do I run CocoonWeight on my own server?

Pull the repo, run `./install.sh`, and you are up — the script installs packages and pre-seeds the database. [`INSTALL.md`](INSTALL.md) covers any platform-specific tweaks.

### Can I rebrand or white-label CocoonWeight?

Rebranding is straightforward under the MIT license — change what you want in the source. Or [open it on cenius.ai](https://cenius.ai/marketplace/p/cocoonweight?ref=gh&utm_campaign=cocoonweight-webapp): the platform handles the changes and grants full rebrand rights on the result.

### Is there a no-code way to modify CocoonWeight?

Describe what you want changed on [cenius.ai](https://cenius.ai/marketplace/p/cocoonweight?ref=gh&utm_campaign=cocoonweight-webapp) — no code editing needed; the platform produces a fresh build you can download and deploy.

### What technologies are in CocoonWeight's stack?

Full-stack app. The full source in this repository is exactly what the app runs. Highlights include cocoon yield per tray.

### What license does CocoonWeight use?

The code is under the Apache-2.0 license, which allows commercial use without restriction. You can build, sell, and deploy it freely. Full text: [LICENSE](LICENSE).

## License & rebranding

Released under the [Apache License 2.0](LICENSE) (© 2026 Cenius AI) — free for personal and commercial use. The Cenius name/logo are trademarks (see NOTICE).

**Need a customized version?** [Remix this app on cenius.ai](https://cenius.ai/marketplace/p/cocoonweight?ref=gh&utm_campaign=cocoonweight-webapp) — modifications made on the platform come with **full rebrand & relicense rights** over your derivative.

## Built with cenius.ai

This entire application — code, design, seeded demo data — was generated on **[cenius.ai](https://cenius.ai)** from a plain-English description.

- 🚀 [Build your own app on cenius.ai](https://cenius.ai)
- 🎛️ [Remix CocoonWeight on the marketplace](https://cenius.ai/marketplace/p/cocoonweight?ref=gh&utm_campaign=cocoonweight-webapp) — open it in a workspace, prompt for changes, and ship your own version.

More open-source apps: [the Cenius-ai catalog](https://github.com/Cenius-ai) · [showcase index](https://github.com/Cenius-ai/showcase)
