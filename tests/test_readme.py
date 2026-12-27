import doctest
import re
from doctest import OutputChecker
from pathlib import Path


class ReadmeOutputChecker(OutputChecker):
    def check_output(self, want, got, optionflags):
        # Allow dicts and lists to be formatted with whitespace around brackets
        if want.startswith("{") or want.startswith("["):
            want = re.sub(r"\s*([\{\[\]\}])\s*", r"\1", want, flags=re.MULTILINE)
            got = re.sub(r"\s*([\{\[\]\}])\s*", r"\1", got, flags=re.MULTILINE)

        return OutputChecker.check_output(self, want, got, optionflags)

def test_readme(tmp_path, monkeypatch):
    readme = Path("README.md").read_text(encoding="utf-8").replace("\n```\n", "\n\n")
    monkeypatch.chdir(tmp_path)
    test = doctest.DocTestParser().get_doctest(readme, {}, "README", "README.md", 0)
    runner = doctest.DocTestRunner(
        checker=ReadmeOutputChecker(),
        optionflags=doctest.ELLIPSIS | doctest.NORMALIZE_WHITESPACE | doctest.REPORT_NDIFF,
    )
    assert runner.run(test).failed == 0
