# Rust libraries of the computer player

`rogue_native` (the folder `native/`, and `rogue_native.pyd` in the Windows package) is compiled from this
project's own code and from the libraries below. All of them come unmodified from [crates.io](https://crates.io/),
in the versions fixed by `native/Cargo.lock`. The license files are copied from the packages.

## Compiled into the program

| Library | License | Files |
|---|---|---|
| libc 0.2.191 | MIT OR Apache-2.0 | [LICENSE-APACHE](libc/LICENSE-APACHE), [LICENSE-MIT](libc/LICENSE-MIT) |
| memoffset 0.9.1 | MIT | [LICENSE](memoffset/LICENSE) |
| once_cell 1.21.4 | MIT OR Apache-2.0 | [LICENSE-APACHE](once_cell/LICENSE-APACHE), [LICENSE-MIT](once_cell/LICENSE-MIT) |
| pyo3 0.27.2 | MIT OR Apache-2.0 | [LICENSE-APACHE](pyo3/LICENSE-APACHE), [LICENSE-MIT](pyo3/LICENSE-MIT) |
| pyo3-ffi 0.27.2 | MIT OR Apache-2.0 | [LICENSE-APACHE](pyo3-ffi/LICENSE-APACHE), [LICENSE-MIT](pyo3-ffi/LICENSE-MIT) |
| unindent 0.2.4 | MIT OR Apache-2.0 | [LICENSE-APACHE](unindent/LICENSE-APACHE), [LICENSE-MIT](unindent/LICENSE-MIT) |
| Rust standard library | MIT OR Apache-2.0, some parts under licenses of their own | [COPYRIGHT-library.html](rust-standard-library/COPYRIGHT-library.html), [MIT.txt](rust-standard-library/MIT.txt), [Apache-2.0.txt](rust-standard-library/Apache-2.0.txt) |

## Used only while building, or only on other systems

| Library | License | Files |
|---|---|---|
| autocfg 1.5.1 | Apache-2.0 OR MIT | [LICENSE-APACHE](autocfg/LICENSE-APACHE), [LICENSE-MIT](autocfg/LICENSE-MIT) |
| heck 0.5.0 | MIT OR Apache-2.0 | [LICENSE-APACHE](heck/LICENSE-APACHE), [LICENSE-MIT](heck/LICENSE-MIT) |
| indoc 2.0.8 | MIT OR Apache-2.0 | [LICENSE-APACHE](indoc/LICENSE-APACHE), [LICENSE-MIT](indoc/LICENSE-MIT) |
| portable-atomic 1.15.0 | Apache-2.0 OR MIT | [LICENSE-APACHE](portable-atomic/LICENSE-APACHE), [LICENSE-MIT](portable-atomic/LICENSE-MIT) |
| proc-macro2 1.0.107 | MIT OR Apache-2.0 | [LICENSE-APACHE](proc-macro2/LICENSE-APACHE), [LICENSE-MIT](proc-macro2/LICENSE-MIT) |
| pyo3-build-config 0.27.2 | MIT OR Apache-2.0 | [LICENSE-APACHE](pyo3-build-config/LICENSE-APACHE), [LICENSE-MIT](pyo3-build-config/LICENSE-MIT) |
| pyo3-macros 0.27.2 | MIT OR Apache-2.0 | [LICENSE-APACHE](pyo3-macros/LICENSE-APACHE), [LICENSE-MIT](pyo3-macros/LICENSE-MIT) |
| pyo3-macros-backend 0.27.2 | MIT OR Apache-2.0 | [LICENSE-APACHE](pyo3-macros-backend/LICENSE-APACHE), [LICENSE-MIT](pyo3-macros-backend/LICENSE-MIT) |
| quote 1.0.47 | MIT OR Apache-2.0 | [LICENSE-APACHE](quote/LICENSE-APACHE), [LICENSE-MIT](quote/LICENSE-MIT) |
| rustversion 1.0.23 | MIT OR Apache-2.0 | [LICENSE-APACHE](rustversion/LICENSE-APACHE), [LICENSE-MIT](rustversion/LICENSE-MIT) |
| syn 2.0.119 | MIT OR Apache-2.0 | [LICENSE-APACHE](syn/LICENSE-APACHE), [LICENSE-MIT](syn/LICENSE-MIT) |
| target-lexicon 0.13.6 | Apache-2.0 WITH LLVM-exception | [LICENSE](target-lexicon/LICENSE) |
| unicode-ident 1.0.27 | (MIT OR Apache-2.0) AND Unicode-3.0 | [LICENSE-APACHE](unicode-ident/LICENSE-APACHE), [LICENSE-MIT](unicode-ident/LICENSE-MIT), [LICENSE-UNICODE](unicode-ident/LICENSE-UNICODE) |
