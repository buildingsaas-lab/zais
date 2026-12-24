from fastapi import APIRouter

from api.deps import RedisClient
from api.schemas.workers import WorkerStatus
from workers import heartbeat

router = APIRouter(prefix="/workers", tags=["workers"])


@router.get("")
async def read_workers(redis: RedisClient) -> WorkerStatus:
    """How many workers are running, so a queued job can say whether anything will pick it up."""
    return WorkerStatus(alive=await heartbeat.live_workers(redis))
