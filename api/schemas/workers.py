from pydantic import BaseModel, Field


class WorkerStatus(BaseModel):
    alive: int = Field(ge=0, description="Workers that sent a heartbeat in the last 30 s")
