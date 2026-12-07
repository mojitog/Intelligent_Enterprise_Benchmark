from importlib import import_module

__all__ = ["main"]


def main() -> int:
    return import_module(".01_ingest", __name__).main()
