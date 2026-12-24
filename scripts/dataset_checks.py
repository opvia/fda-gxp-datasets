"""Check CSV and JSON files against a schema. Needs Python 3.10 or later, and no packages.

This module knows nothing about any one dataset. `validate_datasets.py` says what
must be true, and `validate` returns every place where it is not.
"""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections.abc import Callable, Iterator, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date
from itertools import pairwise
from typing import Any


class Flaw(ValueError):
    """What is wrong with a value, phrased to follow its location."""


# Values. `read` takes the text of a CSV cell and `load` takes a JSON value. Both give
# the same Python value, so that a CSV can be compared with its JSON copy.

LEAKED = re.compile(r"\[object Object\]|\bundefined\b", re.IGNORECASE)
STRAY = re.compile(r"[^\S ]|[\x00-\x1f\x7f-\x9f\u00ad\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff\ufffd]")
ENTITY = re.compile(r"&(?:[a-z]{2,}|#\d+|#x[0-9a-f]+);", re.IGNORECASE)  # but not "R&D;"
HIGH = "[\u00a0-\u00bf" + re.escape(bytes(range(0x80, 0xA0)).decode("cp1252", "ignore")) + "]"
MISDECODED = re.compile(f"[\u00c2\u00c3\u00c5\u00ce\u00cf]{HIGH}|\u00e2{HIGH}{HIGH}")
MISSING = {"-", "--", "?", "n/a", "#n/a", "na", "nan", "none", "none found", "null", "tbd", "unknown"}
PLACEHOLDER_DATES = {date(1, 1, 1), date(1899, 12, 30), date(1900, 1, 1), date(1970, 1, 1), date(9999, 12, 31)}


def check_characters(text: str) -> None:
    if leak := LEAKED.search(text):
        raise Flaw(f"contains {leak.group()!r} where a value should be")
    if bad := MISDECODED.search(text):
        raise Flaw(f"contains {bad.group()!r}, which is UTF-8 read with the wrong character set")
    if stray := STRAY.search(text):
        name = unicodedata.name(stray.group(), "control character").lower()
        raise Flaw(f"contains U+{ord(stray.group()):04X} ({name})")
    if entity := ENTITY.search(text):
        raise Flaw(f"contains the HTML entity {entity.group()}")
    if text != text.strip():
        raise Flaw(f"has a space at the start or end: {show(text)!r}")
    if len(text) > 1 and text[0] == text[-1] == '"':
        raise Flaw("is wrapped in literal quotation marks")


@dataclass(frozen=True)
class Type:
    optional: bool = field(default=False, kw_only=True)

    def read(self, cell: str) -> Any:
        return self.parse(cell) if cell else self.absent("is blank")

    def load(self, value: Any) -> Any:
        return self.absent("is null") if value is None else self.accept(value)

    def absent(self, complaint: str) -> Any:
        if not self.optional:
            raise Flaw(complaint)

    def parse(self, cell: str) -> Any:
        return self.accept(cell)

    def accept(self, value: Any) -> Any:
        return value


@dataclass(frozen=True)
class Text(Type):
    """Text, optionally limited to a set of values or to a pattern, which `kind` describes."""

    values: frozenset[str] = frozenset()
    pattern: str = ""
    kind: str = ""

    def parse(self, cell: str) -> Any:
        if cell[0] in "=+-@":
            raise Flaw(f"starts with {cell[0]!r}, which spreadsheets run as a formula")
        return self.accept(cell)

    def accept(self, value: Any) -> Any:
        if not isinstance(value, str):
            raise Flaw(f"should be text, not {value!r}")
        if not value:
            return self.absent("is blank")
        if self.values:
            if value not in self.values:
                raise Flaw(f"{value!r} is not an allowed value")
            return value
        check_characters(value)
        if self.pattern:
            if not re.fullmatch(self.pattern, value):
                raise Flaw(f"{value!r} is not {self.kind}")
        elif value.casefold() in MISSING:
            raise Flaw(f"{value!r} stands for a missing value; leave it blank")
        return value


