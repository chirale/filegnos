"""Bundle the current project documentation with the optional offline reader."""

from pathlib import Path
from shutil import copy2

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildWithDocumentation(build_py):
    def run(self):
        super().run()
        root = Path(__file__).parent
        destination = Path(self.build_lib) / "filegnos_tui" / "content" / "project"
        documents = [root / name for name in ("README.md", "REFERENCE.md", "TODO.md")]
        documents.extend(sorted((root / "docs").glob("*.md")))
        for document in documents:
            target = destination / document.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            copy2(document, target)


setup(cmdclass={"build_py": BuildWithDocumentation})
