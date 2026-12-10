# /components/functions/inspector/__init__.py
from components.functions.inspector.scrubby_widget import ScrubLabel, should_record_history
from components.functions.inspector.transform_section import TransformSection
from components.functions.inspector.opacity_section import (
    OpacityControl,
    alpha_to_percent,
    percent_to_alpha,
)
from components.functions.inspector.typography_section import TypographySection
from components.functions.inspector.animation_section import (
    AnimationSection,
    AnimationDropZoneWidget,
)

__all__ = [
    "ScrubLabel",
    "should_record_history",
    "TransformSection",
    "OpacityControl",
    "alpha_to_percent",
    "percent_to_alpha",
    "TypographySection",
    "AnimationSection",
    "AnimationDropZoneWidget",
]