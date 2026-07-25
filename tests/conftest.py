"""Shared fixtures and sample sources for the repolens test suite."""

from __future__ import annotations

import os
import textwrap

import pytest

PY_SOURCE = textwrap.dedent(
    '''\
    """Module docstring."""
    import os
    import sys as system
    from collections import OrderedDict
    from .local import helper

    CONST_VALUE = 42
    name, other = "a", "b"


    def top_level(a, b=1, *args, **kwargs) -> int:
        """A function."""
        return helper(a) + b


    async def fetch(url: str):
        return await download(url)


    class Widget(Base, Mixin):
        """A class."""

        attr = 10

        def method(self, x) -> None:
            self.helper()
            top_level(x)

        async def amethod(self):
            pass

        class Inner:
            def deep(self):
                pass
    '''
)

JS_SOURCE = textwrap.dedent(
    """\
    import fs from 'fs';
    import { join } from 'path';
    const lodash = require('lodash');
    export { thing } from './thing';

    export class Service extends Base {
      constructor() { super(); }
      handle(req) { return req; }
    }

    export function compute(a, b) {
      return a + b;
    }

    export default function main() {}

    const arrow = (x) => x * 2;
    let named = function inner() {};
    async function loader() {}
    """
)

TS_SOURCE = textwrap.dedent(
    """\
    import type { Config } from './config';
    import * as api from './api';

    export interface Repo {
      name: string;
    }

    export type Id = string | number;

    export const enum Mode { On, Off }

    export class Store<T> {
      get(id: Id): T | undefined { return undefined; }
    }

    export function build(config: Config): Store<Repo> {
      return new Store();
    }

    const handler = async (event: string): Promise<void> => {};
    """
)

GO_SOURCE = textwrap.dedent(
    """\
    package server

    import "fmt"
    import (
        "net/http"
        str "strings"
    )

    type Server struct {
        Addr string
    }

    type Handler interface {
        Serve() error
    }

    func New(addr string) *Server {
        return &Server{Addr: addr}
    }

    func (s *Server) Serve() error {
        fmt.Println(s.Addr)
        return nil
    }

    func generic[T any](x T) T { return x }
    """
)

RUST_SOURCE = textwrap.dedent(
    """\
    use std::collections::HashMap;
    use std::io::{Read, Write};
    pub use crate::inner::Thing;

    pub struct Point {
        pub x: i32,
        pub y: i32,
    }

    pub enum Direction {
        North,
        South,
    }

    pub trait Shape {
        fn area(&self) -> f64;
    }

    pub fn distance(a: &Point, b: &Point) -> f64 {
        0.0
    }

    async fn load() {}
    const MAX_SIZE: usize = 1024;
    static GREETING: &str = "hi";
    """
)

JAVA_SOURCE = textwrap.dedent(
    """\
    package com.example.app;

    import java.util.List;
    import java.util.Map;
    import static java.lang.Math.max;

    public class Calculator {
        private int total;

        public int add(int a, int b) {
            return a + b;
        }

        public static Calculator create() {
            return new Calculator();
        }
    }

    interface Runnable2 {
        void run();
    }

    enum Level {
        LOW, HIGH
    }
    """
)

LANG_SOURCES = {
    "python": ("mod.py", PY_SOURCE),
    "javascript": ("app.js", JS_SOURCE),
    "typescript": ("app.ts", TS_SOURCE),
    "go": ("server.go", GO_SOURCE),
    "rust": ("lib.rs", RUST_SOURCE),
    "java": ("Calculator.java", JAVA_SOURCE),
}


def write_file(base, relpath, content, binary=False):
    path = os.path.join(base, relpath)
    os.makedirs(os.path.dirname(path) or base, exist_ok=True)
    mode = "wb" if binary else "w"
    if binary:
        with open(path, mode) as fh:
            fh.write(content)
    else:
        with open(path, mode, encoding="utf-8", newline="\n") as fh:
            fh.write(content)
    return path


@pytest.fixture
def sample_repo(tmp_path):
    """A small multi-language repo with a .gitignore and a secret."""
    base = str(tmp_path)
    write_file(base, "src/mod.py", PY_SOURCE)
    write_file(base, "src/app.js", JS_SOURCE)
    write_file(base, "src/app.ts", TS_SOURCE)
    write_file(base, "pkg/server.go", GO_SOURCE)
    write_file(base, "pkg/lib.rs", RUST_SOURCE)
    write_file(base, "java/Calculator.java", JAVA_SOURCE)
    write_file(base, "README.md", "# Sample\n\nHello world.\n")
    write_file(base, "config.env", 'API_KEY = "AKIAIOSFODNN7EXAMPLE"\n')
    write_file(base, ".gitignore", "*.log\nbuild/\nsecret_ignored.txt\n")
    write_file(base, "app.log", "noise\n")
    write_file(base, "build/artifact.txt", "generated\n")
    write_file(base, "secret_ignored.txt", "should be ignored\n")
    write_file(base, "data.bin", b"\x00\x01\x02\x03binary\x00", binary=True)
    return base


@pytest.fixture
def tiny_repo(tmp_path):
    """A minimal two-file repo used for fast determinism checks."""
    base = str(tmp_path)
    write_file(base, "a.py", "def a():\n    return 1\n")
    write_file(base, "b.py", "def b():\n    return 2\n")
    return base
