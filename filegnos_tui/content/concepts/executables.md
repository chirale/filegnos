# Executables, libraries and scripts

## ELF

The Executable and Linkable Format is common on Linux. An ELF header can belong to a program, a shared library or an object file. The bytes `7f 45 4c 46` identify the format. The architecture and required libraries still determine where a program can run.

## Mach-O

Apple platforms use Mach-O for compiled programs and libraries. A universal binary can package several architectures in one file. Filegnos treats the opening signature as candidate evidence because other files can share a prefix.

## PE

Windows uses Portable Executable for programs and DLLs. Filegnos checks the initial `MZ` marker and follows a header offset to look for the PE signature. Executable files and supporting libraries can share this format.

## Scripts

A script beginning with `#!` can name an interpreter, for example `#!/bin/sh`. The interpreter or its dependencies may be missing. A filename or execution permission by itself offers weaker evidence about what the file does.

The Engines register matches known command names and roles. A client, server and helper can belong to the same project. Filegnos never starts a candidate to ask for its version or test compatibility.

## References

[ELF manual](https://man7.org/linux/man-pages/man5/elf.5.html) · [Apple's Mach-O overview](https://developer.apple.com/library/archive/documentation/Performance/Conceptual/CodeFootprint/Articles/MachOOverview.html) · [Microsoft PE format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format) · [Interpreter scripts on Linux](https://man7.org/linux/man-pages/man2/execve.2.html)
