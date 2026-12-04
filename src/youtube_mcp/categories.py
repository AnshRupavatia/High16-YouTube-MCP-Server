"""Readable YouTube category names for tool output (FR-4.1, SK-1)."""

from .schemas import ToolError, YouTubeProvider

# Category IDs are shared across regions; one region keeps the lookup to a single cached call.
DEFAULT_REGION = "US"


def category_names(provider: YouTubeProvider) -> dict[str, str]:
    """Return {category_id: name}. A failed lookup only loses the names, never the tool result."""
    try:
        return dict(provider.category_names(DEFAULT_REGION))
    except ToolError:
        return {}


def category_label(names: dict[str, str], category_id: str | None) -> str | None:
    if category_id is None:
        return None
    return names.get(category_id, category_id)
