"""Ship the recipe library next to the modules in built wheels.

``recipes.json`` is data, not a module, and setuptools' package-data setting
does not cover top-level ``py-modules``. Without this hook a wheel builds fine
and then fails on import because the file was left out.
"""

from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py


class BuildPy(build_py):
    def run(self):
        super().run()
        self.copy_file('recipes.json', Path(self.build_lib) / 'recipes.json')


setup(cmdclass={'build_py': BuildPy})
