"""Bad data must be rejected with a message that says where it is.

    python3 -m unittest discover -s tests

`SmallDataset` makes one mistake at a time in a small dataset and expects exactly one message.
`PublishedFiles` makes mistakes all over the real files, to show that the schema has no gaps.
"""

import csv
import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_datasets  # noqa: E402
from dataset_checks import FIGURE, Counts, Day, Flag, Many, Rate, Text, Whole  # noqa: E402
from dataset_checks import Document, Items, Row, RowsOf, Schema, Table, Validation, validate  # noqa: E402
from dataset_checks import count, find, percent, places, total  # noqa: E402

LEAK = "[object Object]"
AREA = Text(values=frozenset({"Drugs", "Devices"}))

SMALL = Schema(
    files={
        "letters.csv": Table(
            key="id",
            at_least=3,
            ranked_by="issued",
            columns={
                "id": Text(pattern=r"[a-z]-\d", kind="an id such as a-1"),
                "issued": Day(),
                "firm": Text(),
                "area": AREA,
                "topics": Many(Text(), optional=True),
                "closed": Flag(),
                "citations": Whole(),
                "share": Rate(),
                "reply": Day(optional=True),
                "sites": Counts(Text()),
            },
            equal={"share": lambda d, r: percent(r["citations"], total(d["letters.csv"], "citations"), places=1)},
            rules={"reply is before the letter of {issued}": lambda d, r: not r["closed"] or r["reply"] >= r["issued"]},
        ),
        "areas.csv": Table(
            key="area",
            size=2,
            columns={"area": (AREA, "name"), "letters": (Whole(), "count")},
        ),
        "areas.json": Document(
            {
                "updated": Day(),
                "total": Whole(),
                "areas": RowsOf("areas.csv", {"slug": Text(), "note?": Text()}),
                "busiest": Items({"firm": Text(), "citations": Whole()}, 2, "citations"),
            },
            equal={
                "total": lambda d: len(d["letters.csv"]),
                "areas[].count": lambda d, x: count(d["letters.csv"], area=x["name"]),
                "busiest[].citations": lambda d, x: find(d["letters.csv"], firm=x["firm"])["citations"],
            },
        ),
    },
    claims={
        r"{} letters": lambda d: len(d["letters.csv"]),
        r"{} areas": lambda d: len(d["areas.csv"]),
        r"{} citations for Acme": lambda d: find(d["letters.csv"], firm="Acme, Inc.")["citations"],
        r"{} known problem": lambda d: 1,
    },
    claims_between=("## Data", "## Use"),
    not_claims=r"\b20\d\d\b",
    known={("letters.csv", "c-3", "firm"): "N/A"},
)
GOOD = {
    "letters.csv": """\
id,issued,firm,area,topics,closed,citations,share,reply,sites
a-1,2026-03-20,"Acme, Inc.",Drugs,cgmp; data,true,12,60,2026-03-25,"{""US"": 2}"
b-2,2026-03-10,Müller Labs,Devices,,false,5,25,,"{""DE"": 1}"
c-3,2026-03-10,N/A,Drugs,data,false,3,15,,"{""US"": 1}"
""",
    "areas.csv": """\
area,letters
Drugs,2
Devices,1
""",
    "areas.json": """\
{"updated": "2026-03-31", "total": 3,
 "areas": [
  {"name": "Drugs", "count": 2, "slug": "drugs"},
  {"name": "Devices", "count": 1, "slug": "devices"}],
 "busiest": [
  {"firm": "Acme, Inc.", "citations": 12},
  {"firm": "Müller Labs", "citations": 5}]}
""",
    "README.md": """\
# Letters
## Data
[3 letters](data/letters.csv) in 2 areas, 2026, with 12 citations for Acme and 1 known problem
## Use
""",
}
HEADER, FIRST, SECOND, THIRD = GOOD["letters.csv"].splitlines(keepends=True)


def check(files: dict) -> list[str]:
    files = {name: text if isinstance(text, bytes) else text.encode() for name, text in files.items()}
    readme = files.pop("README.md").decode()
    return [str(problem) for problem in validate(SMALL, files, readme)]


