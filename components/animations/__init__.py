# /components/animations/__init__.py
from .typewriter_anim import TYPEWRITER_TEMPLATE, get_typewriter_updates, TypewriterRunner
from .fade_anim import FADE_IN_TEMPLATE, FADE_OUT_TEMPLATE, run_fade_animation
from .slide_anim import SLIDE_UP_TEMPLATE, SLIDE_LEFT_TEMPLATE, run_slide_animation

ALL_ANIMATION_TEMPLATES = [
    TYPEWRITER_TEMPLATE,
    FADE_IN_TEMPLATE,
    FADE_OUT_TEMPLATE,
    SLIDE_UP_TEMPLATE,
    SLIDE_LEFT_TEMPLATE,
]

ANIMATION_HANDLERS = {
    "fade_in": run_fade_animation,
    "fade_out": run_fade_animation,
    "slide_up": run_slide_animation,
    "slide_left": run_slide_animation,
}