# /// script
# requires-python = ">=3.11"
# ///
"""Downloads the record of an activity's practice sessions, for a professor to analyse on their computer.

    TUTOR_URL=https://tutor.example.edu TUTOR_CLAU=exp.XXXX python tutor_cli.py exporta [--desti dades]
        [--mode tutor errades afirmacions] [--des-de 2026-12-01] [--fins 2026-12-15]

    python tutor_cli.py resum [--desti dades]

The key is generated in the professors' panel, after entering from the activity. It is read from the environment, so it
stays out of the shell's history. One file per mode, with one session per line (JSON Lines). Students are codes, but
what they wrote is as they wrote it. `resum` reads the downloaded tutor sessions and says, for each misconception of the
course's catalogue, how many students showed it and in how many exercises.

A single file that needs nothing but Python: it can be copied out of the repository.
"""

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from datetime import date, datetime
from pathlib import Path

MODES = ("tutor", "errades", "afirmacions")
PAGE = 50
WAIT_S = 20  # a busy server (429) is asked again after this
TRIES = 4
TIMEOUT_S = 60

Fetch = Callable[[str, dict[str, str]], tuple[int, bytes]]  # (url, headers) -> (status, body)


class TutorError(Exception):
    """What went wrong, for whoever runs the program."""


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect would send the key on to another address."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


def _fetch(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    opener = urllib.request.build_opener(_NoRedirects())
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=TIMEOUT_S) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except (urllib.error.URLError, TimeoutError) as e:
        raise TutorError(f"No s'ha pogut connectar amb el tutor: {e}") from e


class Client:
    def __init__(self, url: str, key: str, fetch: Fetch = _fetch, sleep: Callable[[float], None] = time.sleep) -> None:
        parts = urllib.parse.urlsplit(url)
        local = parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost")
        if not (parts.scheme == "https" and parts.hostname) and not local:
            raise TutorError("TUTOR_URL ha de començar per https://: la clau no pot viatjar sense xifrar.")
        self._url = url.rstrip("/")
        self._key = key
        self._fetch = fetch
        self._sleep = sleep

    def sessions(self, mode: str, since: datetime | None, until: datetime | None) -> Iterator[object]:
        """Every session of the mode, oldest first."""
        after: str | None = None
        while True:
            page = self._page(mode, since, until, after)
            sessions, following = page.get("sessions"), page.get("seguent")
            if not isinstance(sessions, list) or not (following is None or isinstance(following, str)):
                raise TutorError("La resposta del tutor no és una exportació.")
            yield from sessions
            if following is None:
                return
            after = following

    def _page(self, mode: str, since: datetime | None, until: datetime | None, after: str | None) -> dict[str, object]:
        params = {
            "limit": str(PAGE),
            "des_de": since.isoformat() if since else None,
            "fins": until.isoformat() if until else None,
            "despres": after,
        }
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = f"{self._url}/api/professor/exportacio/{mode}?{query}"
        headers = {"Authorization": f"Bearer {self._key}", "Accept": "application/json"}
        status, body = self._fetch(url, headers)
        for _ in range(TRIES - 1):
            if status != 429:
                break
            self._sleep(WAIT_S)
            status, body = self._fetch(url, headers)
        try:
            data = json.loads(body)
        except ValueError:
            data = None
        if status != 200:
            detail = data.get("detail") if isinstance(data, dict) else None
            raise TutorError(f"El tutor ha respost {status}: {detail or 'sense més detall'}")
        if not isinstance(data, dict) or "seguent" not in data:
            raise TutorError("La resposta del tutor no és una exportació.")
        return data


def download(
    client: Client, target: Path, modes: Sequence[str], since: datetime | None, until: datetime | None
) -> dict[str, int]:
    """One file per mode, each replaced only once it is complete. Returns how many sessions each one has."""
    target.mkdir(parents=True, exist_ok=True)
    return {mode: _write(target / f"{mode}.jsonl", client.sessions(mode, since, until)) for mode in modes}


def _write(path: Path, sessions: Iterator[object]) -> int:
    count = 0
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", newline="\n", dir=path.parent, suffix=".part", delete=False
    ) as part:
        try:
            for session in sessions:
                part.write(json.dumps(session, ensure_ascii=False) + "\n")
                count += 1
        except BaseException:
            part.close()
            os.unlink(part.name)
            raise
    os.replace(part.name, path)
    return count


def summary(path: Path) -> list[tuple[str, int, int]]:
    """(misconception, students, exercises) over the tutor sessions of `path`, the most widespread first."""
    students: dict[str, set[str]] = {}
    exercises: dict[str, set[str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        session = json.loads(line) if line.strip() else {}
        who = session.get("alumne") or session.get("sessio", "")
        for turn in session.get("torns", []):
            for name in turn.get("concepcions", []):
                students.setdefault(name, set()).add(who)
                exercises.setdefault(name, set()).add(session.get("exercici", ""))
    rows = [(name, len(who), len(exercises[name])) for name, who in students.items()]
    return sorted(rows, key=lambda r: (-r[1], -r[2], r[0]))


def day(raw: str) -> datetime:
    """The start of a day in this computer's time zone."""
    d = date.fromisoformat(raw)
    return datetime(d.year, d.month, d.day).astimezone()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    export = commands.add_parser("exporta", help="baixa les sessions de l'activitat")
    export.add_argument("--desti", type=Path, default=Path("dades"), help="carpeta dels fitxers (per defecte: dades)")
    export.add_argument("--mode", nargs="+", choices=MODES, default=list(MODES))
    export.add_argument("--des-de", type=day, metavar="AAAA-MM-DD", help="sessions obertes des d'aquest dia, inclòs")
    export.add_argument("--fins", type=day, metavar="AAAA-MM-DD", help="sessions obertes abans d'aquest dia")
    report = commands.add_parser("resum", help="concepcions errònies del grup, a partir de les sessions baixades")
    report.add_argument("--desti", type=Path, default=Path("dades"), help="carpeta on hi ha tutor.jsonl")
    report.set_defaults(resum=True)
    args = parser.parse_args(argv)
    if getattr(args, "resum", False):
        path = args.desti / "tutor.jsonl"
        if not path.exists():
            print(f"No hi ha {path}: primer, exporta.", file=sys.stderr)
            return 1
        rows = summary(path)
        for name, n_students, n_exercises in rows:
            print(f"{n_students:4d} alumnes  {n_exercises:3d} exercicis  {name}")
        if not rows:
            print("Cap concepció errònia detectada.")
        return 0
    missing = [name for name in ("TUTOR_URL", "TUTOR_CLAU") if not os.getenv(name)]
    if missing:
        print(f"Falta la variable d'entorn {' i '.join(missing)}.", file=sys.stderr)
        return 1
    try:
        client = Client(os.environ["TUTOR_URL"], os.environ["TUTOR_CLAU"])
        counts = download(client, args.desti, args.mode, args.des_de, args.fins)
    except TutorError as e:
        print(e, file=sys.stderr)
        return 1
    for mode, count in counts.items():
        print(f"{args.desti / f'{mode}.jsonl'}: {count} sessions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
