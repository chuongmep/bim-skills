# Resources

Read this when the user wants machine translation on their own machines, for example
because the text is confidential or the work is offline. Self-hosted engines keep the
text in-house, but their quality is usually below commercial engines: always post-edit
the output, and still run `glossary_check.py`. Check that a project is maintained and
that its license and model licenses suit the user before depending on it.

| Tool | Use it when |
|---|---|
| [LibreTranslate/LibreTranslate](https://github.com/LibreTranslate/LibreTranslate) | A team needs a self-hosted translation API (web UI and REST) |
| [argosopentech/argos-translate](https://github.com/argosopentech/argos-translate) | A Python script needs offline translation without a server (LibreTranslate builds on it) |
| [Helsinki-NLP/Opus-MT](https://github.com/Helsinki-NLP/Opus-MT) | A language pair the others lack; pretrained models for many pairs |
