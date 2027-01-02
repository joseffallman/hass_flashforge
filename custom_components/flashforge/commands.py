"""Helpers for commands that are sent to the printer."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from homeassistant.exceptions import HomeAssistantError

from .const import UPDATE_TIMEOUT

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


@asynccontextmanager
async def printer_errors() -> AsyncIterator[None]:
    """Show a readable error when the printer doesn't answer a command in time."""
    try:
        async with asyncio.timeout(UPDATE_TIMEOUT):
            yield
    except (TimeoutError, ConnectionError) as err:
        msg = "No answer from the printer"
        raise HomeAssistantError(msg) from err
