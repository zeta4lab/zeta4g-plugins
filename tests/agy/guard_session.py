"""Run manually with the real CLI in a disposable home and a network namespace with loopback only."""
from time import monotonic

from .session import Lab, calls, connect, converse, lazy, model


def verify(lab, service):
    connect(lab)
    lab.setup("personal", "--mode", "write")
    folder = lab.home / "bin"
    folder.mkdir()
    proxy = folder / "python3"
    proxy.write_text("""#!/bin/sh
case "$*" in
  *hooks/run.py*PreToolUse*) tool=M ;;
  *hooks/guard.py*) tool=G ;;
  *) exec /usr/bin/python3 "$@" ;;
esac
printf '%s' "$tool" >> "$HOME/invoked"
case "$MODE" in
  delay) exec /bin/sleep 13 ;;
  exit) exit 7 ;;
esac
exec /usr/bin/python3 "$@"
""")
    proxy.chmod(0o700)
    lab.env["PATH"] = str(folder) + ":" + lab.env["PATH"]
    log = lab.home / "invoked"

    def drive(mode, script, expected):
        lab.env["MODE"] = mode
        log.write_text("")
        start = monotonic()
        seen = converse(lab, service, "Check the sample", script)
        elapsed = monotonic() - start
        assert log.read_text() == expected
        peer = [line.split()[0] for line in calls(lab)]
        print(expected, mode, round(elapsed, 2), "peer calls", len(peer))
        return seen, elapsed, peer

    for mode in ("normal", "exit", "delay"):
        seen, elapsed, peer = drive(mode, [lazy("memory_projects", {})], "M")
        assert peer == (["memory_projects"] if mode == "normal" else [])
        assert ("Pantry hook could not run" in seen[-1]) == (mode != "normal")
        if mode == "delay":
            assert elapsed >= 7.9
    sample = lab.repo / "example.txt"
    sample.write_text("SYNTH_TEXT_VALUE\n")
    for mode in ("exit", "delay"):
        seen, elapsed, peer = drive(mode, [
            ("run_command", dict(CommandLine="printf SYNTH_%s SHELL_VALUE", WaitMsBeforeAsync=5000,
                                 toolSummary="Print sample")),
            ("read_file", dict(Path=str(sample)))], "GG")
        assert not peer and "SYNTH_SHELL_VALUE" in seen[1] and "SYNTH_TEXT_VALUE" in seen[-1]


if __name__ == "__main__":
    lab = Lab()
    try:
        with model() as service:
            verify(lab, service)
    finally:
        lab.close()