class SmallDataset(unittest.TestCase):
    def rejects(self, file: str, cases: list[tuple]) -> None:
        """Each case: a text in the file, what replaces it, and every problem this must cause.
        A problem is in the same file unless it names another."""
        for old, new, *problems in cases:
            with self.subTest(new=new):
                self.assertEqual(GOOD[file].count(old), 1, f"{old!r} should be in {file} once")
                before, after = GOOD[file].split(old)
                new = new if isinstance(new, bytes) else new.encode()
                expected = [text if text.startswith(tuple(GOOD)) else f"{file}: {text}" for text in problems]
                self.assertEqual(check(GOOD | {file: before.encode() + new + after.encode()}), expected)

    def test_good_data_passes(self):
        self.assertEqual(check(GOOD), [])
        for name in ("SÃO PAULO", "CAFÉ®", "Dr. Reddy’s – 5 µg", "AT&T; R&D", "the “sterile” line", "None of these"):
            with self.subTest(name=name):
                renamed = {file: text.replace("Müller Labs", name) for file, text in GOOD.items()}
                self.assertEqual(check(renamed), [])

    def test_text(self):
        self.rejects("letters.csv", [
            ("Müller Labs", LEAK, "row 3, column firm: contains '[object Object]' where a value should be"),
            ("Müller Labs", "Müller Undefined", "row 3, column firm: contains 'Undefined' where a value should be"),
            ("Müller Labs", "SociÃ©tÃ©",
             "row 3, column firm: contains 'Ã©', which is UTF-8 read with the wrong character set"),
            ("Müller Labs", "Reddyâ€™s",
             "row 3, column firm: contains 'â€™', which is UTF-8 read with the wrong character set"),
            ("Müller Labs", "Caf\ufffd", "row 3, column firm: contains U+FFFD (replacement character)"),
            ("Müller Labs", "Müller\u00a0Labs", "row 3, column firm: contains U+00A0 (no-break space)"),
            ("Müller Labs", "Müller\tLabs", "row 3, column firm: contains U+0009 (control character)"),
            ("Müller Labs", "R&amp;D", "row 3, column firm: contains the HTML entity &amp;"),
            ("Müller Labs", "Müller ", "row 3, column firm: has a space at the start or end: 'Müller '"),
            ("Müller Labs", '"""Müller"""', "row 3, column firm: is wrapped in literal quotation marks"),
            ("Müller Labs", "=1+1", "row 3, column firm: starts with '=', which spreadsheets run as a formula"),
            ("Müller Labs", "null", "row 3, column firm: 'null' stands for a missing value; leave it blank"),
            ("Müller Labs", "", "row 3, column firm: is blank"),
            ("b-2", "B2", "row 3, column id: 'B2' is not an id such as a-1"),
            ("Devices", "Device", "row 3, column area: 'Device' is not an allowed value"),
            ("cgmp; data", "data; data", "row 2, column topics: lists 'data' 2 times"),
            ("cgmp; data", "cgmp; ", "row 2, column topics: is blank"),
        ])

    def test_dates(self):
        self.rejects("letters.csv", [
            ("2026-03-20", "2026-02-30", "row 2, column issued: '2026-02-30' is not a real date"),
            ("2026-03-20", "03/04/26", "row 2, column issued: '03/04/26' is not a date written yyyy-mm-dd"),
            ("2026-03-25", "1900-01-01",
             "row 2, column reply: '1900-01-01' stands for a missing date; leave it blank"),
        ])

    def test_numbers(self):
        self.rejects("letters.csv", [
            ("true,12,", 'true,"1,200",', "row 2, column citations: '1,200' is not a plain whole number"),
            ("true,12,", "true,0.49,", "row 2, column citations: '0.49' is not a plain whole number"),
            ("true,12,", "true,012,", "row 2, column citations: '012' is not a plain whole number"),
            ("true,12,", "true,-12,", "row 2, column citations: -12 is below 0"),
            (",25,", ",25%,", "row 3, column share: '25%' is not a plain decimal number"),
            (",25,", ",NaN,", "row 3, column share: 'NaN' is not a plain decimal number"),
            ("true,12,", "TRUE,12,", "row 2, column closed: 'TRUE' is not true or false"),
            ('"{""DE"": 1}"', "DE 1", "row 3, column sites: 'DE 1' is not a JSON object of counts"),
            ('""DE"": 1}', '""DE"": 1.5}', "row 3, column sites: should be a whole number, not 1.5"),
        ])

    def test_rows(self):
        self.rejects("letters.csv", [
            ("Müller Labs,", "", "row 3: has 9 cells instead of 10; sites onwards is missing"),
            ("Müller Labs", "Müller, Labs", "row 3: has 11 cells instead of 10"),
            ("Müller Labs", '"Müller Labs', """row 3: is not one complete CSV row (',' expected after '"')"""),
            ("Müller Labs", 'Müller "Labs"', 'row 3, column firm: has a stray quotation mark: Müller "Labs"'),
            ("Acme, Inc.", "Acme\n Inc.", "row 2: is not one complete CSV row (unexpected end of data)",
             "row 3: has 8 cells instead of 10; reply onwards is missing"),
            (SECOND, "\n" + SECOND, "row 3: has 0 cells instead of 10; id onwards is missing"),
            (THIRD, "", "has 2 rows, but at least 3 are expected"),
            (THIRD, THIRD + THIRD, "row 5, column id: repeats c-3 from row 4"),
            (FIRST + SECOND, SECOND + FIRST,
             "row 3, column issued: 2026-03-20 is higher than 2026-03-10 in the row above"),
        ])

    def test_columns(self):
        self.rejects("letters.csv", [
            ("closed,citations", "is_closed,citations",
             "row 1, column closed: is missing", "row 1, column is_closed: is not in the schema"),
            ("citations,share", "share,citations", "row 1, column citations: is not where the schema puts it"),
        ])

    def test_file_format(self):
        self.rejects("letters.csv", [
            (HEADER, "\ufeff" + HEADER, "row 1: starts with a byte-order mark"),
            ("Müller Labs", "Müller\rLabs", "row 3: contains a carriage return"),
            ("Müller Labs", b"M\xfcller Labs", "row 3: is not UTF-8: byte 0xfc"),
            (SECOND + THIRD, SECOND[:20], "row 3: has no line ending, so the file may be cut off"),
        ])

    def test_values_that_follow_from_others(self):
        self.rejects("letters.csv", [
            (",25,", ",20,", "row 3, column share: is 20.0, but should be 25.0"),
            ("2026-03-25", "2026-03-19", "row 2, column reply: 2026-03-19 is before the letter of 2026-03-20"),
            ("2026-03-25", "", "row 2, column reply: cannot be checked: "
             "'>=' not supported between instances of 'NoneType' and 'datetime.date'"),
        ])
        self.rejects("letters.csv", [
            ('"Acme, Inc."', "Acme", "areas.json: busiest[0].citations: cannot be checked: "
             "Acme, Inc. is in 0 rows instead of one", "README.md: line 3: '12 citations for Acme' cannot be checked: "
             "Acme, Inc. is in 0 rows instead of one"),
        ])
        self.rejects("areas.json", [
            ('"total": 3', '"total": 4', "total: is 4, but letters.csv gives 3"),
            ('"citations": 5', '"citations": 6', "busiest[1].citations: is 6, but letters.csv gives 5"),
            ("Müller Labs", "Muller Labs",
             "busiest[1].citations: cannot be checked: Muller Labs is in 0 rows instead of one"),
        ])

    def test_csv_and_json_copies(self):
        self.rejects("areas.csv", [
            ("Devices,1", "Devices,7", "row 3, column letters: is 7, but areas.json areas[1] has 1"),
            ("Drugs,2\nDevices,1", "Devices,1\nDrugs,2",
             "areas.json: areas[0]: Drugs is in another place in areas.csv"),
            ("Devices,1\n", "", "has 1 rows instead of 2", "areas.json: areas[1].name: Devices is not in areas.csv"),
        ])
        self.rejects("areas.json", [
            ('"count": 1', '"count": "1"', "areas[1].count: should be a whole number, not '1'"),
            ('"name": "Devices"', '"name": ["Devices"]', "areas[1].name: should be text, not ['Devices']",
             "areas.csv: row 3, column area: Devices is not in areas.json areas"),
            (',\n  {"name": "Devices", "count": 1, "slug": "devices"}', "",
             "areas.csv: row 3, column area: Devices is not in areas.json areas"),
        ])

    def test_json(self):
        self.rejects("areas.json", [
            ('"slug": "devices"', '"slug": "[object Object]"',
             "areas[1].slug: contains '[object Object]' where a value should be"),
            ('"slug": "devices"', '"slug": null', "areas[1].slug: is null"),
            ('"slug": "devices"', '"slug": 5', "areas[1].slug: should be text, not 5"),
            (', "slug": "devices"', "", "areas[1].slug: is missing"),
            ('"slug": "devices"', '"slug": "devices", "id": 1', "areas[1].id: is not in the schema"),
            ('"total": 3', '"total": "3"', "total: should be a whole number, not '3'"),
            ('"total": 3', '"total": 3.0', "total: should be a whole number, not 3.0"),
            ('"total": 3', '"total": NaN', "contains NaN, which is not JSON"),
            ('"total": 3', '"total": 3, "total": 3', "has the key 'total' 2 times in one object"),
            ('"citations": 12', '"citations": 4', "busiest[1].citations: 5 is higher than 4 in the item before"),
            (',\n  {"firm": "Müller Labs", "citations": 5}', "", "busiest: has 1 items instead of 2"),
            ('{"firm": "Müller Labs", "citations": 5}', '"Müller"', "busiest[1]: should be an object, not Müller"),
            ('"citations": 5}]}\n', '"citations":', "line 7: has no line ending, so the file may be cut off"),
            ('"citations": 12', '"citations": ', "line 6: is not valid JSON: Expecting value"),
        ])

    def test_readme(self):
        self.rejects("README.md", [
            ("3 letters", "4 letters", "line 3: says 4 in '4 letters', but letters.csv gives 3"),
            ("2026", "2026, 9 sites", "line 3: nothing checks the figure 9"),
            ("12 citations", "1,200 citations",
             "line 3: says 1,200 in '1,200 citations for Acme', but letters.csv gives 12"),
            ("1 known", "2 known", "line 3: says 2 in '2 known problem', but the schema gives 1"),
            ("2 areas", "areas", "has no text matching '{} areas'; update or remove that claim"),
            ("## Use", "## Usage", "lacks the headings '## Data' and '## Use'"),
            ("data/letters.csv", "data/letter.csv", "line 3: links to data/letter.csv, which does not exist"),
        ])

    def test_files(self):
        with self.subTest("a file that the schema does not list"):
            self.assertEqual(
                check(GOOD | {"notes.csv": "a\n1\n"}), ["notes.csv: is not in the schema, so nothing checks it"]
            )
        with self.subTest("a file that is gone"):
            files = {name: text for name, text in GOOD.items() if name != "areas.csv"}
            self.assertEqual(check(files), ["areas.csv: is in the schema but does not exist"])

    def test_known_problems(self):
        """The schema accepts one wrong cell, but only as it stands."""
        self.rejects("letters.csv", [
            ("N/A", "Zenith", "c-3, column firm: is listed as a known problem, but it is gone"),
            ("N/A", "TBD", "row 4, column firm: 'TBD' stands for a missing value; leave it blank"),
        ])

    def test_command(self):
        """The command that CI runs prints each problem and fails."""
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "data").mkdir()
            for name, text in GOOD.items():
                Path(folder, name if name == "README.md" else f"data/{name}").write_text(text, encoding="utf-8")
            with mock.patch.multiple(validate_datasets, ROOT=Path(folder), SCHEMA=SMALL):
                for old, status, text in [("Drugs,2", 0, "3 files"), ("2", 1, "data/areas.csv: row 2: has 1 cells")]:
                    Path(folder, "data/areas.csv").write_text(GOOD["areas.csv"].replace("Drugs,2", old))
                    with redirect_stdout(io.StringIO()) as output:
                        self.assertEqual(validate_datasets.main(), status)
                    self.assertIn(text, output.getvalue())


