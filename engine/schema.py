"""Edit Plan schema — the contract between the director (Claude) and the engine.

The plan describes *intent* in output-timeline seconds:
  segments  -> what footage plays when (cuts, camera, transitions, layout)
  overlays  -> motion graphics (component + props + timing + position + reason)
  captions  -> phrase groups with word timings and highlights
  audio     -> SFX cues, music bed/ducking, loudness
  grade     -> color pipeline

All models allow extra keys so new components/features never break old plans.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROLES = ["hook", "context", "problem", "explanation", "example", "proof", "result", "cta"]


class _M(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True, validate_assignment=True)


class FormatSpec(_M):
    name: str = "vertical"   # vertical | landscape | square | portrait (theme.yaml `formats:`)
    width: int = 1080
    height: int = 1920
    fps: float = 30
    aspect: str = "9:16"


class Parameters(_M):
    pacing: Optional[Literal["calm", "normal", "fast", "aggressive"]] = None   # None -> profile default
    cut_intensity: float = 1.0          # multiplies shot-split frequency
    zoom_intensity: float = 1.0         # multiplies punch-in / push magnitudes
    text_density: float = 1.0           # keyword highlights / hero words
    sfx_density: float = 1.0
    motion_density: float = 1.0         # share of time in motion scenes
    transition_intensity: float = 1.0
    caption_mode: Optional[str] = None  # override theme captions.mode
    layout: Literal["auto", "full", "split"] = "auto"
    hook_strategy: Literal["keep", "cold_open"] = "keep"
    target_duration: Optional[float] = None
    remove_fillers: bool = True
    remove_retakes: bool = True
    music: bool = True
    quality: Literal["draft", "preview", "high", "final"] = "high"
    format: Optional[str] = None        # vertical | landscape | square | portrait (None -> theme default, 9:16)
    fps: Optional[float] = None         # 30 | 60 | 24 | 25 (None -> theme default 30)
    language: str = "pt"
    seed: int = 7


class SourceRef(_M):
    path: str
    kind: str = "video"
    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    has_audio: bool = False
    reframe: dict = Field(default_factory=dict)   # {"mode": "cover"|"fit_blur", "cx": 0.5, "cy": 0.42}
    tags: list[str] = Field(default_factory=list)


class CameraKey(_M):
    t: float                 # seconds from segment start
    zoom: float = 1.0
    x: float = 0.0           # pan offset, fraction of frame width (+ = content moves right)
    y: float = 0.0           # fraction of frame height
    rot: float = 0.0         # degrees
    ease: str = "smooth"     # easing used to arrive at this key


class TransitionSpec(_M):
    type: str = "cut"
    duration: float = 0.0
    ease: str = "swift"
    direction: Optional[str] = None
    reason: Optional[str] = None


class BrollSpec(_M):
    source: str
    src_in: float = 0.0
    mode: Literal["full", "card", "split"] = "full"
    speed: float = 1.0
    reason: Optional[str] = None


class Segment(_M):
    id: str
    start: float                      # output seconds
    end: float
    source: str = "main"              # audio source (+ visual unless overridden)
    src_in: float
    src_out: float
    type: str = "explanation"         # narrative role: hook|context|problem|explanation|example|proof|result|cta
    action: Optional[str] = None      # camera preset: static|punch_in|slow_push|punch_out|pan|follow_face|ken_burns
    visual: Literal["source", "broll", "motion", "image", "split"] = "source"
    broll: Optional[BrollSpec] = None
    image: Optional[str] = None       # source id of a still (visual == image)
    text: str = ""
    keywords: list[str] = Field(default_factory=list)
    intensity: float = 0.5
    camera: list[CameraKey] = Field(default_factory=list)
    transition_in: TransitionSpec = Field(default_factory=TransitionSpec)
    scene: Optional[dict] = None      # motion scene: {"background": "dark_grid", "pip": true, "chapter": "03 / 11 · GRAVO"}
    reason: Optional[str] = None

    @model_validator(mode="after")
    def _check(self):
        if self.end <= self.start:
            raise ValueError(f"segment {self.id}: end <= start")
        if self.src_out <= self.src_in:
            raise ValueError(f"segment {self.id}: src_out <= src_in")
        return self


class Position(_M):
    anchor: Optional[str] = None      # top|middle|lower|center|top_left|top_right|bottom_left|bottom_right|face_side
    x: Optional[float] = None         # fraction of frame width (anchor point of the element)
    y: Optional[float] = None


class Animation(_M):
    in_: str = Field("auto", alias="in")
    out: str = "auto"
    in_dur: Optional[float] = None
    out_dur: Optional[float] = None
    ease: Optional[str] = None
    ease_out: Optional[str] = None


class Overlay(_M):
    id: str
    component: str
    start: float
    end: float
    layer: int = 20                   # z-order (higher = on top). captions 60, hud 80
    position: Position = Field(default_factory=Position)
    scale: float = 1.0
    opacity: float = 1.0
    props: dict[str, Any] = Field(default_factory=dict)
    animation: Animation = Field(default_factory=Animation)
    space: Literal["screen", "world"] = "screen"
    keyword: Optional[str] = None
    intensity: float = 0.5
    reason: Optional[str] = None      # narrative justification (NARRATIVA -> INFORMAÇÃO -> ÊNFASE -> MOVIMENTO)


class SfxCue(_M):
    t: float
    type: str
    file: Optional[str] = None
    gain_db: Optional[float] = None
    event: Optional[str] = None
    reason: Optional[str] = None


class MusicSpec(_M):
    enabled: bool = True
    track: Optional[str] = None
    gain_db: float = -10        # music level in pauses relative to voice
    duck_db: float = -10        # extra reduction while speaking
    attack: float = 0.06
    release: float = 0.45
    fade_in: float = 0.5
    fade_out: float = 1.2
    offset: float = 0.0
    beat_sync: bool = True
    bpm: Optional[float] = None
    beats: list[float] = Field(default_factory=list)


class AudioSpec(_M):
    voice: dict = Field(default_factory=dict)
    music: MusicSpec = Field(default_factory=MusicSpec)
    sfx: list[SfxCue] = Field(default_factory=list)
    loudness_target: float = -14.0
    true_peak: float = -1.0


class GradeSpec(_M):
    preset: str = "tech_dark"
    exposure: float = 0.0            # stops
    wb: list[float] = Field(default_factory=lambda: [1.0, 1.0, 1.0])
    contrast: float = 1.0
    saturation: float = 1.0
    lift: list[float] = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    gamma: list[float] = Field(default_factory=lambda: [1.0, 1.0, 1.0])
    gain: list[float] = Field(default_factory=lambda: [1.0, 1.0, 1.0])
    vignette: float = 0.3
    grain: float = 0.03


class CaptionSpec(_M):
    enabled: bool = True
    mode: str = "kinetic_phrase"
    position: Any = "auto"           # auto | top | middle | lower | float (y fraction)
    size: Optional[float] = None
    groups: list[dict] = Field(default_factory=list)   # [{start, end, y?, words:[{text,start,end,highlight}]}]


class EditPlan(_M):
    version: str = "1.0"
    project: str
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    style: str = "tech_motion"
    format: FormatSpec = Field(default_factory=FormatSpec)
    parameters: Parameters = Field(default_factory=Parameters)
    theme_overrides: dict = Field(default_factory=dict)
    duration: float
    sources: dict[str, SourceRef]
    segments: list[Segment]
    overlays: list[Overlay] = Field(default_factory=list)
    captions: CaptionSpec = Field(default_factory=CaptionSpec)
    audio: AudioSpec = Field(default_factory=AudioSpec)
    grade: GradeSpec = Field(default_factory=GradeSpec)
    narrative: dict = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _order(self):
        self.segments.sort(key=lambda s: s.start)
        for a, b in zip(self.segments, self.segments[1:]):
            if b.start < a.end - 1e-3:
                raise ValueError(f"segments overlap: {a.id} ends {a.end:.3f} > {b.id} starts {b.start:.3f}")
        for s in self.segments:
            if s.source not in self.sources:
                raise ValueError(f"segment {s.id} references unknown source '{s.source}'")
        return self


def load_plan(path: str | Path) -> EditPlan:
    with open(path, "r", encoding="utf-8") as f:
        return EditPlan.model_validate(json.load(f))


def save_plan(plan: EditPlan, path: str | Path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(plan.model_dump(mode="json", by_alias=True, exclude_none=True), f, ensure_ascii=False, indent=2)


def json_schema() -> dict:
    return EditPlan.model_json_schema(by_alias=True)
