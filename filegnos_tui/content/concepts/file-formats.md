# File formats and detection

## How to read the Format field

The **format** describes a representation or language such as JSON, ZIP or Python. The **category** describes the role Filegnos assigned to this path. A JSON file can be a project manifest, a model configuration or an ordinary settings file.

A filename suffix is a useful first clue. Filegnos can also associate suffixes with MIME types, such as `image/png`. A MIME hint derived from a name remains a guess even when it looks precise.

## What evidence is available?

- **Archives.** ZIP, TAR and compressed archives can contain many entries. The outer file's size measures the stored archive. Its contents can occupy much more space after extraction.
- **Documents and media.** A suffix can suggest a text document, PDF, image, audio track or video. The saved classification leaves playback and rendering untested.
- **Configuration.** JSON, TOML, YAML and INI are common settings formats. Filegnos extracts selected fields from specific [manifests](manifests) and configuration files.
- **Programs and models.** Header signatures and structured metadata can refine a filename match. An extensionless blob can even contain a [GGUF model](gguf).

Look for the recorded evidence and analysis status. A pending file may have only name-based hints. An unknown format can simply mean the index lacks a detector for it.

## References

[Python MIME type mapping](https://docs.python.org/3/library/mimetypes.html) · [ZIP archives](https://docs.python.org/3/library/zipfile.html) · [Filegnos classifiers](https://github.com/chirale/filegnos/blob/master/filegnos/semantic.py)