def texts(value, path=""):
    """Each text in JSON content: its path, and the container and key that hold it."""
    for key, item in value.items() if isinstance(value, dict) else enumerate(value):
        place = f"{path}.{key}".strip(".") if isinstance(value, dict) else f"{path}[{key}]"
        if isinstance(item, str):
            yield place, value, key
        elif isinstance(item, (dict, list)):
            yield from texts(item, place)


def changed_rows(rows, column, kind):
    """Copies of the first rows, each with a value from another row in this column, or with an unlikely one."""
    values = list({str(row[column]): row[column] for row in rows}.values())
    if isinstance(kind, Day):
        values.append(date.max)
    if isinstance(kind, Text) and not kind.values:
        values += [f"{value} 817-870-1234" for value in values]
    for value in values:
        for row in rows[:50]:
            copy = Row(row.number, row.cells)
            copy.update({**row, column: value})
            yield copy


def spoil(content, path):
    """Make one mistake at a time in JSON content, in the values that a path such as "byYear[].count" names."""
    for place, value, _ in list(places(content, path)):
        *way, last = (int(part) if part.isdigit() else part for part in re.findall(r"\w+", place))
        holder = content
        for step in way:
            holder = holder[step]
        for wrong in wrong_values(value):
            holder[last] = wrong
            yield
        holder[last] = value


