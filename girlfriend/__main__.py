"""Allow ``python -m girlfriend`` to launch the desktop shell."""

from girlfriend.main import main

if __name__ == "__main__":
    raise SystemExit(main())
