"""Token and cost totals of the user's answers (the client prices each answer when it saves it)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter

from brainfeeder.services import chat
from brainfeeder_server.deps import CurrentUser
from brainfeeder_server.schemas import ProviderUsageOut

router = APIRouter(tags=["usage"])


@router.get("/usage", response_model=list[ProviderUsageOut])
def usage(since: datetime, user: CurrentUser) -> list[ProviderUsageOut]:
    return [ProviderUsageOut(**u.__dict__) for u in chat.usage_summary(user.id, since)]
