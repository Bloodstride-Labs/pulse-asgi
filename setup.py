import os
from pathlib import Path
import platform
import subprocess
import sysconfig

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext


class Build(build_ext):
    def build_extensions(self):
        if platform.system() != "Linux" or platform.machine() != "x86_64" or sysconfig.get_config_var("Py_GIL_DISABLED"):
            raise RuntimeError("requires Linux x86-64 and GIL-enabled CPython")
        version = subprocess.check_output(["blood", "--version"], text=True)
        if not version.startswith("blood 0.0.25 "):
            raise RuntimeError(f"expected Blood 0.0.25, found {version}")
        archive = Path(self.build_temp).resolve() / "libpulse.a"
        archive.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["blood", "build", "pulse", "--release", "--emit", "staticlib",
                        "-o", str(archive)], check=True, cwd="native",
                       env={**os.environ, "BLOOD_CPU":"generic"})
        self.extensions[0].extra_objects = [str(archive)]
        super().build_extensions()


setup(cmdclass={"build_ext": Build}, ext_modules=[
    Extension("pulse_asgi._native", ["bridge.c"], libraries=["pthread","dl","m"],
              extra_compile_args=["-fvisibility=hidden"], extra_link_args=["-Wl,--exclude-libs,ALL"])
])
