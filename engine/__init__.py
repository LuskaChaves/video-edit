"""Motion Design Video Editor engine.

Architecture (Claude directs, the engine executes):

    Claude ──► edit_plan.json / EDIT_PLAN.md ──► Python engine (FFmpeg + OpenCV + Pillow)
                                                       │
                                                  preview.mp4 ──► Claude review ──► final.mp4

Modules
-------
paths       skill root, ffmpeg resolution
ffmpeg      probing, decoding pipes, encoding pipes, audio filters
theme       design system loading (theme.yaml + templates/*.yaml)
easing      easing curves (cubic-bezier, expo, back, spring...)
fonts       font role resolution with fallbacks
raster      sprites, text rendering, glow, shapes, compositing canvas
schema      pydantic models for the Edit Plan
semantic    transcript -> roles, keywords, intents
planner     analysis + semantics + style -> Edit Plan
timeline    Edit Plan -> resolved render timeline
camera      virtual camera evaluation
compositor  frame loop (decode -> camera -> grade -> motion -> encode)
audio       voice assembly, SFX placement, music ducking, loudness
sfx_synth   procedural SFX / music generation (license-free)
"""

__version__ = "1.0.0"
