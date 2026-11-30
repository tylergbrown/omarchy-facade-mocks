# Notices

Facade Mocks is MIT-licensed (see LICENSE). It is an independent test tool, not part of Omarchy or
Quickshell, and is not endorsed by their authors.

- **Omarchy** (MIT, © David Heinemeier Hansson): the mocks reproduce the plugin-facing API of the
  Omarchy 4.0.4 shell. `facade_mocks/qml/qs/Ui/*` (WidgetButton, BarIconButton, BarIndicator,
  BarWidget, PluginBarApi), `facade_mocks/qml/FacadeMocks/PluginShellApi.qml`, `PluginBarStateApi.qml`
  and `facade_mocks/qml/qs/Commons/Util.qml` follow the corresponding Omarchy 4.0.4 sources closely so
  that behaviour matches. `snapshots/omarchy-4.0.4.json` holds shapes and values recorded from a stock
  Omarchy 4.0.4 install (Try Omarchy VM, default theme, default `omarchy` user). Omarchy's license:

```
Copyright (c) David Heinemeier Hansson

Permission is hereby granted, free of charge, to any person obtaining
a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including
without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to
permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be
included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION
OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION
WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

- **Quickshell** (LGPL-3.0): Facade Mocks contains no Quickshell code. `Quickshell`, `Quickshell.Io`
  (Process, StdioCollector, SplitParser, FileView, IpcHandler) are independent reimplementations of
  the public QML API, written from its published type information (qmltypes) and recorded behaviour.
- **Qt / PySide6** (LGPL-3.0): used as a dependency, installed separately (`pip install PySide6-Essentials`).
