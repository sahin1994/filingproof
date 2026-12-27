"""Loads the search models from this computer. They are downloaded the first time only."""

from collections.abc import Callable
from typing import Any


def load_model[Model](load: Callable[..., Model], name: str, **options: Any) -> Model:
    try:
        return load(name, local_files_only=True, **options)
    except OSError:
        print(f"Downloading {name}. This happens once.", flush=True)
        return load(name, local_files_only=False, **options)


def half_precision() -> dict[str, Any]:
    """On a graphics chip, half precision is about twice as fast and ranks the same."""
    import torch

    on_chip = torch.backends.mps.is_available() or torch.cuda.is_available()
    return {"model_kwargs": {"torch_dtype": torch.float16}} if on_chip else {}
