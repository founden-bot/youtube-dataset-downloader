"""Clips of a YouTube dataset (AudioSet, VGGSound, Kinetics, MusicCaps, AudioCaps, YouCook2, ActivityNet, Panda-70M, or a list of your own)."""

__version__ = "0.1.0"

from .engine import Result, download, online
from .lists import DATASETS, Clip, load, parse

__all__ = ["DATASETS", "Clip", "Result", "download", "load", "online", "parse", "__version__"]
