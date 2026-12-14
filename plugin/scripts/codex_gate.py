"""Run the shared gate CLI with the same ledger as Codex's hook."""
import sys

from codex_guard import configure_ledger
from jobhunt_gates import gates_main


if __name__ == "__main__":
    configure_ledger()
    raise SystemExit(gates_main(sys.argv))
