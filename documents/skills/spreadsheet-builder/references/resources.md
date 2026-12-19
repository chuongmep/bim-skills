# Resources

Read this when openpyxl is not the right tool. Check that a project is maintained and
that its license suits the user before depending on it.

| Library | Use it when | Cannot |
|---|---|---|
| [jmcnamara/XlsxWriter](https://github.com/jmcnamara/XlsxWriter) | Building a new, heavily formatted workbook (charts, conditional formats, sparklines) in one pass | Read or edit an existing file; calculate formulas |
| [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | Reading and editing existing workbooks (default) | Calculate formulas; keep charts and images it does not understand |
