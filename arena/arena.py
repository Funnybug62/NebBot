#!/usr/bin/env python3
"""NebBot arena: play NebBot against different Stockfish versions and strengths.

python3 arena/arena.py fetch 17 18              download official Stockfish builds
python3 arena/arena.py list                     show installed versions
python3 arena/arena.py play 18@1320 18@1600     play against limited-strength Stockfish
python3 arena/arena.py play 17 18 -g 20         play against full-strength Stockfish

An opponent is VERSION or VERSION@ELO; a path to any UCI engine works in place of
VERSION. With no opponents, `play` uses every installed version at 1320, 1600, 1900.

Needs: pip install chess

by: claude :'(
"""
import argparse
import hashlib
import io
import json
import math
import os
import platform
import queue
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

try:
    import chess
    import chess.engine
    import chess.pgn
except ImportError:
    sys.exit("The arena needs python-chess:  python3 -m pip install chess")

ARENA = Path(__file__).resolve().parent
ROOT = ARENA.parent
ENGINES = ARENA / "stockfish"
RESULTS = ARENA / "results"
RELEASES = "https://api.github.com/repos/official-stockfish/Stockfish/releases/tags/sf_"

DEFAULT_ELOS = (1320, 1600, 1900)
MAX_PLIES = 400       # call it a draw after this many
BOT_TIMEOUT = 30      # seconds without a move before NebBot forfeits

# Short, balanced openings. Each is played twice, once with each color.
OPENINGS = [
    "e4 e5 Nf3 Nc6 Bb5 a6", "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6", "d4 d5 c4 e6 Nc3 Nf6",
    "e4 e6 d4 d5 Nc3 Nf6", "e4 c6 d4 d5 e5 Bf5", "d4 Nf6 c4 g6 Nc3 Bg7",
    "e4 e5 Nf3 Nc6 Bc4 Bc5", "c4 e5 Nc3 Nf6 Nf3 Nc6", "d4 d5 c4 c6 Nf3 Nf6",
    "e4 d5 exd5 Qxd5 Nc3 Qa5", "d4 Nf6 c4 e6 Nc3 Bb4", "e4 c5 Nf3 Nc6 Bb5 g6",
    "Nf3 d5 g3 Nf6 Bg2 e6", "e4 d6 d4 Nf6 Nc3 g6", "d4 d5 Bf4 Nf6 e3 e6",
    "e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4",
]


class BotError(Exception):
    """NebBot crashed, hung or played an illegal move."""


class NebBot:
    """Speaks NebBot's protocol: FEN-only positions, and moves without a promotion letter."""

    def __init__(self, path):
        # Own session, so Ctrl-C in the terminal doesn't kill it mid-game.
        self.proc = subprocess.Popen(
            [str(path)], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1, start_new_session=True)
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            self.lines.put(line.strip())
        self.lines.put(None)

    def _send(self, text):
        try:
            self.proc.stdin.write(text + "\n")
            self.proc.stdin.flush()
        except OSError:
            raise BotError("crashed")

    def see(self, board):
        """Send every position, not just NebBot's turns: it builds repetition history from them."""
        self._send("position fen " + board.fen(en_passant="fen"))

    def move(self, board):
        self._send("go")
        deadline = time.monotonic() + BOT_TIMEOUT
        while True:
            try:
                line = self.lines.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                raise BotError(f"no move after {BOT_TIMEOUT}s")
            if line is None:
                raise BotError("crashed")
            if line.startswith("bestmove"):
                break
        text = line.split()[1] if len(line.split()) > 1 else ""
        try:
            move = chess.Move.from_uci(text)
        except ValueError:
            raise BotError(f"bad reply '{line}'")
        # The bot omits the promotion piece; the UI always makes a queen, so do the same.
        if board.piece_type_at(move.from_square) == chess.PAWN and chess.square_rank(move.to_square) in (0, 7):
            move.promotion = chess.QUEEN
        if move not in board.legal_moves:
            raise BotError(f"illegal move {text} in {board.fen()}")
        return move

    def close(self):
        self.proc.kill()
        self.proc.wait()

