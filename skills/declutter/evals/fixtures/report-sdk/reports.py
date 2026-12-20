"""Entry points of the published reports package."""

__all__ = ["render", "format_report"]


def render(rows):
    return "\n".join(rows)


def format_report(rows):
    return render(rows)


def _format_preview(rows):
    return render(rows)
