from pydantic import BaseModel, Field


class ReportIn(BaseModel):
    category: str
    title: str = Field(max_length=200)
    description: str = Field(default="", max_length=2000)
    lat: float
    lon: float
    # set true to post even when a similar report is already nearby
    force: bool = False


class StatusIn(BaseModel):
    status: str
