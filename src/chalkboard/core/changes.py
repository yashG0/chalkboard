# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent serializable document change records."""

from dataclasses import dataclass, field
from typing import Any, Literal

ChangeOp = Literal['create', 'update', 'delete']


@dataclass(frozen=True)
class CreateShape:
    """Create a new shape from a snapshot dict."""

    shape_id: str
    data: dict[str, Any]
    op: ChangeOp = field(default='create', init=False)


@dataclass(frozen=True)
class UpdateShape:
    """Patch one or more fields on an existing shape."""

    shape_id: str
    fields: dict[str, Any]
    op: ChangeOp = field(default='update', init=False)


@dataclass(frozen=True)
class DeleteShape:
    """Remove an existing shape by ID."""

    shape_id: str
    op: ChangeOp = field(default='delete', init=False)


Change = CreateShape | UpdateShape | DeleteShape