@dataclass(frozen=True)
class Whole(Type):
    low: int = 0
    high: int | None = None

    def parse(self, cell: str) -> int:
        if not re.fullmatch(r"-?(0|[1-9]\d*)", cell):
            raise Flaw(f"{cell!r} is not a plain whole number")
        return self.accept(int(cell))

    def accept(self, value: Any) -> int:
        if type(value) is not int:
            raise Flaw(f"should be a whole number, not {value!r}")
        if value < self.low or (self.high is not None and value > self.high):
            raise Flaw(f"{value} is {'below ' + str(self.low) if value < self.low else 'above ' + str(self.high)}")
        return value


@dataclass(frozen=True)
class Rate(Type):
    """A number that may have decimals."""

    def parse(self, cell: str) -> float:
        if not re.fullmatch(r"(0|[1-9]\d*)(\.\d+)?", cell):
            raise Flaw(f"{cell!r} is not a plain decimal number")
        return float(cell)

    def accept(self, value: Any) -> float:
        if type(value) not in (int, float):
            raise Flaw(f"should be a number, not {value!r}")
        return value


@dataclass(frozen=True)
class Flag(Type):
    def parse(self, cell: str) -> bool:
        if cell not in ("true", "false"):
            raise Flaw(f"{cell!r} is not true or false")
        return cell == "true"

    def accept(self, value: Any) -> bool:
        if type(value) is not bool:
            raise Flaw(f"should be true or false, not {value!r}")
        return value


@dataclass(frozen=True)
class Day(Type):
    """A calendar date in one style, or `phrase` instead of a date."""

    style: str = "yyyy-mm-dd"
    phrase: str = ""

    STYLES = {
        "yyyy-mm-dd": r"(?P<y>\d{4})-(?P<m>\d\d)-(?P<d>\d\d)",
        "yyyymmdd": r"(?P<y>\d{4})(?P<m>\d\d)(?P<d>\d\d)",
        "m/d/yyyy": r"(?P<m>[1-9]\d?)/(?P<d>[1-9]\d?)/(?P<y>\d{4})",
    }

    def accept(self, value: Any) -> Any:
        if self.phrase and value == self.phrase:
            return value
        parts = re.fullmatch(self.STYLES[self.style], value) if isinstance(value, str) else None
        if not parts:
            raise Flaw(f"{value!r} is not a date written {self.style}")
        try:
            day = date(int(parts["y"]), int(parts["m"]), int(parts["d"]))
        except ValueError:
            raise Flaw(f"{value!r} is not a real date") from None
        if day in PLACEHOLDER_DATES:
            raise Flaw(f"{value!r} stands for a missing date; leave it blank")
        return day


@dataclass(frozen=True)
class Many(Type):
    """Several different values: separated text in a CSV cell, a list in JSON."""

    item: Type
    separator: str = "; "

    def absent(self, complaint: str) -> list:
        super().absent(complaint)
        return []

    def parse(self, cell: str) -> list:
        return self.different([self.item.read(part) for part in cell.split(self.separator)])

    def accept(self, value: Any) -> list:
        if not isinstance(value, list):
            raise Flaw(f"should be a list, not {value!r}")
        return self.different([self.item.load(part) for part in value]) if value else self.absent("is empty")

    @staticmethod
    def different(values: list) -> list:
        for value, times in tally(values).items():
            if times > 1:
                raise Flaw(f"lists {value!r} {times} times")
        return values


@dataclass(frozen=True)
class Counts(Type):
    """A count for each label: JSON text in a CSV cell, an object in JSON."""

    label: Type

    def parse(self, cell: str) -> dict:
        try:
            return self.accept(json.loads(cell))
        except json.JSONDecodeError:
            raise Flaw(f"{cell!r} is not a JSON object of counts") from None

    def accept(self, value: Any) -> dict:
        if not isinstance(value, dict):
            raise Flaw(f"should be an object of counts, not {value!r}")
        return {self.label.load(label): Whole().load(times) for label, times in value.items()}


# Files. The functions in a schema take `data` first: data["x.csv"] is its rows and data["x.json"] its content.


