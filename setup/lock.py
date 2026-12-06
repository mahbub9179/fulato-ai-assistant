import importlib.metadata as m, sys
rows = sorted({(d.metadata["Name"].lower(), d.version.split("+")[0]) for d in m.distributions()})
head = ("# Python packages installed by setup/install.py on the reference PC (generated from .venv).\n"
        "# Used by CI (.github/workflows/deps-audit.yml) to check them for known vulnerabilities with pip-audit.\n"
        "# Regenerate after installing or upgrading packages: .venv\Scripts\python setup\lock.py\n")
open(sys.argv[1] if len(sys.argv) > 1 else "setup/requirements-lock.txt", "w", encoding="utf-8", newline="\n").write(head + "".join(f"{n}=={v}\n" for n, v in rows))