def wrong_values(value):
    """Other values of the same kind. In a list or an object, only one thing differs."""
    if isinstance(value, dict):
        yield from ({**value, key: wrong} for key in value for wrong in wrong_values(value[key]))
    elif isinstance(value, list):
        for at, item in enumerate(value):
            yield from ([*value[:at], wrong, *value[at + 1 :]] for wrong in wrong_values(item))
    elif isinstance(value, bool):
        yield not value
    elif isinstance(value, (int, float)):
        yield from (value + 1, 0)
    else:
        yield f"{value}x"


class PublishedFiles(unittest.TestCase):
    """Each test makes one kind of mistake in every file at once, and the schema must notice all of them."""

    @classmethod
    def setUpClass(cls):
        cls.files = {file.name: file.read_bytes() for file in (ROOT / "data").iterdir()}
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        cls.tables = {name: spec for name, spec in validate_datasets.FILES.items() if isinstance(spec, Table)}
        cls.documents = {name: spec for name, spec in validate_datasets.FILES.items() if isinstance(spec, Document)}
        cls.rows = {name: list(csv.reader(io.StringIO(cls.files[name].decode()))) for name in cls.tables}

    def problems(self, files=(), readme=None):
        return validate(validate_datasets.SCHEMA, self.files | dict(files), readme or self.readme)

    def validated(self):
        validation = Validation(validate_datasets.SCHEMA, self.files)
        validation.run(self.readme)
        return validation

    def written(self, file, rows):
        """The rows as a CSV file, with quotation marks as in the published one."""
        quoting = csv.QUOTE_ALL if self.files[file].startswith(b'"') else csv.QUOTE_MINIMAL
        output = io.StringIO()
        csv.writer(output, quoting=quoting, lineterminator="\n").writerows(rows)
        return output.getvalue().encode()

    def assert_noticed(self, mistakes, make):
        """`mistakes` is a set of (file, place), and make(file, places) returns that file with a mistake at each.
        Some checks wait until the rest of a file is sound, so a mistake that goes unnoticed gets another turn."""
        while mistakes:
            files = {file: make(file, {place for name, place in mistakes if name == file}) for file, _ in mistakes}
            # A bad item in a list may be reported at the list.
            noticed = {(problem.file, re.sub(r"\[\d+\]$", "", problem.where)) for problem in self.problems(files)}
            left = {(file, place) for file, place in mistakes if (file, re.sub(r"\[\d+\]$", "", place)) not in noticed}
            self.assertNotEqual(left, mistakes, "nothing checks these")
            mistakes = left

    def test_as_published(self):
        self.assertEqual([str(problem) for problem in self.problems()], [])

    def test_a_leaked_object_in_each_column(self):
        files = {file: self.written(file, [*rows[:-1], [LEAK] * len(rows[0])]) for file, rows in self.rows.items()}
        leaks = {(file, f"row {len(rows)}, column {column}") for file, rows in self.rows.items() for column in rows[0]}
        self.assertEqual(leaks - {(problem.file, problem.where) for problem in self.problems(files)}, set())

    def test_a_leaked_object_at_each_json_path(self):
        first = {}
        for file in self.documents:
            for place, _, _ in texts(json.loads(self.files[file])):
                first.setdefault((file, re.sub(r"\d+", "", place)), (file, place))

        def make(file, places):
            content = json.loads(self.files[file])
            for place, container, key in list(texts(content)):
                if place in places:
                    container[key] = LEAK
            return json.dumps(content).encode() + b"\n"

        self.assert_noticed(set(first.values()), make)

    def test_a_value_from_another_row(self):
        """In each column, except the key, that the JSON repeats or that follows from other values."""
        mistakes = {}
        for file, table in self.tables.items():
            for index, (column, spec) in enumerate(table.columns.items()):
                number = index % (len(self.rows[file]) - 1) + 1
                others = {row[index] for row in self.rows[file][1:]} - {self.rows[file][number][index]}
                if others and column != table.key and (isinstance(spec, tuple) or column in table.equal):
                    mistakes[file, f"row {number + 1}, column {column}"] = number, index, min(others)

        def make(file, places):
            rows = [list(row) for row in self.rows[file]]
            for number, index, other in (mistakes[file, place] for place in places):
                rows[number][index] = other
            return self.written(file, rows)

        self.assert_noticed(set(mistakes), make)

    def test_each_rule_can_fail(self):
        """A rule that held for every value would check nothing."""
        data = self.validated().data
        for file, table in self.tables.items():
            for rule, holds in table.rules.items():
                column = rule.split()[0]
                rows = changed_rows(data[file], column, table.types()[column])
                with self.subTest(file=file, rule=rule):
                    self.assertFalse(all(holds(data, row) for row in rows))

    def test_each_recomputed_value_can_be_wrong(self):
        """The same for the values that the schema recomputes in a JSON file."""
        validation = self.validated()

        def notices(file, check):
            validation.problems.clear()
            validation.check_equal(file, check)
            return bool(validation.problems)

        for file, document in self.documents.items():
            for path, recompute in document.equal.items():
                mistakes = spoil(validation.data.content[file], path)
                with self.subTest(file=file, path=path):
                    self.assertTrue(any(notices(file, Document({}, {path: recompute})) for _ in mistakes))
                validation.data.content[file] = json.loads(self.files[file])

    def test_a_missing_last_row(self):
        problems = self.problems({file: self.written(file, rows[:-1]) for file, rows in self.rows.items()})
        noticed = {problem.file for problem in problems if re.match(r"has \d+ rows", problem.message)}
        noticed |= {problem.message.split()[-1] for problem in problems if " is not in " in problem.message}
        self.assertEqual(self.tables.keys() - noticed, set())

    def test_a_wrong_figure_in_the_readme(self):
        start, end = (self.readme.index(heading) for heading in validate_datasets.SCHEMA.claims_between)
        names = [name.span() for name in re.finditer(validate_datasets.SCHEMA.not_claims, self.readme)]
        readme, expected = self.readme, set()
        for figure in re.finditer(FIGURE, self.readme):
            at = figure.end() - 1
            if start <= at < end and not any(a <= figure.start() < b for a, b in names):
                readme = readme[:at] + str((int(readme[at]) + 1) % 10) + readme[at + 1 :]
                line = self.readme.count("\n", 0, at) + 1
                expected.add((f"line {line}", readme[figure.start() : figure.end()]))
        self.assertGreater(len(expected), 50)
        noticed = {
            (problem.where, wrong) for problem in self.problems(readme=readme)
            for wrong in re.findall(FIGURE, re.sub(r"^says (.*?) in .*", r"\1", problem.message))
        }
        self.assertEqual(expected - noticed, set())


if __name__ == "__main__":
    unittest.main()
