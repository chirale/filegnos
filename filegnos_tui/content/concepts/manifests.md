# Project manifests and package metadata

## From a directory to an application

A project manifest describes a package or build. Filegnos recognizes `pyproject.toml` for Python, `package.json` for JavaScript, `Cargo.toml` for Rust, `go.mod` for Go and `pom.xml` for Maven. The file's format describes its syntax. Its name and location help establish its role.

A Git repository can contain several applications. For a file in `apps/web/src`, the nearby `apps/web/package.json` can identify the web app while a parent `.git` marker identifies the repository. When several recognized manifests share one directory, Filegnos selects the first path in lexical order.

## What the index can establish

A parsed Python or JavaScript manifest can supply a project name and declared dependencies. A package declared in a manifest may be missing from the machine. A folder under `node_modules` can contain its own manifest while still belonging to the enclosing application's dependencies.

Installed Python packages can also publish a `.dist-info/METADATA` record. Publisher, author, version and release information depend on what the package actually declares. A file's modification time records a filesystem event.

An [Ollama manifest](model-stores) has a different purpose. It describes the layers associated with a model tag.

## References

[Python project metadata](https://packaging.python.org/en/latest/guides/writing-pyproject-toml/) · [npm package.json](https://docs.npmjs.com/cli/v11/configuring-npm/package-json/) · [Python distribution metadata](https://packaging.python.org/en/latest/specifications/core-metadata/)