class Opponent:
    def __init__(self, spec):
        name, _, elo = spec.partition("@")
        self.label = Path(name).name + (f"@{elo}" if elo else "")
        try:
            self.elo = int(elo) if elo else None
        except ValueError:
            sys.exit(f"Bad opponent '{spec}': the part after @ must be a number, like 18@1600")
        installed = ENGINES / f"stockfish-{name}"
        self.path = installed if installed.exists() else Path(name).expanduser().resolve()
        if not self.path.is_file():
            sys.exit(f"Stockfish '{name}' isn't installed. Try:  python3 arena/arena.py fetch {name}")

    def open(self):
        engine = chess.engine.SimpleEngine.popen_uci(str(self.path), timeout=20, start_new_session=True)
        try:
            options = {k: v for k, v in (("Threads", 1), ("Hash", 64)) if k in engine.options}
            if self.elo is not None:
                limit = engine.options.get("UCI_Elo")
                if limit is None:
                    raise ValueError("this engine has no UCI_Elo option")
                if not limit.min <= self.elo <= limit.max:
                    raise ValueError(f"Elo must be between {limit.min} and {limit.max}")
                options.update(UCI_LimitStrength=True, UCI_Elo=self.elo)
            engine.configure(options)
        except BaseException:
            engine.close()
            raise
        return engine

    def check(self):
        try:
            self.open().quit()
        except Exception as e:
            sys.exit(f"Can't use opponent '{self.label}': {e}")

def result_of(board):
    """(result, reason), or None if the game goes on. Draw rules match the UI."""
    outcome = board.outcome()
    if outcome:
        return outcome.result(), outcome.termination.name.lower().replace("_", " ")
    if board.is_repetition(3):
        return "1/2-1/2", "threefold repetition"
    if board.halfmove_clock >= 100:
        return "1/2-1/2", "fifty-move rule"
    if board.ply() >= MAX_PLIES:
        return "1/2-1/2", "move limit"
    return None

