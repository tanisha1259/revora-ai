import logging


def configure_logging(level: str = "INFO") -> None:
    """Configure a simple, consistent log format for local and hosted environments."""

    logging.basicConfig(
        level=level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        force=True,
    )
