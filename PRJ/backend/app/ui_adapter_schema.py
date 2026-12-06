"""Untrusted, reviewable build artifacts. These never execute in the API/model worker."""
from typing import Literal
from pydantic import Field, model_validator
from .schema import StrictModel


class AdapterFile(StrictModel):
    path: str = Field(min_length=1, max_length=160)
    content: str = Field(max_length=100000)


class AdapterElement(StrictModel):
    id: str = Field(min_length=1, max_length=120)
    label: str = Field(min_length=1, max_length=160)
    selector: str = Field(min_length=1, max_length=300)
    operations: list[Literal['label','control','options','required']] = Field(min_length=1, max_length=4)


class AdapterScreen(StrictModel):
    id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=160)
    path: str = Field(min_length=1, max_length=300)
    kind: Literal['page','inline_dialog']
    route: str = Field(max_length=300)
    expected_text: str = Field(min_length=1, max_length=160)
    elements: list[AdapterElement] = Field(max_length=150)


class UiAdapter(StrictModel):
    summary: str = Field(max_length=3000)
    supported: bool
    unsupported_reason: str = Field(max_length=2000)
    # Dependencies come from the selected app's fixed lock, never from AI commands.
    install: Literal['npm','none']
    files: list[AdapterFile] = Field(max_length=24)
    screens: list[AdapterScreen] = Field(max_length=400)
    build_commands: list[list[str]] = Field(max_length=8)
    original_entrypoints: list[str] = Field(max_length=30)
    fixture_summary: str = Field(max_length=3000)
    limitations: list[str] = Field(max_length=30)

    @model_validator(mode='after')
    def complete(self):
        if self.supported and (not self.files or not self.screens or not self.build_commands or not self.original_entrypoints):
            raise ValueError('A supported adapter needs source entrypoints, screens and build artifacts')
        return self
