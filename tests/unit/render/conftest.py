import pytest

from modular_resume.render.typst_renderer import TypstRenderer


@pytest.fixture(scope="session")
def renderer() -> TypstRenderer:
    return TypstRenderer()