@dataclass(frozen=True)
class Table:
    """A CSV file. `columns` gives the Type of each column, in order.

    When the rows are also published as JSON, a column is (Type, source): the JSON key
    that holds the same value, or a function that builds it from the JSON item.
    """

    key: str
    columns: Mapping[str, Any]
    size: int | None = None  # exact number of rows, for a list of fixed length
    at_least: int = 1
    ranked_by: str = ""  # highest first
    equal: Mapping[str, Callable] = field(default_factory=dict)  # column -> f(data, row), what it must be
    # "column complaint" -> f(data, row), which must be true. The complaint may name other columns in braces.
    rules: Mapping[str, Callable] = field(default_factory=dict)

    def types(self) -> dict[str, Type]:
        return {name: spec[0] if isinstance(spec, tuple) else spec for name, spec in self.columns.items()}

    def sources(self) -> dict[str, Any]:
        return {name: spec[1] for name, spec in self.columns.items() if isinstance(spec, tuple)}


@dataclass(frozen=True)
class RowsOf:
    """A JSON list that repeats a CSV row by row. `others` gives the shape of the keys that the CSV lacks."""

    table: str
    others: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Items:
    """A JSON list of `size` items, or of `at_least` to `size`, which may be ranked by one of their keys."""

    shape: Mapping[str, Any]
    size: int
    ranked_by: str = ""  # highest first
    at_least: int | None = None


@dataclass(frozen=True)
class Document:
    """A JSON file. `shape` mirrors the JSON:

    {...}   an object with these keys and no others ("key?" may be absent), or {Type: shape} for any labels
    [...]   a list of any length, giving the shape of its items; or Items or RowsOf
    Type    a single value

    `equal` maps a path to f(data), what it must be. A path such as "byYear[].count" names
    one value per item, and its function takes the item too: one more argument for each [].
    """

    shape: Mapping[Any, Any]
    equal: Mapping[str, Callable] = field(default_factory=dict)


FIGURE = r"\d+(?:,\d{3})*(?:\.\d+)?"  # a number in README text, such as 1,608 or 75.7


@dataclass(frozen=True)
class Schema:
    files: Mapping[str, Table | Document]
    # Pattern for README text -> f(data), what its groups must say. {} stands for a group that holds a FIGURE.
    claims: Mapping[str, Callable] = field(default_factory=dict)
    claims_between: tuple[str, str] = ("", "")  # README headings; every number between them needs a claim
    not_claims: str = r"(?!)"  # README text whose digits are names, not figures
    known: Mapping[tuple[str, str, str], str] = field(default_factory=dict)  # (CSV, row key, column) -> wrong cell


@dataclass(frozen=True)
class Problem:
    file: str
    where: str
    message: str

    def __str__(self) -> str:
        return ": ".join(part for part in (self.file, self.where, self.message) if part)


class Row(dict):
    """The typed values of one CSV row, by column."""

    def __init__(self, number: int, cells: Mapping[str, str]) -> None:
        super().__init__(cells)
        self.number = number  # line in the file; the header is row 1
        self.cells = cells  # the text as it stands in the file


class Unavailable(Exception):
    """A rule needs a file that already has a problem."""


@dataclass
class Data:
    """What the rules see: the content of each file that has no problem of its own."""

    content: dict[str, Any] = field(default_factory=dict)
    faulty: set[str] = field(default_factory=set)
    used: list[str] = field(default_factory=list)  # files that the current rule has read, to name in its message

    def __getitem__(self, name: str) -> Any:
        if name in self.faulty:
            raise Unavailable(name)
        if name not in self.used:
            self.used.append(name)
        return self.content[name]


# Checking.


def validate(schema: Schema, files: Mapping[str, bytes], readme: str | None = None) -> list[Problem]:
    """Every problem in the files, given by name, and in the text of the README that describes them."""
    return Validation(schema, files).run(readme)


