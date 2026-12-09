from pydantic import BaseModel, Field


class ReportIn(BaseModel):
    category: str
    title: str = Field(max_length=200)
    description: str = Field(default="", max_length=2000)
    lat: float
    lon: float
    # set true to post even when a similar report is already nearby
    force: bool = False
    # optional photo: base64 of a JPEG/PNG/WebP, already shrunk by the browser
    photo: str | None = Field(default=None, max_length=700_000)


class StatusIn(BaseModel):
    status: str
    note: str = Field(default="", max_length=600)  # public reply shown on the report
