"""Entry point for the existing Windows logon task. Never starts the desktop."""
from src.managed import Worker

if __name__=='__main__':
    raise SystemExit(Worker().run())