class Validation:
    def __init__(self, schema: Schema, files: Mapping[str, bytes]) -> None:
        self.schema = schema
        self.files = files
        self.data = Data()
        self.problems: list[Problem] = []
        self.met: set[tuple[str, str, str]] = set()  # known problems that did occur

    def report(self, file: str, where: str, message: object) -> None:
        self.problems.append(Problem(file, where, str(message)))

    def report_cell(self, name: str, row: Row, column: str, message: object) -> None:
        cell = (name, str(row[self.schema.files[name].key]), column)
        if self.schema.known.get(cell) == row.cells[column]:
            self.met.add(cell)
        else:
            self.report(name, f"row {row.number}, column {column}", message)

    def run(self, readme: str | None) -> list[Problem]:
        for name in sorted(self.files.keys() - self.schema.files.keys()):
            self.report(name, "", "is not in the schema, so nothing checks it")
        for name, spec in self.schema.files.items():
            before = len(self.problems)
            if name in self.files:
                read = self.read_table if isinstance(spec, Table) else self.read_document
                self.data.content[name] = read(name, spec)
            else:
                self.report(name, "", "is in the schema but does not exist")
            if len(self.problems) > before:
                self.data.faulty.add(name)
        for name, spec in self.schema.files.items():
            if isinstance(spec, Table):
                self.check_rows(name, spec)
            else:
                self.check_copies(name, spec)
                self.check_equal(name, spec)
        if readme is not None:
            self.check_readme(readme)
        if not self.problems:
            for file, key, column in sorted(self.schema.known.keys() - self.met):
                self.report(file, f"{key}, column {column}", "is listed as a known problem, but it is gone")
        return self.problems

    # Each file by itself.

    def decode(self, name: str) -> str | None:
        raw = self.files[name]

        def refuse(position: int, complaint: str) -> None:
            number = raw.count(b"\n", 0, position) + 1
            self.report(name, f"{'row' if name.endswith('.csv') else 'line'} {number}", complaint)

        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            return refuse(error.start, f"is not UTF-8: byte {raw[error.start]:#04x}")
        if raw.startswith(b"\xef\xbb\xbf"):
            return refuse(0, "starts with a byte-order mark")
        if b"\r" in raw:
            return refuse(raw.index(b"\r"), "contains a carriage return")
        if not raw.endswith(b"\n"):
            return refuse(len(raw), "has no line ending, so the file may be cut off")
        return text

    def read_table(self, name: str, table: Table) -> list[Row] | None:
        if (text := self.decode(name)) is None:
            return None
        types = table.types()
        rows = []
        # No cell spans lines, so each line must be a complete row. An unbalanced quotation mark then
        # shows where it is, and cannot swallow the rows below it.
        lines = text[:-1].split("\n")
        for number, line in enumerate(lines, start=1):
            try:
                cells = next(csv.reader([line], strict=True))
            except csv.Error as error:
                self.report(name, f"row {number}", f"is not one complete CSV row ({error})")
                continue
            if number == 1 and cells != list(types):
                self.check_header(name, cells, list(types))
                return None
            if len(cells) != len(types):
                missing = f"; {list(types)[len(cells)]} onwards is missing" if len(cells) < len(types) else ""
                self.report(name, f"row {number}", f"has {len(cells)} cells instead of {len(types)}{missing}")
                continue
            row = Row(number, dict(zip(types, cells, strict=True)))
            self.check_quoting(name, row, line, every=text.startswith('"'))
            rows.append(row)
        rows = rows[1:]
        for row in rows:
            flaws = {}
            for column, cell in row.cells.items():
                try:
                    row[column] = types[column].read(cell)
                except Flaw as flaw:
                    flaws[column] = flaw
            for column, flaw in flaws.items():
                self.report_cell(name, row, column, flaw)
        self.check_rows_present(name, table, rows, len(lines) - 1)
        return rows

    def check_header(self, name: str, found: list[str], expected: list[str]) -> None:
        for column in expected:
            if column not in found:
                self.report(name, f"row 1, column {column}", "is missing")
        for column in found:
            if column not in expected:
                self.report(name, f"row 1, column {column}", "is not in the schema")
        if sorted(found) == sorted(expected):
            column = next(column for column, other in zip(expected, found, strict=True) if column != other)
            self.report(name, f"row 1, column {column}", "is not where the schema puts it")

    def check_quoting(self, name: str, row: Row, line: str, every: bool) -> None:
        """A file quotes either every cell or only those that need it, so a stray quotation mark shows."""
        position = 0
        for column, cell in row.cells.items():
            quoted = '"' + cell.replace('"', '""') + '"' if every or re.search('[",]', cell) else cell
            if not line.startswith(quoted, position):
                self.report(name, f"row {row.number}, column {column}", f"has a stray quotation mark: {show(cell)}")
                return
            position += len(quoted) + 1

    def check_rows_present(self, name: str, table: Table, rows: list[Row], found: int) -> None:
        first: dict[Any, int] = {}
        for row in rows:
            key = row[table.key]
            if first.setdefault(key, row.number) != row.number:
                message = f"repeats {show(key)} from row {first[key]}"
                self.report(name, f"row {row.number}, column {table.key}", message)
        if table.size is not None and found != table.size:
            self.report(name, "", f"has {found} rows instead of {table.size}")
        elif found < table.at_least:
            self.report(name, "", f"has {found} rows, but at least {table.at_least} are expected")

    def read_document(self, name: str, document: Document) -> Any:
        def refuse(constant: str) -> None:
            raise Flaw(f"contains {constant}, which is not JSON")

        def different(pairs: list[tuple[str, Any]]) -> dict:
            for key, times in tally(key for key, _ in pairs).items():
                if times > 1:
                    raise Flaw(f"has the key {key!r} {times} times in one object")
            return dict(pairs)

        if (text := self.decode(name)) is None:
            return None
        try:
            value = json.loads(text, parse_constant=refuse, object_pairs_hook=different)
        except json.JSONDecodeError as error:
            self.report(name, f"line {error.lineno}", f"is not valid JSON: {error.msg}")
        except Flaw as flaw:
            self.report(name, "", flaw)
        else:
            self.check_shape(name, document.shape, value, "")
            return value

    def check_shape(self, name: str, shape: Any, value: Any, path: str) -> None:
        if isinstance(shape, Type):
            try:
                shape.load(value)
            except Flaw as flaw:
                self.report(name, path, flaw)
        elif isinstance(shape, dict):
            if isinstance(value, dict):
                self.check_keys(name, shape, value, path)
            else:
                self.report(name, path, f"should be an object, not {show(value)}")
        elif not isinstance(value, list):
            self.report(name, path, f"should be a list, not {show(value)}")
        elif isinstance(shape, RowsOf):
            # Only presence is checked here, because `check_copies` compares each value with its typed CSV cell.
            sources = self.schema.files[shape.table].sources().values()
            shared = {source: Type(optional=True) for source in sources if isinstance(source, str)}
            self.check_shape(name, [{**shared, **shape.others}], value, path)
        else:
            for index, item in enumerate(value):
                self.check_shape(name, shape.shape if isinstance(shape, Items) else shape[0], item, f"{path}[{index}]")
            if isinstance(shape, Items):
                self.check_items(name, shape, value, path)

    def check_keys(self, name: str, shape: Mapping, value: dict, path: str) -> None:
        label = next(iter(shape))
        for key, item in value.items():
            where = f"{path}.{key}".strip(".")
            if isinstance(label, Type):
                self.check_shape(name, label, key, where)
                self.check_shape(name, shape[label], item, where)
            elif key in shape or f"{key}?" in shape:
                self.check_shape(name, shape[key if key in shape else f"{key}?"], item, where)
            else:
                self.report(name, where, "is not in the schema")
        for key in shape:
            if isinstance(key, str) and not key.endswith("?") and key not in value:
                self.report(name, f"{path}.{key}".strip("."), "is missing")

    def check_items(self, name: str, spec: Items, items: list, path: str) -> None:
        fewest = spec.size if spec.at_least is None else spec.at_least
        if not fewest <= len(items) <= spec.size:
            wanted = spec.size if fewest == spec.size else f"{fewest} to {spec.size}"
            self.report(name, path, f"has {len(items)} items instead of {wanted}")
        with suppress(KeyError, TypeError):  # an absent or unusable value has already been reported
            for index, (above, item) in enumerate(pairwise(items), start=1):
                if spec.ranked_by and item[spec.ranked_by] > above[spec.ranked_by]:
                    message = f"{item[spec.ranked_by]} is higher than {above[spec.ranked_by]} in the item before"
                    self.report(name, f"{path}[{index}].{spec.ranked_by}", message)

    # Files against each other. A rule that needs a faulty file waits until that file is fixed.

    def compute(self, function: Callable, *arguments: Any) -> Any:
        """What a function in the schema gives, or a Flaw if it met something unexpected, such as a blank."""
        self.data.used.clear()
        try:
            return function(self.data, *arguments)
        except Unavailable:
            raise
        except Exception as error:
            raise Flaw(f"cannot be checked: {error}") from error

    def check_rows(self, name: str, table: Table) -> None:
        if name in self.data.faulty:
            return
        rows = self.data[name]
        for above, row in pairwise(rows) if table.ranked_by else ():
            value, limit = row[table.ranked_by], above[table.ranked_by]
            if value is not None and (limit is None or value > limit):
                message = f"{show(value)} is higher than {show(limit)} in the row above"
                self.report_cell(name, row, table.ranked_by, message)
        for column, expected in table.equal.items():
            for row, value in self.for_each(name, column, expected):
                if row[column] != value:
                    self.report_cell(name, row, column, f"is {show(row[column])}, but should be {show(value)}")
        for rule, holds in table.rules.items():
            column, _, complaint = rule.partition(" ")
            for row, value in self.for_each(name, column, holds):
                if not value:
                    reason = complaint.format(**{key: show(cell) for key, cell in row.items()})
                    self.report_cell(name, row, column, f"{show(row[column])} {reason}")

    def for_each(self, name: str, column: str, function: Callable) -> Iterator[tuple[Row, Any]]:
        with suppress(Unavailable):
            for row in self.data[name]:
                try:
                    yield row, self.compute(function, row)
                except Flaw as flaw:
                    self.report_cell(name, row, column, flaw)

    def check_copies(self, name: str, document: Document) -> None:
        for path, shape in document.shape.items():
            if isinstance(shape, RowsOf) and name not in self.data.faulty and self.data.content.get(shape.table):
                self.check_copy(name, path, shape.table)

    def check_copy(self, name: str, path: str, copied: str) -> None:
        """Compare each item of a JSON list with the CSV row that has the same key."""
        table = self.schema.files[copied]
        types, sources = table.types(), table.sources()
        rows = {str(row[table.key]): row for row in self.data.content[copied]}
        order = []
        for index, item in enumerate(self.data.content[name][path]):
            values, flaws, where = {}, {}, {}
            for column, source in sources.items():
                if not isinstance(source, str):
                    values[column], where[column] = source(item), f"{path}[{index}]"
                    continue
                values[column], where[column] = item[source], f"{path}[{index}].{source}"
                try:
                    values[column] = types[column].load(item[source])
                except Flaw as flaw:
                    flaws[column] = flaw
            key = str(values[table.key])
            order.append(key)
            row = rows.get(key)
            for column, value in values.items():
                if row and row[column] == value:
                    continue  # if both are wrong in the same way, the CSV cell has been reported
                if column in flaws:
                    self.report(name, where[column], flaws[column])
                    self.data.faulty.add(name)
                elif row:
                    message = f"is {show(row[column])}, but {name} {path}[{index}] has {show(value)}"
                    self.report(copied, f"row {row.number}, column {column}", message)
                elif column == table.key:
                    self.report(name, where[column], f"{show(key)} is not in {copied}")
        for key, row in rows.items():
            if key not in order:
                self.report(copied, f"row {row.number}, column {table.key}", f"{show(key)} is not in {name} {path}")
        if sorted(rows) == sorted(order) and list(rows) != order:
            index = next(index for index, key in enumerate(rows) if order[index] != key)
            self.report(name, f"{path}[{index}]", f"{show(order[index])} is in another place in {copied}")

    def check_equal(self, name: str, document: Document) -> None:
        if name in self.data.faulty:
            return
        for path, recompute in document.equal.items():
            with suppress(Unavailable):
                for where, value, items in places(self.data[name], path):
                    try:
                        expected = self.compute(recompute, *items)
                    except Flaw as flaw:
                        self.report(name, where, flaw)
                        continue
                    sources = " and ".join([file for file in self.data.used if file != name] or [name])
                    for leaf, found, wanted in differences(where, value, expected):
                        self.report(name, leaf, f"is {show(found)}, but {sources} gives {show(wanted)}")

    def check_readme(self, readme: str) -> None:
        def line(position: int) -> str:
            number = readme.count("\n", 0, position) + 1
            return f"line {number}"

        checked = [found.span() for found in re.finditer(self.schema.not_claims, readme)]
        for pattern, recompute in self.schema.claims.items():
            claims = list(re.finditer(pattern.replace("{}", f"({FIGURE})"), readme))
            if not claims:
                self.report("README.md", "", f"has no text matching {pattern!r}; update or remove that claim")
            for claim in claims:
                checked.append(claim.span())
                with suppress(Unavailable):
                    for message in self.wrong_figures(claim, recompute):
                        self.report("README.md", line(claim.start()), message)
        for file in re.finditer(r"\bdata/([\w./-]*\w)", readme):
            if file.group(1) not in self.files:
                self.report("README.md", line(file.start()), f"links to {file.group()}, which does not exist")
        start, end = (readme.find(heading) for heading in self.schema.claims_between)
        if not 0 <= start < end:
            self.report("README.md", "", f"lacks the headings {' and '.join(map(repr, self.schema.claims_between))}")
        for figure in re.finditer(FIGURE, readme):
            if start <= figure.start() < end and not any(a <= figure.start() < b for a, b in checked):
                self.report("README.md", line(figure.start()), f"nothing checks the figure {figure.group()}")

    def wrong_figures(self, claim: re.Match, recompute: Callable) -> Iterator[str]:
        try:
            expected = self.compute(recompute)
        except Flaw as flaw:
            yield f"{claim.group()!r} {flaw}"
            return
        for said, value in zip(claim.groups(), expected if isinstance(expected, tuple) else (expected,), strict=True):
            wanted = value if isinstance(value, str) else f"{value:,}"
            if said not in (None, wanted):
                sources = " and ".join(self.data.used) or "the schema"
                yield f"says {said} in {claim.group()!r}, but {sources} gives {wanted}"