def play_game(bot_path, opponent, index, movetime, stop):
    """Play one game. Returns (score for NebBot, pgn game, reason), or None if stopped."""
    bot_white = index % 2 == 0
    board = chess.Board()
    bot = engine = None
    try:
        bot = NebBot(bot_path)
        engine = opponent.open()
        try:
            bot.see(board)
            for san in OPENINGS[index // 2 % len(OPENINGS)].split():
                board.push_san(san)
                bot.see(board)
            while (end := result_of(board)) is None:
                if stop.is_set():
                    return None
                if (board.turn == chess.WHITE) == bot_white:
                    move = bot.move(board)
                else:
                    move = engine.play(board, chess.engine.Limit(time=movetime)).move
                board.push(move)
                bot.see(board)
            result, reason = end
        except BotError as e:
            result, reason = ("0-1" if bot_white else "1-0"), f"NebBot forfeit: {e}"
    finally:
        if bot:
            bot.close()
        if engine:
            engine.close()

    game = chess.pgn.Game.from_board(board)
    names = ("NebBot", f"Stockfish {opponent.label}")
    game.headers.update(Event="NebBot arena", Site="local", Date=datetime.now().strftime("%Y.%m.%d"),
                        Round=str(index + 1), White=names[not bot_white], Black=names[bot_white],
                        Result=result, Termination=reason)
    score = 0.5 if result == "1/2-1/2" else float((result == "1-0") == bot_white)
    return score, game, reason


def elo_diff(scores):
    """Elo difference with a 95% margin, as text."""
    n, p = len(scores), sum(scores) / len(scores)
    if p in (0, 1):
        return "off the scale (lost all)" if p == 0 else "off the scale (won all)"
    to_elo = lambda x: -400 * math.log10(1 / x - 1)
    if n < 2:
        return f"{to_elo(p):+.0f}"
    error = 1.96 * math.sqrt(sum((s - p) ** 2 for s in scores) / (n - 1) / n)
    low, high = p - error, p + error
    if error == 0 or low <= 0 or high >= 1:
        return f"{to_elo(p):+.0f} (too few games for a margin)"
    return f"{to_elo(p):+.0f} ({to_elo(low):+.0f} to {to_elo(high):+.0f})"


def performance(results):
    """The single rating that best explains the scores against rated opponents."""
    rated = [(o.elo, s) for o, scores in results.items() if o.elo is not None for s in scores]
    total = sum(s for _, s in rated)
    if not rated or total in (0, len(rated)):
        return None
    low, high = -2000.0, 6000.0
    for _ in range(60):
        mid = (low + high) / 2
        expected = sum(1 / (1 + 10 ** ((elo - mid) / 400)) for elo, _ in rated)
        low, high = (mid, high) if expected < total else (low, mid)
    return low


def cmd_play(args):
    bot_path = Path(args.bot).expanduser().resolve()
    if not bot_path.is_file():
        sys.exit(f"No NebBot at {bot_path}. Build it first with:  make")
    specs = args.opponents or [f"{v}@{elo}" for v in installed_versions() for elo in DEFAULT_ELOS]
    if not specs:
        sys.exit("No Stockfish installed. Try:  python3 arena/arena.py fetch 18")
    opponents = [Opponent(s) for s in dict.fromkeys(specs)]
    for o in opponents:
        o.check()

    RESULTS.mkdir(exist_ok=True)
    pgn_path = RESULTS / f"{datetime.now():%Y-%m-%d_%H-%M-%S}_{os.getpid()}.pgn"
    results = {o: [] for o in opponents}
    total, done, errors = len(opponents) * args.games, 0, 0
    print(f"{total} games, {args.jobs} at a time. Ctrl-C stops and shows results so far.\n")

    stop = threading.Event()
    with ThreadPoolExecutor(args.jobs) as pool:
        # Interleave opponents so stopping early still leaves balanced results.
        jobs = {pool.submit(play_game, bot_path, o, i, args.movetime, stop): (o, i)
                for i in range(args.games) for o in opponents}
        try:
            for job in as_completed(jobs):
                opponent, index = jobs[job]
                done += 1
                try:
                    played = job.result()
                except Exception as e:  # opponent or setup failure: not NebBot's win or loss
                    errors += 1
                    print(f"[{done}/{total}] vs {opponent.label}: game void ({e!r})")
                    continue
                if played is None:
                    continue
                score, game, reason = played
                results[opponent].append(score)
                with open(pgn_path, "a") as f:
                    print(game, file=f, end="\n\n")
                word = {1: "WIN ", 0.5: "DRAW", 0: "LOSS"}[score]
                color = "white" if index % 2 == 0 else "black"
                moves = (game.end().ply() + 1) // 2
                print(f"[{done}/{total}] {word} vs {opponent.label} as {color}, {moves} moves, {reason}", flush=True)
        except KeyboardInterrupt:
            print("\nStopping...")
            stop.set()
            pool.shutdown(wait=True, cancel_futures=True)

    width = max(len(o.label) for o in opponents) + 2
    print(f"\n{'Opponent':<{width}}{'W':>4}{'D':>4}{'L':>4}{'Score':>8}   Elo vs opponent (95%)")
    for o, scores in results.items():
        if scores:
            w, d, l = (scores.count(x) for x in (1, 0.5, 0))
            print(f"{o.label:<{width}}{w:>4}{d:>4}{l:>4}{sum(scores) / len(scores):>8.0%}   {elo_diff(scores)}")
        else:
            print(f"{o.label:<{width}}   no finished games")
    rating = performance(results)
    if rating is not None:
        print(f"\nEstimated NebBot rating: about {rating:.0f} (on Stockfish's UCI_Elo scale)")
    if errors:
        print(f"\n{errors} game(s) were void and aren't counted.")
    if pgn_path.exists():
        print(f"\nGames saved to {os.path.relpath(pgn_path)}")


def installed_versions():
    return sorted(p.name[len("stockfish-"):] for p in ENGINES.glob("stockfish-*") if p.is_file())


def cmd_list(_):
    print("\n".join(installed_versions()) or "No Stockfish installed. Try:  python3 arena/arena.py fetch 18")


def pick_asset(assets):
    """The official build for this machine, or None."""
    arm = platform.machine() in ("arm64", "aarch64")
    wanted = {"Darwin": ["macos-m1-apple-silicon"] if arm else ["macos-x86-64-avx2", "macos-x86-64-modern"],
            "Linux": [] if arm else ["ubuntu-x86-64-avx2"]}.get(platform.system(), [])
    if platform.system() == "Darwin" and arm:
        wanted.append("macos-x86-64-modern")  # Stockfish 16: Intel only, runs under Rosetta
    for name in wanted:
        for asset in assets:
            if asset["name"] == f"stockfish-{name}.tar":
                return asset
    return None


def cmd_fetch(args):
    ENGINES.mkdir(exist_ok=True)
    for version in args.versions:
        target = ENGINES / f"stockfish-{version}"
        if target.exists():
            print(f"Stockfish {version} is already installed")
            continue
        try:
            with urllib.request.urlopen(RELEASES + version, timeout=30) as r:
                asset = pick_asset(json.load(r)["assets"])
        except OSError as e:
            sys.exit(f"Couldn't look up Stockfish {version}: {e}")
        if asset is None:
            sys.exit(f"Stockfish {version} has no official build for this machine. Build it yourself and "
                     f"save the binary as {os.path.relpath(target)}")
        print(f"Downloading Stockfish {version} ({asset['size'] / 1e6:.0f} MB)...", flush=True)
        with urllib.request.urlopen(asset["browser_download_url"], timeout=60) as r:
            data = r.read()
        digest = asset.get("digest")
        if digest and digest != "sha256:" + hashlib.sha256(data).hexdigest():
            sys.exit("Checksum mismatch, not installing")
        # Take just the binary (the largest file) instead of unpacking the archive.
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            member = max((m for m in tar.getmembers() if m.isfile()
                        and Path(m.name).name.startswith("stockfish-")), key=lambda m: m.size)
            binary = tar.extractfile(member).read()
        partial = target.with_name("partial-download")
        partial.write_bytes(binary)
        partial.chmod(0o755)
        partial.rename(target)
        print(f"Installed {os.path.relpath(target)}")


def positive(kind):
    def parse(text):
        value = kind(text)
        if value <= 0:
            raise argparse.ArgumentTypeError("must be more than 0")
        return value
    return parse


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    play = commands.add_parser("play", help="play matches")
    play.add_argument("opponents", nargs="*", help="VERSION or VERSION@ELO, e.g. 18@1600")
    play.add_argument("-g", "--games", type=positive(int), default=10, help="games per opponent (default 10)")
    play.add_argument("-j", "--jobs", type=positive(int), default=max(1, (os.cpu_count() or 2) * 2 // 5),
                    help="games to run at once (default %(default)s; more can weaken both engines)")
    play.add_argument("-t", "--movetime", type=positive(float), default=1.0,
                    help="Stockfish seconds per move (default 1.0, same as NebBot's fixed time)")
    play.add_argument("--bot", default=ROOT / "chess_engine", help="NebBot binary to test")
    play.set_defaults(run=cmd_play)

    fetch = commands.add_parser("fetch", help="download official Stockfish builds")
    fetch.add_argument("versions", nargs="+", help="e.g. 17 17.1 18")
    fetch.set_defaults(run=cmd_fetch)
    commands.add_parser("list", help="show installed Stockfish versions").set_defaults(run=cmd_list)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
