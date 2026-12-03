"""Grep regression checks using temporary files and the actual Tk form."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

CODE = Path(__file__).resolve().parents[1] / "Ron" / "Code"
sys.path.insert(0, str(CODE))
import TkFileTool as tool


def options(*arguments):
    engine = object.__new__(tool.Manipulate_files)
    engine.format_list = ["txt", "csv", "json", "jsonl", "yaml", "yml"]
    engine.sortdir = "None"
    engine.found_files = []
    with patch.object(sys, "argv", ["TkFileTool.py", *map(str, arguments)]):
        engine.parse_arguments()
    return engine


class GrepTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.write("Alpha.txt", "first\nNeedle timeout 42\nneedle * literal\n")
        self.write("Beta.py", "Needle timeout 17\n")
        self.write("sub/inner.txt", "Needle\n")
        self.write("hidden/.secret.txt", "Needle\n")
        self.write(".hidden.txt", "Needle\n")

    def write(self, relative, content, encoding="utf-8"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding=encoding)
        return path

    def find(self, *arguments):
        engine = options(*arguments, "-ig", "*", self.root)
        found = engine.find_files(engine.directory, engine.filename)
        return engine, {Path(row[0]).relative_to(self.root).as_posix() for row in found}

    def test_name_extension_depth_and_case_filters(self):
        engine = options("--grep", "needle", "-ig", "-E", "txt", "-m", "1",
                         "Alpha*", self.root)
        found = engine.find_files(engine.directory, engine.filename)
        self.assertEqual([Path(row[0]).name for row in found], ["Alpha.txt"])
        self.assertEqual(engine.grep_matches[found[0][0]], [(3, "needle * literal")])
        engine.ignorecase = True
        engine.filename = "alpha*"
        found = engine.find_files(engine.directory, engine.filename)
        self.assertEqual([n for n, _ in engine.grep_matches[found[0][0]]], [2, 3])
        engine.extension_rules = ["py"]
        self.assertEqual(engine.find_files(engine.directory, engine.filename), [])

    def test_glob_and_literal_semantics(self):
        path = self.root / "Alpha.txt"
        self.assertEqual(tool.grep_text_file(path, "*"), [(3, "needle * literal")])
        self.assertEqual(tool.grep_text_file(path, "n?edle*time[!x]ut [0-9][0-9]", True, True),
                         [(2, "Needle timeout 42")])
        self.assertEqual(tool.grep_text_file(path, "Needle*literal", True), [])

    def test_binary_checks_entire_file_and_unicode_encodings(self):
        for relative, content in {
            "binary.txt": b"Needle\n" + b"a" * 9000 + b"\0",
            "invalid.txt": b"Needle\n\xff\xfe\x81",
            "archive.txt": b"PK\x03\x04Needle",
            "paper.txt": b"%PDF-1.7 Needle",
            "program.exe": b"Needle",
            "control.txt": b"Needle\n\x01",
        }.items():
            path = self.root / relative
            path.write_bytes(content)
            self.assertEqual(tool.grep_text_file(path, "Needle"), [], relative)
        for encoding in ("utf-8-sig", "utf-16", "utf-32"):
            path = self.write(encoding + ".txt", "first\nNeedle café\n", encoding)
            self.assertEqual(tool.grep_text_file(path, "Needle"), [(2, "Needle café")])
        self.assertEqual(tool.grep_text_file(self.write("empty", ""), "Needle"), [])

    def test_hidden_exclude_size_type_and_gitignore(self):
        _, found = self.find("--grep", "Needle", "-E", "txt", "-e", "sub/")
        self.assertEqual(found, {"Alpha.txt"})
        _, found = self.find("--grep", "Needle", "-H", "-E", "txt", "-S", "-10B")
        self.assertEqual(found, {"sub/inner.txt", "hidden/.secret.txt", ".hidden.txt"})
        _, found = self.find("--grep", "Needle", "-t", "dir")
        self.assertEqual(found, set())
        self.write(".gitignore", "Beta.py\nsub/\n")
        engine = options("--grep", "Needle", "*", self.root)
        found = engine.find_files(engine.directory, engine.filename)
        self.assertEqual({Path(row[0]).name for row in found}, {"Alpha.txt"})

    def test_grep_only_named_pattern_and_no_grep_regression(self):
        engine = options("--grep", "Needle", self.root)
        self.assertEqual(engine.filename, "*")
        self.assertEqual(engine.directory, str(self.root))
        engine = options("--grep", "Needle", "-n", "*.txt", self.root)
        self.assertEqual(engine.filename, "*.txt")
        self.assertEqual(engine.directory, str(self.root))
        engine = options("-ig", "-E", "py", self.root)
        found = engine.find_files(engine.directory, engine.filename)
        self.assertEqual([Path(row[0]).name for row in found], ["Beta.py"])
        self.assertEqual(engine.grep_matches, {})

    def test_tree_cat_and_commands_use_only_matching_files(self):
        self.write("nohit.txt", "nothing here\n")
        for extra in (("-T", "--ascii"), ("-c",), ("-x", "not-executed")):
            with self.subTest(extra=extra):
                engine = options("--grep", "Needle", "-E", "txt", "-m", "1", "-ig",
                                 *extra, "*", self.root)
                engine.run_gui = True
                with contextlib.redirect_stdout(io.StringIO()), patch.object(engine, "run_exec") as execute:
                    result = engine.run_search(is_gui=True)
                self.assertEqual([Path(row[0]).name for row in engine.found_files], ["Alpha.txt"])
                if extra[0] == "-x":
                    self.assertEqual(Path(execute.call_args.args[0][0][0]).name, "Alpha.txt")
                else:
                    self.assertIn("Alpha.txt", result)
                    self.assertNotIn("nohit.txt", result)

    def test_cli_export_and_invalid_combinations(self):
        destination = self.root / "matches.json"
        result = subprocess.run(
            [sys.executable, str(CODE / "TkFileTool.py"), "--grep", "needle", "-i",
             "-m", "1", "-E", "txt", "-ig", "-f", "json", "-o", str(destination),
             str(self.root)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = json.loads(destination.read_text(encoding="utf-8"))
        self.assertEqual(len(lines), 2)
        self.assertIn("Alpha.txt:2:Needle timeout 42", lines[0])
        self.assertIn("Alpha.txt:3:needle * literal", lines[1])
        self.assertIn("2 matching lines", result.stderr)
        for args in (("--grep", ""), ("--grep-glob",), ("--grep", "x", "-d")):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    options(*args)
                self.assertEqual(error.exception.code, 2)

    def test_gui_fields_and_background_search(self):
        engine = options("-gui", "--grep", "Needle", "-E", "txt", "-m", "1",
                         "*", self.root)
        app = tool.QuickApp(title="Grep regression", size=(1000, 900),
                            use_ctk=True, caller=engine)
        self.addCleanup(app.root.destroy)
        view = app.set_single_tool(tool.MyFileUtilityTool)
        app.root.withdraw()
        view.form.set_value("grep", "n?edle*time?ut*")
        view.form._fields["grep_glob"][1].invoke()
        view.do_igcase(True)
        self.assertEqual(engine.grep, "n?edle*time?ut*")
        self.assertTrue(engine.grep_glob)
        engine.output_file = "stdout"
        view.on_run({})
        # Editing after Execute must not change the running search's snapshot.
        view.do_grep("DOES_NOT_MATCH")
        completed = []

        def poll():
            if not view._searching:
                completed.append(True)
                app.root.quit()
            else:
                app.root.after(20, poll)

        app.root.after(20, poll)
        timeout = app.root.after(5000, app.root.quit)
        app.root.mainloop()
        app.root.after_cancel(timeout)
        self.assertTrue(completed, "GUI search timed out")
        self.assertIn("Alpha.txt:2:Needle timeout 42", view.console.get_text())
        self.assertEqual(len(engine.found_files), 1)
        view.do_grep("")
        self.assertIsNone(engine.grep)


if __name__ == "__main__":
    unittest.main()