def places(value: Any, path: str, where: str = "", items: tuple = ()) -> Iterator[tuple[str, Any, tuple]]:
    """Each (location, value, enclosing list items) that a path such as "byYear[].count" names."""
    head, _, rest = path.partition(".")
    name = head.removesuffix("[]")
    where = f"{where}.{name}".strip(".")
    found = [(where, value[name], items)]
    if name != head:
        found = [(f"{where}[{index}]", item, (*items, item)) for index, item in enumerate(value[name])]
    for place, inner, enclosing in found:
        yield from places(inner, rest, place, enclosing) if rest else [(place, inner, enclosing)]


def differences(where: str, found: Any, wanted: Any) -> Iterator[tuple[str, Any, Any]]:
    """The innermost values that differ, as (location, found, wanted)."""
    if isinstance(wanted, date):
        wanted = wanted.isoformat()
    if isinstance(found, dict) and isinstance(wanted, dict):
        for key in dict.fromkeys([*found, *wanted]):
            yield from differences(f"{where}.{key}", found.get(key), wanted.get(key))
    elif isinstance(found, list) and isinstance(wanted, list):
        for index in range(max(len(found), len(wanted))):
            pair = (items[index] if index < len(items) else None for items in (found, wanted))
            yield from differences(f"{where}[{index}]", *pair)
    elif found != wanted:
        yield where, found, wanted


