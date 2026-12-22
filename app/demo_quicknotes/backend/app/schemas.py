from pydantic import BaseModel, ConfigDict, Field


class NoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(default="", max_length=4000)


class NoteView(NoteInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
