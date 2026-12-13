# Installing CocoonWeight

CocoonWeight is a single Python file plus a small starter JSON store. There is no
database, no service, no build step and no server to start.

## Prerequisites (system level — never installed by `install.sh`)

| Requirement | Check | Notes |
| --- | --- | --- |
| Python 3.9 or newer | `python3 --version` | standard library only — `argparse`, `json`, `hashlib`, `hmac`, `secrets`, `datetime`, `pathlib`, `tempfile` |
| A POSIX shell | `bash --version` | only to run `install.sh` and `demo.sh` |
| `cp`, `mktemp` | part of coreutils | used by the installer and the demo |

Nothing else is required: no compiler, no `libsqlite3`, no network access at runtime.

## 1. Install project dependencies

```bash
bash install.sh
```

`install.sh` is idempotent, runs as an ordinary user (never `sudo`, never a system
package manager) and does exactly this, then **exits**:

1. verifies the interpreter is Python 3.9+;
2. upgrades `pip`, `setuptools` and `wheel` (a soft step — offline installs continue
   with the versions already present);
3. installs the project dependencies with `pip install -r requirements.txt`
   (pytest — needed only for the test suite);
4. seeds a starter store at `./cocoonweight_data.json` from
   `examples/sample_store.json`, but only when that file does not exist yet, so
   re-running never touches your data;
5. runs an import self-check and prints `cocoonweight --version`.

Prefer to do it by hand? The whole install is:

```bash
python3 -m pip install -r requirements.txt   # optional: pytest, only for the tests
cp examples/sample_store.json cocoonweight_data.json   # optional: starter data
```

## 2. Run it

There is no server and no daemon. Every command is one short-lived process that reads
the store, prints its output and exits:

```bash
python3 cocoonweight.py --help
python3 cocoonweight.py batch list
python3 cocoonweight.py yield report --batch Spring-A
```

Hints printed by the tool abbreviate that as `cocoonweight ...`, meaning the same
invocation with `python3 cocoonweight.py`.

Optional: make it feel like a normal command on your own machine (not required, and
not done by `install.sh` because it writes outside the project):

```bash
alias cocoonweight='python3 /path/to/cocoonweight.py'
```

## 3. Run the tests

```bash
python3 -m pytest
```

Expected: 55 passing tests, no network access. `tests/test_cocoonweight.py` drives the
real CLI in subprocesses against throwaway stores and also runs `demo.sh` once.

## 4. Run the demo

```bash
bash demo.sh
```

Builds a batch, expands three trays, records two harvests and two climate readings,
prints the report and the newest-first climate log, then shows the PIN gate. It writes
its store to a throwaway temp directory and leaves the transcript in
`demo_output.txt`; it prints `DEMO OK` and exits 0.

## Where state lives

| File | Meaning |
| --- | --- |
| `./cocoonweight_data.json` | default store, created on the first write (or seeded by `install.sh`) |
| whatever `--data PATH` points at | a different store for that invocation only |
| `demo_output.txt` | transcript of the last `demo.sh` run |

Delete `cocoonweight_data.json` to start from an empty store. Back it up with `cp`.
A missing file is treated as an empty store; a corrupt file is reported as one line
and left untouched.

## Configuration and secrets

CocoonWeight needs **no** environment variables, API keys or service accounts — it
makes no network calls at all. The only variable it reads is the standard
`NO_COLOR`, which forces plain output; colour is already disabled automatically when
stdout is not a terminal. `.env.example` documents this and nothing has to be set.

## Uninstall

```bash
rm cocoonweight_data.json demo_output.txt   # your data and the demo transcript
rm -r /path/to/cocoonweight                  # the tool itself
```

Nothing was installed outside the project directory apart from the optional `pytest`
package in your Python environment.