def show(value: Any) -> str:
    if value is None or value == []:
        return "blank"
    text = json.dumps(value) if isinstance(value, bool) else str(value)
    return text if len(text) <= 120 else text[:117] + "..."


# Arithmetic for the schema.


def select(rows: list, **where: Any) -> list:
    """The rows in which each named column equals the wanted value, or one of a set of wanted values.
    A column that holds a list matches if any of its values does."""

    def matches(value: Any, wanted: Any) -> bool:
        options = wanted if isinstance(wanted, (set, frozenset)) else {wanted}
        return any(item in options for item in value) if isinstance(value, list) else value in options

    return [row for row in rows if all(matches(row[column], wanted) for column, wanted in where.items())]


def count(rows: list, **where: Any) -> int:
    return len(select(rows, **where))


def find(rows: list, **where: Any) -> Any:
    found = select(rows, **where)
    if len(found) != 1:
        raise Flaw(f"{', '.join(map(str, where.values()))} is in {len(found)} rows instead of one")
    return found[0]


def total(rows: list, column: str) -> int:
    return sum(row[column] for row in rows)


def tally(values: Any) -> dict:
    """How often each value occurs, most frequent first."""
    counts: dict[Any, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items(), key=lambda pair: -pair[1]))


def percent(part: int, whole: int, places: int = 0) -> float:
    """100 * part / whole, with halves rounded up."""
    scale = 10**places
    scaled = (200 * scale * part + whole) // (2 * whole)
    return scaled / scale if places else scaled
