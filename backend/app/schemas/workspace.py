"""Pydantic schemas for workspaces, members, and projects."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import UserResponse


class WorkspaceCreateRequest(BaseModel):
    """Payload to create a new workspace."""

    name: str = Field(..., min_length=2, max_length=100, description="Workspace display name")
    slug: Optional[str] = Field(default=None, min_length=2, max_length=50, description="Unique slug")


class WorkspaceUpdateRequest(BaseModel):
    """Payload to update workspace properties."""

    name: Optional[str] = Field(default=None, min_length=2, max_length=100)


class WorkspaceResponse(BaseModel):
    """Public representation of a workspace."""

    id: uuid.UUID
    name: str
    slug: str
    created_at: datetime
    updated_at: datetime
    current_user_role: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class WorkspaceMemberAddRequest(BaseModel):
    """Payload to add/invite an existing user to a workspace."""

    email: str = Field(..., description="Email of the user to add")
    role: str = Field(default="engineer", description="One of: owner, admin, engineer, viewer")

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("Invalid email format")
        return v


class WorkspaceMemberUpdateRequest(BaseModel):
    """Payload to modify a member's role."""

    role: str = Field(..., description="One of: owner, admin, engineer, viewer")


class WorkspaceMemberResponse(BaseModel):
    """Public representation of workspace membership."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    role: str
    created_at: datetime
    user: Optional[UserResponse] = None

    model_config = ConfigDict(from_attributes=True)


class ProjectCreateRequest(BaseModel):
    """Payload to create a project within a workspace."""

    name: str = Field(..., min_length=2, max_length=100)
    slug: Optional[str] = Field(default=None, min_length=2, max_length=50)
    description: str = Field(default="", max_length=500)


class ProjectResponse(BaseModel):
    """Public representation of a project."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    slug: str
    description: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
