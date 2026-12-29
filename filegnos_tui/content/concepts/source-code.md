# Source code and Git projects

## Where does this file belong?

A language label often comes from the suffix. Examples include `.py` for Python, `.rs` for Rust, `.js` for JavaScript and `.ts` for TypeScript. The same file can also have a role as an executable script. For Python, a saved abstract syntax tree (AST) analysis can contribute definitions and import names without running the module.

Filegnos treats a child named `.git` as a working-tree marker. Git can use a directory or a small pointer file there. A repository with multiple [project manifests](manifests) can contain several applications.

## Reading the Source code groups

- **Git** gathers a repository's own source files by application. A nested checkout starts a new repository.
- **Application** covers projects with a recognized manifest outside Git. The directory name can stand in for a missing package name.
- **Dependency** covers installed or bundled code in places such as `node_modules`, `site-packages`, `vendor` or the Cargo registry.
- **Virtual environment** identifies directories such as `.venv` or those with `pyvenv.cfg`. A package inside can also be a dependency.
- **Cache** identifies locations such as `.cache` and uv's versioned archive directories. **Other** covers files without a recognized project or environment.

Each path contributes to one group. When several environment flags apply, cache takes precedence, followed by dependency and virtual environment. The row can show more than one flag. A file outside an indexed Git root may still belong to a project whose marker was beyond the scan.

## References

[Git working trees](https://git-scm.com/docs/gitrepository-layout) · [Python virtual environments](https://docs.python.org/3/library/venv.html) · [Python AST](https://docs.python.org/3/library/ast.html)
