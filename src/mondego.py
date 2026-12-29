"""Launch Mondego, or run its analysis commands (see `--help`).

Importing the launcher offers module-level names such as `mondego.Game`, resolved on first
use (PEP 562), which the tests and experiment scripts use to load a build.
The single-file build begins with this text, so it carries the licence of the software.

MIT License

Copyright (c) 2026 Ayberk Sözen

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

from yard_sim import api as _api
from yard_sim.cli import main

__all__, __dir__, __getattr__ = _api.__all__, _api.__dir__, _api.__getattr__


if __name__ == '__main__':
    raise SystemExit(main())
